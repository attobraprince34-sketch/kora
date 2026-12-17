from kora.augment.features.smart_list_display import smart_columns
from kora.introspection import build_profile
from tests.testapp.models import Category, Customer, Order, OrderLine, Product, Shipment


def test_columns_follow_priority() -> None:
    assert smart_columns(build_profile(Product)) == (
        "category",
        "status",
        "is_active",
        "released_on",
    )


def test_only_available_columns_are_used() -> None:
    assert smart_columns(build_profile(Customer)) == ("is_vip", "created_at")
    assert smart_columns(build_profile(Order)) == ("customer", "status", "placed_at")
    assert smart_columns(build_profile(OrderLine)) == ("order",)
    assert smart_columns(build_profile(Shipment)) == ("order", "shipped_on")


def test_nothing_to_add() -> None:
    assert smart_columns(build_profile(Category)) == ()
