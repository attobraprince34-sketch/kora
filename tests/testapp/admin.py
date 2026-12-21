from django.contrib import admin
from django.db.models import QuerySet
from django.http import HttpRequest

from tests.testapp.models import (
    Brand,
    BrandPhoto,
    Category,
    Customer,
    Order,
    OrderLine,
    Product,
    Shipment,
    Tag,
)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    search_fields = ("name",)


class BrandPhotoInline(admin.TabularInline):
    model = BrandPhoto
    extra = 1


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    """Default columns: Kora adds a thumbnail of ``logo``; images previewed on the form."""

    inlines = (BrandPhotoInline,)


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    search_fields = ("first_name", "last_name", "email")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    """Displays a FK in ``list_display`` without ``list_select_related``."""

    list_display = ("name", "category", "price", "status")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    """Fully customised admin: Kora must leave every customisation untouched."""

    list_display = ("id", "customer", "status", "total")
    list_select_related = ("customer",)
    raw_id_fields = ("customer",)
    list_filter = ("status",)
    kora_kpi_sum = ("total",)

    def get_queryset(self, request: HttpRequest) -> QuerySet[Order]:
        queryset: QuerySet[Order] = super().get_queryset(request)
        return queryset.exclude(status=Order.Status.CANCELLED)


@admin.register(Shipment)
class ShipmentAdmin(admin.ModelAdmin):
    """Displays a nullable FK: Django < 6.1 does not join it (N+1)."""

    list_display = ("id", "order", "supplier", "shipped_on")


@admin.register(Tag)
class FragileTagAdmin(admin.ModelAdmin):
    """Refuses to be subclassed: Kora must keep it as is and it must keep working."""

    def __init_subclass__(cls, **kwargs: object) -> None:
        message = "FragileTagAdmin cannot be subclassed"
        raise TypeError(message)


@admin.register(OrderLine)
class OrderLineAdmin(admin.ModelAdmin):
    """Explicit opt-out."""

    kora_enabled = False
