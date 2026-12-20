"""What Kora Doctor reports: findings, one report per admin, and the health score."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Final

from django.utils.formats import number_format
from django.utils.translation import gettext_lazy

PERFECT: Final = 100
HEALTHY: Final = 90
FAIR: Final = 70


class Severity(enum.IntEnum):
    """How much a finding matters; higher is worse."""

    INFO = 1
    WARNING = 2
    CRITICAL = 3

    @property
    def penalty(self) -> int:
        """Points taken off an admin's score of 100."""
        return _PENALTIES[self]

    @property
    def label(self) -> str:
        """Translated name, for people."""
        return str(_LABELS[self])


_PENALTIES: Final = {Severity.INFO: 2, Severity.WARNING: 8, Severity.CRITICAL: 20}
_LABELS: Final = {
    Severity.INFO: gettext_lazy("Info"),
    Severity.WARNING: gettext_lazy("Warning"),
    Severity.CRITICAL: gettext_lazy("Critical"),
}


@dataclass(frozen=True)
class Finding:
    """One problem found in an admin, with the change that fixes it."""

    code: str
    """Stable identifier, e.g. ``"KD101"`` (documented in docs/doctor.md)."""
    severity: Severity
    title: str
    detail: str
    fix: str = ""
    """Code to copy into the project; empty when there is nothing to paste."""


def score_of(findings: tuple[Finding, ...]) -> int:
    """100 minus the penalty of each finding, never below 0."""
    return max(PERFECT - sum(finding.severity.penalty for finding in findings), 0)


def status_of(score: int) -> str:
    """Return the translated verdict for a score."""
    if score >= HEALTHY:
        return str(gettext_lazy("Healthy"))
    if score >= FAIR:
        return str(gettext_lazy("Needs attention"))
    return str(gettext_lazy("At risk"))


@dataclass(frozen=True)
class AdminReport:
    """The findings of one ``ModelAdmin``."""

    label: str
    """``app_label.ModelName``."""
    name: str
    """Capitalised plural verbose name."""
    rows: int | None
    findings: tuple[Finding, ...]

    @property
    def score(self) -> int:
        """Health score, 0 to 100."""
        return score_of(self.findings)

    @property
    def rows_text(self) -> str:
        """Row count with the active language's digit grouping."""
        return "" if self.rows is None else number_format(self.rows, force_grouping=True)

    @property
    def status(self) -> str:
        """Translated verdict."""
        return status_of(self.score)


@dataclass(frozen=True)
class Report:
    """Every admin of a site, worst first."""

    admins: tuple[AdminReport, ...]
    probed: bool
    """Whether the checks that read sample rows ran (they need a user)."""

    @property
    def score(self) -> int:
        """Mean of the admins' scores (100 when there is no admin)."""
        if not self.admins:
            return PERFECT
        return round(sum(admin.score for admin in self.admins) / len(self.admins))

    @property
    def status(self) -> str:
        """Translated verdict."""
        return status_of(self.score)

    def count(self, severity: Severity) -> int:
        """Count the findings of ``severity``."""
        return sum(f.severity is severity for admin in self.admins for f in admin.findings)

    def worst(self) -> Severity | None:
        """Most severe finding level, ``None`` when nothing was found."""
        levels = [f.severity for admin in self.admins for f in admin.findings]
        return max(levels) if levels else None


def report_data(report: Report) -> dict[str, object]:
    """``report`` as plain data (``manage.py kora_doctor --format json``)."""
    return {
        "score": report.score,
        "probed": report.probed,
        "admins": [
            {
                "model": admin.label,
                "rows": admin.rows,
                "score": admin.score,
                "findings": [
                    {
                        "code": finding.code,
                        "severity": finding.severity.name.lower(),
                        "title": finding.title,
                        "detail": finding.detail,
                        "fix": finding.fix,
                    }
                    for finding in admin.findings
                ],
            }
            for admin in report.admins
        ],
    }
