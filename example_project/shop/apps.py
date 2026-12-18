"""The demo shop."""

from django.apps import AppConfig


class ShopConfig(AppConfig):
    """A small shop: categories, customers, products, orders and their lines."""

    name = "shop"
    default_auto_field = "django.db.models.BigAutoField"
