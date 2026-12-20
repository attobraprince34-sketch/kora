"""How the Kora Doctor report is shaped for its page (kora.doctor.page)."""

from __future__ import annotations

import pytest

from kora.doctor.findings import AdminReport, Finding, Report, Severity
from kora.doctor.page import MAX_COLUMNS, MIN_BAR, build_page, fill, level


def finding(severity: Severity) -> Finding:
    return Finding(code="KD000", severity=severity, title="Title", detail="Detail")


def admin(name: str, *severities: Severity) -> AdminReport:
    findings = tuple(finding(severity) for severity in severities)
    return AdminReport(label=f"app.{name}", name=name, rows=None, findings=findings)


@pytest.mark.parametrize(
    ("score", "expected"),
    [(100, "good"), (90, "good"), (89, "fair"), (70, "fair"), (69, "poor"), (0, "poor")],
)
def test_level_follows_the_verdict_thresholds(score: int, expected: str) -> None:
    assert level(score) == expected


@pytest.mark.parametrize(
    ("percent", "expected"),
    [(0, 0), (2.4, 0), (2.6, 5), (52, 50), (53, 55), (100, 100), (140, 100), (-3, 0)],
)
def test_fill_rounds_to_the_css_steps(percent: float, expected: int) -> None:
    assert fill(percent) == expected


def test_ailing_admins_get_anchors_and_the_first_is_the_worst() -> None:
    report = Report(
        admins=(
            admin("Orders", Severity.CRITICAL, Severity.WARNING),
            admin("Products", Severity.INFO),
            admin("Users"),
        ),
        probed=True,
    )
    page = build_page(report)
    assert [card.anchor for card in page.ailing] == ["kora-doctor-1", "kora-doctor-2"]
    assert [card.worst for card in page.ailing] == [True, False]
    assert [card.report.name for card in page.healthy] == ["Users"]
    assert [card.report.name for card in page.columns] == ["Orders", "Products", "Users"]
    orders = page.ailing[0]
    assert orders.counts == [(Severity.CRITICAL, 1), (Severity.WARNING, 1)]
    assert (orders.level, orders.fill) == ("fair", 70)  # 100 - 20 - 8 = 72
    assert page.healthy[0].fill == 100
    assert page.healthy[0].level == "good"


def test_columns_are_capped() -> None:
    report = Report(admins=tuple(admin(f"M{n}") for n in range(MAX_COLUMNS + 3)), probed=True)
    assert len(build_page(report).columns) == MAX_COLUMNS


def test_severity_bars_are_relative_to_the_largest_and_stay_visible() -> None:
    report = Report(
        admins=(admin("A", *[Severity.INFO] * 20, Severity.WARNING),),
        probed=True,
    )
    page = build_page(report)
    bars = {bar.severity: (bar.count, bar.fill) for bar in page.severities}
    assert bars == {
        Severity.CRITICAL: (0, 0),
        Severity.WARNING: (1, MIN_BAR),
        Severity.INFO: (20, 100),
    }
    assert [bar.severity for bar in page.severities] == [
        Severity.CRITICAL,
        Severity.WARNING,
        Severity.INFO,
    ]
    assert page.total == 21


def test_an_empty_report_draws_nothing() -> None:
    page = build_page(Report(admins=(), probed=False))
    assert (page.ailing, page.healthy, page.columns) == ((), (), ())
    assert all(bar.fill == 0 for bar in page.severities)
    assert (page.total, page.critical, page.level) == (0, 0, "good")


@pytest.mark.parametrize(
    ("severities", "advice"),
    [
        ((Severity.CRITICAL,), "1 critical problem: fix it first."),
        ((Severity.CRITICAL, Severity.CRITICAL), "2 critical problems: fix them first."),
        ((Severity.WARNING,), "No critical problem, 1 warning left."),
        ((Severity.WARNING, Severity.WARNING), "No critical problem, 2 warnings left."),
        ((Severity.INFO,), "Nothing serious: your admin is in good shape."),
        ((), "Nothing serious: your admin is in good shape."),
    ],
)
def test_the_advice_names_what_to_fix_first(severities: tuple[Severity, ...], advice: str) -> None:
    page = build_page(Report(admins=(admin("A", *severities),), probed=True))
    assert page.advice == advice
