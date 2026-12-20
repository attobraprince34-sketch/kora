# Change lists

Kora adds two things to every change list: date filters with a range, and
saved views. Neither needs any configuration.

## Date ranges

A date or datetime field named in `list_filter` keeps Django's shortcuts (Any
date, Today, Past 7 days, This month, This year, and No date / Has date for
nullable fields). Below them, a **From … To …** form filters on any range; both
days are included and either can be left empty.

```python
@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_filter = ["status", "placed_at"]  # placed_at gets the range form
```

* Days are read in the current time zone (`TIME_ZONE`, or the one activated by
  your middleware).
* The URLs are Django's: `placed_at__gte=2026-12-01` for the first day and
  `placed_at__to=2026-12-10` for the last day. Bookmarks of Django's shortcuts
  (`__gte` / `__lt`) keep working.
* A malformed date shows Django's usual "incorrect lookup" message (`?e=1`).

Only **bare names** change, and only when Django would use its own
`DateFieldListFilter`. Kora keeps:
* a filter class you chose: `("placed_at", MyDateFilter)`;
* a filter your project registered with `FieldListFilter.register`;
* an admin that overrides `get_list_filter`.

The filter is also available on its own:

```python
from kora.filters import DateRangeListFilter


class OrderAdmin(admin.ModelAdmin):
    list_filter = [("customer__created_at", DateRangeListFilter)]
```

Turn it off with `"date_range_filter"` in `KORA["disabled_features"]` or in an
admin's `kora_disabled_features`.

## Saved views

Filter, search or sort a list, then click **Save view** and give it a name
("Pending this week"). The view appears as a pill above the list, and in the
command palette (`Ctrl+K`) under *Saved views*. A list keeps up to 20 views.

* Views are kept **in the browser** (`localStorage`), one set per admin site
  and user: no migration, nothing stored on the server (ADR 0013). They do not
  follow you to another browser and are not shared with colleagues.
* A view is only a link to the list with its query string. Opening it goes
  through the admin like any other page: permissions and `get_queryset` apply.
* The page number is not saved.
* `KORA["saved_views"] = False` removes them.
