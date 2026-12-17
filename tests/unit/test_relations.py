import pytest
from django.contrib.auth.models import User

from kora.introspection.relations import relation_path, select_related_paths
from tests.testapp.models import Category, Order, OrderLine, Shipment, Tag


@pytest.mark.parametrize(
    ("model", "name", "expected"),
    [
        (Order, "customer", "customer"),
        (Order, "customer__email", "customer"),
        (OrderLine, "order__customer__email", "order__customer"),
        (OrderLine, "order__customer", "order__customer"),
        (Shipment, "supplier", "supplier"),
        (Order, "total", None),
        (Order, "customer_id", None),
        (Order, "missing", None),
        (Order, "__str__", None),
        (Category, "products", None),
        (Order, "lines", None),
        (User, "groups", None),
        (Tag, "category__products", "category"),
    ],
)
def test_relation_path(model: type, name: str, expected: str | None) -> None:
    assert relation_path(model, name) == expected


def test_select_related_paths_ignores_callables_and_deduplicates() -> None:
    names = ["__str__", "order", lambda obj: obj, "order__customer__email", "order", "supplier"]
    assert select_related_paths(Shipment, names) == ("order", "order__customer", "supplier")


def test_no_relation_gives_empty_tuple() -> None:
    assert select_related_paths(Order, ["id", "total", "status"]) == ()
