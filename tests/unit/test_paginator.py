import pytest
from django.db.models import Count
from django.test import override_settings

from kora import compat, paginator
from kora.paginator import EstimatedCountPaginator
from tests.testapp.models import Category, Product


@pytest.fixture
def estimate(monkeypatch: pytest.MonkeyPatch) -> list[int | None]:
    value: list[int | None] = [1_000_000]
    monkeypatch.setattr(paginator, "estimate_rows", lambda model, using: value[0])
    return value


@pytest.fixture
def categories(db: None) -> None:
    Category.objects.bulk_create(Category(name=f"C{i}", slug=f"c{i}") for i in range(3))


def test_large_unfiltered_table_uses_the_estimate(
    estimate: list[int | None], categories: None
) -> None:
    pages = EstimatedCountPaginator(Category.objects.order_by("pk"), 100)
    assert (pages.count, pages.is_estimated, pages.num_pages) == (1_000_000, True, 10_000)


@pytest.mark.parametrize(
    "queryset",
    [
        lambda: Category.objects.order_by("pk").filter(name="C1"),
        lambda: Category.objects.order_by("pk").distinct(),
        lambda: Category.objects.order_by("pk")[1:],
        lambda: Category.objects.values("slug").annotate(n=Count("id")).order_by("slug"),
        lambda: Category.objects.all().union(Category.objects.all()).order_by("pk"),
    ],
    ids=["filter", "distinct", "slice", "group_by", "union"],
)
def test_filtered_querysets_are_counted(
    estimate: list[int | None], categories: None, queryset
) -> None:
    pages = EstimatedCountPaginator(queryset(), 100)
    assert not pages.is_estimated
    assert pages.count <= 3


@override_settings(KORA={"estimated_count_threshold": 2_000_000})
def test_estimate_below_threshold_is_not_used(
    estimate: list[int | None], categories: None
) -> None:
    pages = EstimatedCountPaginator(Category.objects.order_by("pk"), 100)
    assert (pages.count, pages.is_estimated) == (3, False)


def test_no_statistics_gives_exact_count(estimate: list[int | None], categories: None) -> None:
    estimate[0] = None
    pages = EstimatedCountPaginator(Category.objects.order_by("pk"), 100)
    assert (pages.count, pages.is_estimated) == (3, False)


def test_plain_lists_are_counted(estimate: list[int | None]) -> None:
    pages = EstimatedCountPaginator([1, 2, 3], 2)
    assert (pages.count, pages.num_pages, pages.is_estimated) == (3, 2, False)


def test_page_past_the_real_end_is_empty_not_an_error(
    estimate: list[int | None], categories: None
) -> None:
    pages = EstimatedCountPaginator(Category.objects.order_by("pk"), 2)
    assert list(pages.page(2).object_list) == list(Category.objects.order_by("pk")[2:])
    assert list(pages.page(500).object_list) == []


@pytest.mark.django_db
def test_queryset_is_unfiltered() -> None:
    assert compat.queryset_is_unfiltered(Product.objects.all())
    assert compat.queryset_is_unfiltered(
        Product.objects.select_related("category").order_by("name")
    )
    assert not compat.queryset_is_unfiltered(Product.objects.filter(is_active=True))
    assert not compat.queryset_is_unfiltered(Product.objects.exclude(stock=0))
