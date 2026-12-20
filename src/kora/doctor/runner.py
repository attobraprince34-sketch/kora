"""Run every rule on every admin of a site and gather the report.

A rule that fails is logged and skipped: Kora Doctor never breaks the page or the
command because of one admin.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from django.db import connections, router
from django.utils.text import capfirst

from kora.compat import get_registry
from kora.db.counting import approximate_count
from kora.doctor.findings import AdminReport, Finding, Report
from kora.doctor.probe import probe
from kora.doctor.rules import PROBED_RULES, STATIC_RULES, Subject

if TYPE_CHECKING:
    from collections.abc import Collection

    from django.contrib.admin import AdminSite, ModelAdmin
    from django.db.models import Model
    from django.http import HttpRequest

    from kora.conf import KoraSettings

logger = logging.getLogger("kora")


def _rows(model: type[Model]) -> int:
    return approximate_count(model, router.db_for_read(model))


def _subject(model: type[Model], model_admin: ModelAdmin[Any], settings: KoraSettings) -> Subject:
    alias = router.db_for_read(model)
    return Subject(
        model=model,
        model_admin=model_admin,
        rows=_rows(model),
        vendor=connections[alias].vendor,
        settings=settings,
        count_rows=_rows,
    )


def _static_findings(subject: Subject) -> list[Finding]:
    findings: list[Finding] = []
    for rule in STATIC_RULES:
        try:
            findings += rule(subject)
        except Exception:
            logger.exception("Kora Doctor: %s failed on %s.", rule.__name__, subject.model)
    return findings


def _probed_findings(subject: Subject, request: HttpRequest) -> list[Finding]:
    try:
        measured = probe(subject.model_admin, request)
    except Exception:
        logger.exception("Kora Doctor could not read the change list of %s.", subject.model)
        return []
    findings: list[Finding] = []
    for rule in PROBED_RULES:
        try:
            findings += rule(subject, measured)
        except Exception:
            logger.exception("Kora Doctor: %s failed on %s.", rule.__name__, subject.model)
    return findings


def diagnose_admin(
    model: type[Model],
    model_admin: ModelAdmin[Any],
    settings: KoraSettings,
    request: HttpRequest | None = None,
) -> AdminReport:
    """Examine one admin; the row-reading checks run only with a ``request``."""
    subject = _subject(model, model_admin, settings)
    findings = _static_findings(subject)
    if request is not None:
        findings += _probed_findings(subject, request)
    findings.sort(key=lambda finding: (-finding.severity, finding.code))
    return AdminReport(
        label=model._meta.label,
        name=str(capfirst(model._meta.verbose_name_plural)),
        rows=subject.rows,
        findings=tuple(findings),
    )


def diagnose(
    site: AdminSite,
    settings: KoraSettings,
    request: HttpRequest | None = None,
    labels: Collection[str] = (),
) -> Report:
    """Examine every admin of ``site`` (or those of ``labels``, ``app.Model``), worst first.

    ``labels`` are compared case-insensitively. Without ``request``, the checks that
    render sample rows (N+1 columns, ``__str__``) are skipped.
    """
    wanted = {label.lower() for label in labels}
    reports = [
        diagnose_admin(model, model_admin, settings, request)
        for model, model_admin in get_registry(site).items()
        if not wanted or model._meta.label_lower in wanted
    ]
    reports.sort(key=lambda report: (report.score, report.label))
    return Report(tuple(reports), probed=request is not None)
