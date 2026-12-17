import pytest

from kora.dashboard.widgets import DashboardLayout, WidgetKind, WidgetSpec


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        (WidgetSpec(WidgetKind.KPI, "Orders", ("testapp.Order",)), "kpi.testapp.order"),
        (
            WidgetSpec(WidgetKind.KPI, "Total", ("testapp.Order",), "total"),
            "kpi.testapp.order.total",
        ),
        (WidgetSpec(WidgetKind.TIMESERIES, "Activity", ("a.B", "c.D")), "timeseries.a.b"),
        (WidgetSpec(WidgetKind.ACTIVITY, "Recent"), "activity"),
    ],
)
def test_widget_id(spec: WidgetSpec, expected: str) -> None:
    assert spec.id == expected


def test_only_the_activity_feed_ignores_the_period() -> None:
    assert not WidgetSpec(WidgetKind.ACTIVITY, "").uses_range
    assert all(
        WidgetSpec(kind, "").uses_range for kind in WidgetKind if kind is not WidgetKind.ACTIVITY
    )


def test_layout_order_and_lookup() -> None:
    kpi = WidgetSpec(WidgetKind.KPI, "", ("a.B",))
    donut = WidgetSpec(WidgetKind.DISTRIBUTION, "", ("a.B",), "status")
    feed = WidgetSpec(WidgetKind.ACTIVITY, "")
    layout = DashboardLayout(kpis=(kpi,), distributions=(donut,), activity=feed)
    assert layout.widgets == (kpi, donut, feed)
    assert layout.find("activity") is feed
    assert layout.find("kpi.a.b") is kpi
    assert layout.find("kpi.a.c") is None
    assert DashboardLayout().widgets == ()
