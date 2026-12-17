from django.contrib.auth.models import Group, User

from kora.dashboard.builders import Candidate, build_layout, ordered_candidates
from kora.dashboard.widgets import MAX_KPIS, WidgetKind
from kora.introspection import build_profile
from tests.testapp.models import Category, Customer, Order, Product, Shipment, Tag


def candidate(model: type, **options: object) -> Candidate:
    return Candidate(build_profile(model), **options)  # type: ignore[arg-type]


ALL = frozenset(
    m._meta.label for m in (Category, Customer, Order, Product, Shipment, Tag, User, Group)
)


def test_forced_first_contrib_last_excluded_dropped() -> None:
    ordered = ordered_candidates(
        [
            candidate(User),
            candidate(Customer),
            candidate(Order, forced=False),
            candidate(Product, forced=True),
        ]
    )
    assert [c.label for c in ordered] == ["testapp.Product", "testapp.Customer", "auth.User"]


def test_kpis_need_a_date_unless_forced_and_are_capped() -> None:
    layout = build_layout(
        [candidate(m) for m in (Category, Customer, Order, Product, Shipment, Tag, User)], ALL
    )
    labels = [w.models[0] for w in layout.kpis]
    assert labels == ["testapp.Customer", "testapp.Order", "testapp.Product", "testapp.Shipment"]
    assert len(layout.kpis) == MAX_KPIS
    forced = build_layout([candidate(Tag, forced=True)], ALL)
    assert [w.id for w in forced.kpis] == ["kpi.testapp.tag"]
    assert forced.timeseries is None  # Tag has no date: nothing to plot


def test_kpi_sum_cards_follow_their_model() -> None:
    layout = build_layout([candidate(Order, kpi_sums=("total",)), candidate(Customer)], ALL)
    assert [w.id for w in layout.kpis] == [
        "kpi.testapp.order",
        "kpi.testapp.order.total",
        "kpi.testapp.customer",
    ]
    assert layout.kpis[1].title == "Total (Orders)"
    assert layout.kpis[1].field == "total"


def test_timeseries_plots_dated_kpi_models() -> None:
    layout = build_layout([candidate(Order, kpi_sums=("total",)), candidate(Customer)], ALL)
    assert layout.timeseries is not None
    assert layout.timeseries.kind is WidgetKind.TIMESERIES
    assert layout.timeseries.models == ("testapp.Order", "testapp.Customer")


def test_distributions_prefer_choices_then_booleans() -> None:
    layout = build_layout([candidate(Category), candidate(Customer), candidate(Order)], ALL)
    assert [(w.models[0], w.field) for w in layout.distributions] == [
        ("testapp.Customer", "is_vip"),
        ("testapp.Order", "status"),
    ]
    assert layout.distributions[1].title == "Orders by status"


def test_top_list_only_targets_visible_models() -> None:
    visible = build_layout([candidate(Order), candidate(Product)], ALL)
    assert [(w.models[0], w.field) for w in visible.top_lists] == [("testapp.Order", "customer")]
    assert visible.top_lists[0].title == "Top customers by orders"
    hidden = build_layout(
        [candidate(Order), candidate(Product)], {"testapp.Order", "testapp.Product"}
    )
    assert hidden.top_lists == ()


def test_activity_feed_is_always_present() -> None:
    layout = build_layout([], ALL)
    assert layout.kpis == ()
    assert layout.activity is not None
    assert [w.id for w in layout.widgets] == ["activity"]
