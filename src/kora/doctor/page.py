"""What the Kora Doctor page shows: a report shaped for its cards and charts.

Bars and columns get their length from a CSS class (``kora-fill-<0..100 by 5>``),
never from an inline style: the page stays compatible with a strict CSP and
draws without JavaScript.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from django.utils.translation import gettext, ngettext

from kora.doctor.findings import FAIR, HEALTHY, Severity

if TYPE_CHECKING:
    from kora.doctor.findings import AdminReport, Report

MAX_COLUMNS: Final = 8
"""Admins drawn in the scores chart (the worst ones first)."""
STEP: Final = 5
MIN_BAR: Final = 10
"""Smallest bar, in percent, of a severity that has findings (so it stays visible)."""


def level(score: int) -> str:
    """``"good"``, ``"fair"`` or ``"poor"``, the CSS modifier of a score."""
    if score >= HEALTHY:
        return "good"
    if score >= FAIR:
        return "fair"
    return "poor"


def fill(percent: float) -> int:
    """``percent`` rounded to the nearest step of the ``kora-fill-*`` classes."""
    return max(0, min(100, round(percent / STEP) * STEP))


@dataclass(frozen=True)
class AdminCard:
    """One admin on the page: its report, where its details are, how to draw it."""

    report: AdminReport
    anchor: str
    """HTML id of its details section (empty for a healthy admin)."""
    worst: bool = False

    @property
    def level(self) -> str:
        """CSS modifier of its score."""
        return level(self.report.score)

    @property
    def fill(self) -> int:
        """Its score, as a ``kora-fill-*`` step."""
        return fill(self.report.score)

    @property
    def counts(self) -> list[tuple[Severity, int]]:
        """Findings per severity, worst first, without the empty ones."""
        counts = [
            (severity, sum(f.severity is severity for f in self.report.findings))
            for severity in reversed(Severity)
        ]
        return [(severity, count) for severity, count in counts if count]


@dataclass(frozen=True)
class SeverityBar:
    """One row of the "Findings by severity" card."""

    severity: Severity
    count: int
    fill: int


@dataclass(frozen=True)
class DoctorPage:
    """Everything the template draws, computed once."""

    report: Report
    ailing: tuple[AdminCard, ...]
    healthy: tuple[AdminCard, ...]
    columns: tuple[AdminCard, ...]
    severities: tuple[SeverityBar, ...]

    @property
    def level(self) -> str:
        """CSS modifier of the overall score."""
        return level(self.report.score)

    @property
    def total(self) -> int:
        """Number of findings."""
        return sum(bar.count for bar in self.severities)

    @property
    def critical(self) -> int:
        """Number of critical findings."""
        return self.report.count(Severity.CRITICAL)

    @property
    def advice(self) -> str:
        """The one sentence of the dark banner: what to do first."""
        critical = self.critical
        if critical:
            return ngettext(
                "%(count)s critical problem: fix it first.",
                "%(count)s critical problems: fix them first.",
                critical,
            ) % {"count": critical}
        warnings = self.report.count(Severity.WARNING)
        if warnings:
            return ngettext(
                "No critical problem, %(count)s warning left.",
                "No critical problem, %(count)s warnings left.",
                warnings,
            ) % {"count": warnings}
        return gettext("Nothing serious: your admin is in good shape.")


def build_page(report: Report) -> DoctorPage:
    """Shape ``report`` (admins worst first) for the Kora Doctor page."""
    ailing = tuple(
        AdminCard(admin, f"kora-doctor-{index}", worst=index == 1)
        for index, admin in enumerate((a for a in report.admins if a.findings), start=1)
    )
    healthy = tuple(AdminCard(admin, "") for admin in report.admins if not admin.findings)
    counts = [(severity, report.count(severity)) for severity in reversed(Severity)]
    highest = max((count for _, count in counts), default=0)
    severities = tuple(
        SeverityBar(
            severity,
            count,
            max(fill(count / highest * 100), MIN_BAR) if count else 0,
        )
        for severity, count in counts
    )
    return DoctorPage(
        report=report,
        ailing=ailing,
        healthy=healthy,
        columns=(*ailing, *healthy)[:MAX_COLUMNS],
        severities=severities,
    )
