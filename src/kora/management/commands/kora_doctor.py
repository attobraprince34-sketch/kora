"""``manage.py kora_doctor``: audit every ``ModelAdmin`` from the command line (ADR 0012).

The checks that render sample rows (N+1 columns, ``__str__``) need a user to build
the change lists as the admin does: ``--user``, or the first active superuser.
Exit status 1 when a finding reaches ``--fail-on`` (for continuous integration).
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, Final

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import FieldError
from django.core.management.base import BaseCommand, CommandError
from django.http import HttpRequest
from django.urls import get_resolver
from django.utils.translation import gettext

from kora.conf import get_settings
from kora.doctor import Report, Severity, diagnose, report_data

if TYPE_CHECKING:
    from argparse import ArgumentParser

    from django.contrib.auth.models import AbstractBaseUser

    from kora.doctor import AdminReport, Finding

FAIL_LEVELS: Final = {
    "never": None,
    "info": Severity.INFO,
    "warning": Severity.WARNING,
    "critical": Severity.CRITICAL,
}


class Command(BaseCommand):
    """Audit the admin and print each problem with the change that fixes it."""

    help = (
        "Audit every ModelAdmin: missing indexes, columns that query for every row, "
        "slow searches, models absent from the search."
    )

    def add_arguments(self, parser: ArgumentParser) -> None:
        """Declare the command's options."""
        parser.add_argument("models", nargs="*", metavar="app_label.Model")
        parser.add_argument("--format", choices=("text", "json"), default="text")
        parser.add_argument("--fail-on", choices=tuple(FAIL_LEVELS), default="never")
        parser.add_argument("--user", help="Username used to build the change lists.")
        parser.add_argument(
            "--no-probe", action="store_true", help="Skip the checks that read sample rows."
        )

    def handle(self, *args: Any, **options: Any) -> None:  # noqa: ANN401 - BaseCommand API
        """Run the audit, print it and fail when asked to."""
        get_resolver().url_patterns  # noqa: B018 - loads the URLconf: Kora augments the admins
        request = None if options["no_probe"] else self._request(options["user"])
        report = diagnose(admin.site, get_settings(), request, options["models"])
        if options["format"] == "json":
            self.stdout.write(json.dumps(report_data(report), indent=2))
        else:
            self._print(report)
        threshold = FAIL_LEVELS[options["fail_on"]]
        worst = report.worst()
        if threshold is not None and worst is not None and worst >= threshold:
            message = gettext("Kora Doctor found problems at or above %(level)s.") % {
                "level": threshold.label
            }
            raise CommandError(message)

    def _user(self, username: str | None) -> AbstractBaseUser | None:
        model = get_user_model()
        manager = model._default_manager
        if username:
            user = manager.filter(**{model.USERNAME_FIELD: username}).first()
            if user is None:
                raise CommandError(gettext("No user named %(name)s.") % {"name": username})
            return user
        try:
            return manager.filter(is_superuser=True, is_active=True).order_by("pk").first()
        except FieldError:
            return None  # a custom user model without is_superuser

    def _request(self, username: str | None) -> HttpRequest | None:
        user = self._user(username)
        if user is None:
            return None
        request = HttpRequest()
        request.method = "GET"
        request.META.update({"SERVER_NAME": "localhost", "SERVER_PORT": "80"})
        request.user = user  # type: ignore[assignment]  # any user model, as Django's auth does
        return request

    def _print(self, report: Report) -> None:
        style = self.style
        self.stdout.write(
            style.MIGRATE_HEADING(gettext("Kora Doctor"))
            + f"  {report.score}/100 · {report.status}"
        )
        if not report.probed:
            self.stdout.write(
                style.NOTICE(
                    gettext(
                        "Row checks skipped (N+1 columns, __str__): no superuser found, "
                        "pass --user."
                    )
                )
            )
        for admin_report in report.admins:
            self._print_admin(admin_report)

    def _print_admin(self, report: AdminReport) -> None:
        self.stdout.write("")
        self.stdout.write(
            self.style.MIGRATE_LABEL(f"{report.label}") + f"  {report.score}/100 · {report.status}"
        )
        if not report.findings:
            self.stdout.write("  " + self.style.SUCCESS(gettext("No problem found.")))
        for finding in report.findings:
            self._print_finding(finding)

    def _print_finding(self, finding: Finding) -> None:
        paint = {
            Severity.CRITICAL: self.style.ERROR,
            Severity.WARNING: self.style.WARNING,
            Severity.INFO: self.style.NOTICE,
        }[finding.severity]
        level = paint(finding.severity.label.upper())
        self.stdout.write(f"  {level} {finding.code} {finding.title}")
        self.stdout.write(f"    {finding.detail}")
        if finding.fix:
            for line in finding.fix.splitlines():
                self.stdout.write(f"      {line}" if line else "")
