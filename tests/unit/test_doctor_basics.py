"""Kora Doctor's building blocks: index detection, lookup paths, scores."""

from types import SimpleNamespace

import pytest
from django.db import models
from django.utils import translation

from kora import compat
from kora.doctor import AdminReport, Finding, Report, Severity, report_data
from kora.doctor.findings import score_of, status_of
from kora.doctor.indexes import is_indexed, leading_columns, resolve
from tests.testapp.models import Category, Customer, Order, Product


@pytest.mark.parametrize(
    ("model", "path", "expected"),
    [
        (Order, "status", False),  # plain column
        (Order, "customer", True),  # foreign keys are indexed by Django
        (Order, "id", True),  # primary key
        (Order, "customer__email", True),  # unique, across a relation
        (Order, "customer__first_name", False),
        (Product, "category__name", True),
        (Product, "sku", True),
        (Order, "nope", True),  # unknown: never reported
        (Customer, "orders", True),  # reverse relation: no column to index
        (Customer, "orders__status", False),  # reverse hop, then a plain column
    ],
)
def test_is_indexed(model: type, path: str, *, expected: bool) -> None:
    assert is_indexed(model, path) is expected


def test_resolve_follows_relations() -> None:
    assert resolve(Order, "customer__email") == (Customer, Customer._meta.get_field("email"))
    assert resolve(Order, "customer__nope") is None
    assert resolve(Order, "total__gt") is None  # a lookup, not a field


def test_leading_columns_include_meta_indexes_and_constraints(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Category._meta, "indexes", [models.Index(fields=["-slug"], name="x")])
    monkeypatch.setattr(
        Category._meta,
        "constraints",
        [
            models.UniqueConstraint(fields=["name", "slug"], name="u1"),
            models.UniqueConstraint(fields=["slug"], name="u2", condition=models.Q(pk__gt=0)),
        ],
    )
    monkeypatch.setattr(Category._meta, "unique_together", [("name", "slug")])
    assert {"id", "name", "slug"} <= leading_columns(Category)


def test_legacy_index_together() -> None:
    assert compat.legacy_index_together(Order) == ()
    fake = SimpleNamespace(_meta=SimpleNamespace(index_together=[["a", "b"]]))
    assert compat.legacy_index_together(fake) == (("a", "b"),)  # type: ignore[arg-type]


def _finding(severity: Severity) -> Finding:
    return Finding("KD000", severity, "t", "d")


def test_scores_and_verdicts() -> None:
    assert score_of(()) == 100
    assert score_of((_finding(Severity.CRITICAL), _finding(Severity.WARNING))) == 72
    assert score_of(tuple(_finding(Severity.CRITICAL) for _ in range(9))) == 0
    assert (status_of(95), status_of(75), status_of(10)) == (
        "Healthy",
        "Needs attention",
        "At risk",
    )


def test_report_summary() -> None:
    sick = AdminReport("a.B", "Bs", 12000, (_finding(Severity.WARNING), _finding(Severity.INFO)))
    well = AdminReport("a.C", "Cs", None, ())
    report = Report((sick, well), probed=False)
    assert report.score == round((90 + 100) / 2)
    assert report.count(Severity.WARNING) == 1
    assert report.worst() is Severity.WARNING
    assert Report((), probed=True).score == 100
    assert Report((well,), probed=True).worst() is None
    with translation.override("en"):
        assert sick.rows_text == "12,000"
    assert well.rows_text == ""
    data = report_data(report)
    assert data["score"] == report.score
    assert data["admins"][0]["findings"][0]["severity"] == "warning"  # type: ignore[index]
