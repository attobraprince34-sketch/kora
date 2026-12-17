from django.contrib import admin
from django.db.models import QuerySet
from django.http import HttpRequest

from tests.testapp.models import Category, Customer, Order, OrderLine, Product, Shipment, Tag


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    search_fields = ("name",)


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

    def get_queryset(self, request: HttpRequest) -> QuerySet[Order]:
        queryset: QuerySet[Order] = super().get_queryset(request)
        return queryset.exclude(status=Order.Status.CANCELLED)


admin.site.register(OrderLine)
admin.site.register(Shipment)
admin.site.register(Tag)
