# Dashboard

The admin index becomes a dashboard: KPI cards, the period's activity,
distributions, a top list and recent actions, chosen automatically from the
models each user can view (see [Configuration](configuration.md#dashboard)).
Users can arrange it, and you can add your own widgets.

## Arrange the dashboard

Click **Customize** next to the period selector:

* **Move** a widget by dragging its handle, or focus the handle and use the
  arrow keys (`Home` and `End` move it first or last). KPI cards move within
  their row, the other widgets within the grid.
* **Hide** a widget with its crossed-out eye. Hidden widgets are listed in the
  panel, with a button to show them again; a hidden widget is not computed.
* **Reset** restores the default layout. **Done** leaves the customisation mode.

The layout is kept **in the browser** (`localStorage`), per admin site and
user, like [saved views](change-lists.md#saved-views): no migration, nothing on
the server (ADR 0016). It holds only widget ids: a widget the user may no longer
see is not shown, whatever the layout says; a new widget appears at the end.
`KORA["customize_dashboard"] = False` removes the **Customize** button.

## Your own widgets

Subclass one of three kinds, implement one method and register the class.
`admin.py` is a good place: Django imports it at startup.

```python
# shop/admin.py
from django.db.models import F, Sum
from django.urls import reverse

from kora.dashboard import DistributionWidget, KpiWidget, ListWidget, Row, register


@register
class OrdersToShip(KpiWidget):
    title = "Orders to ship"
    models = ("shop.Order",)  # shown only to users who can view orders
    uses_range = False  # ignores the 7 / 30 / 90 days selector

    def get_value(self, request, period):
        return Order.objects.filter(status="paid").count()

    def get_url(self, request):
        return reverse("admin:shop_order_changelist") + "?status__exact=paid"


@register
class RevenueByCategory(DistributionWidget):
    title = "Revenue by category"
    models = ("shop.Order", "shop.Category")

    def get_segments(self, request, period):
        lines = OrderLine.objects.filter(order__placed_at__date__range=(period.start, period.end))
        revenue = (
            lines.values("product__category__name")
            .annotate(revenue=Sum(F("quantity") * F("unit_price")))
            .order_by("-revenue")
        )
        return [(row["product__category__name"], row["revenue"]) for row in revenue]


@register
class LowStock(ListWidget):
    title = "Low stock"
    models = ("shop.Product",)
    uses_range = False

    def get_rows(self, request, period):
        for product in Product.objects.order_by("stock")[:5]:
            url = reverse("admin:shop_product_change", args=[product.pk])
            yield Row(product.name, product.stock, url)
```

KPI widgets join the KPI cards; the others go in the grid, before the recent
activity. They look exactly like the automatic widgets, in both themes.

### The three kinds

| Class | Method to implement | Returns |
|---|---|---|
| `KpiWidget` | `get_value(request, period)` | A number, or `Kpi(value, previous=None, series=())`: `previous` adds the change in percent, `series` a trend line. `get_url(request)` may link the title. |
| `DistributionWidget` | `get_segments(request, period)` | `(label, value)` pairs, largest first. Beyond five, the rest is merged into "Other". |
| `ListWidget` | `get_rows(request, period)` | `Row(label, value, url=None)` or tuples, ranked. Ten at most are shown. |

Numbers may be `int`, `float` or `Decimal`. `period` is a `kora.dashboard.Period`:
`period.start` and `period.end` are the first and last days (dates, both
included), `period.days` the length, `period.previous_start` the first day of the
previous period of the same length.

### Attributes

| Attribute | Default | Meaning |
|---|---|---|
| `title` | required | Heading of the widget. May be a lazy translation. |
| `models` | `()` | Labels (`"app_label.ModelName"`) of the models the user must be allowed to view. |
| `uses_range` | `True` | Whether the data depends on the period selector; `False` computes it once per day. |
| `cache_timeout` | `None` | Seconds the data is cached, per user. `None` uses `KORA["dashboard_cache_ttl"]`, `0` disables the cache. |
| `key` | class name in snake case | Identifier in URLs and saved layouts (`custom.<key>`): lower-case letters, digits and `_`. |

Override `has_permission(self, request)` to restrict a widget further.

### Rules

* **Permissions.** A widget is shown, and its data served, only to users who can
  view every model of `models` and for whom `has_permission` returns `True`.
  Without `models`, only superusers see it unless `has_permission` says
  otherwise. Your methods run your own queries: filter them as your admin would
  (`get_queryset`, tenant...).
* **Safe output.** Labels are inserted as text, never as HTML. A link must be a
  path on the site (`/...`) or an `http(s)` URL; anything else is dropped.
* **Never breaks the page.** A widget whose method raises shows its error state
  with a retry button, and the error is logged to the `kora` logger.
* **Registration errors** (wrong base class, missing title, invalid `models` or
  `key`, two widgets with the same key) raise `ImproperlyConfigured` at startup.
  At most 12 registered widgets are shown.
* `unregister(Widget)` removes a widget, for instance one registered by a
  third-party app.
