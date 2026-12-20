"""Plain Django admin classes: Kora improves them without any change.

Two optional Kora additions: ``kora_kpi_sum`` adds a KPI card with the sum of the
orders' totals, and the widgets at the end add three cards of our own.
"""

from collections.abc import Iterator
from decimal import Decimal

from django.contrib import admin
from django.db.models import Count, F, Sum
from django.db.models.functions import TruncDate
from django.http import HttpRequest
from django.urls import reverse

from kora.dashboard import DistributionWidget, Kpi, KpiWidget, ListWidget, Period, Row, register
from shop.models import Category, Customer, Order, OrderLine, Product


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    search_fields = ["name"]


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    search_fields = ["first_name", "last_name", "email"]
    list_filter = ["is_vip", "city"]


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    search_fields = ["name", "sku"]
    list_filter = ["status", "category", "released_on"]


class OrderLineInline(admin.TabularInline):
    model = OrderLine
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    inlines = [OrderLineInline]
    list_filter = ["status", "placed_at"]
    kora_kpi_sum = ["total"]


@register
class OrdersToShip(KpiWidget):
    """Paid orders waiting to be shipped, with those placed each day of the period."""

    title = "Orders to ship"
    models = ("shop.Order",)

    def get_value(self, request: HttpRequest, period: Period) -> Kpi:
        """Count the paid orders; the curve shows when they were placed."""
        paid = Order.objects.filter(status=Order.Status.PAID)
        per_day = dict(
            paid.filter(placed_at__date__range=(period.start, period.end))
            .annotate(day=TruncDate("placed_at"))
            .values("day")
            .annotate(count=Count("id"))
            .values_list("day", "count")
        )
        series = [per_day.get(day, 0) for day in period.dates()]
        return Kpi(paid.count(), series=series)

    def get_url(self, request: HttpRequest) -> str:
        """Link to the list of paid orders."""
        return reverse("admin:shop_order_changelist") + "?status__exact=paid"


@register
class RevenueByCategory(DistributionWidget):
    """Revenue of the period's orders, per product category."""

    title = "Revenue by category"
    models = ("shop.Order", "shop.Category")

    def get_segments(self, request: HttpRequest, period: Period) -> list[tuple[str, Decimal]]:
        """Sum the order lines of the period per category."""
        lines = OrderLine.objects.filter(
            order__placed_at__date__range=(period.start, period.end)
        ).exclude(order__status=Order.Status.CANCELLED)
        revenue = (
            lines.values("product__category__name")
            .annotate(revenue=Sum(F("quantity") * F("unit_price")))
            .order_by("-revenue")
        )
        return [(row["product__category__name"], row["revenue"]) for row in revenue]


@register
class LowStock(ListWidget):
    """Published products with the smallest stock."""

    title = "Low stock"
    models = ("shop.Product",)
    uses_range = False

    def get_rows(self, request: HttpRequest, period: Period) -> Iterator[Row]:
        """List the five published products with the least stock."""
        products = Product.objects.filter(status=Product.Status.PUBLISHED)
        for product in products.order_by("stock", "name")[:5]:
            url = reverse("admin:shop_product_change", args=[product.pk])
            yield Row(product.name, product.stock, url)
