"""Plain Django admin classes: Kora improves them without any change.

The only Kora attribute here is ``kora_kpi_sum``, optional: it adds a KPI card with
the sum of the orders' totals to the dashboard.
"""

from django.contrib import admin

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
