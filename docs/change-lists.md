# Lists and objects

Kora adds image thumbnails, date filters with a range, saved views and a quick
look to change lists, and image previews and a related objects panel to change
pages. None of them needs any configuration.

![A change list with Kora](images/change-list.png)

## Images

A model with an `ImageField` shows its images without any code (ADR 0019):

* **Change list:** a 40 × 40 thumbnail in the first column, linked to the object
  like its name. Only when `list_display` is Django's default; a list whose
  columns you chose stays as it is. CSV and Excel exports write the image's path.
* **Change form:** the stored image above Django's file input, for every
  `ImageField` of the form and of its inlines. A newly chosen image is shown
  before the form is saved; ticking **Clear** dims it.
* **Quick look:** the image above the fields, when the form shows the image
  field.

```python
@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    kora_image_field = "photo"  # the first ImageField by default; None for none

    def kora_image_url(self, obj):  # optional: a lighter image for lists
        return obj.photo_small.url if obj.photo_small else None
```

Kora does not resize images (that would need Pillow and storage): lists load the
stored files lazily, at a small size. Give `kora_image_url` a resized version
when the originals are heavy. Disable with the feature keys `image_thumbnails`
(lists) and `image_preview` (forms), see [Configuration](configuration.md).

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

## Quick look

Each row of a change list gets an eye button next to its link (shown on hover,
and always on touch screens and to the keyboard). It opens a side panel with the
object's fields, without leaving the list; **Open** goes to its change page.

* The fields are those of the change form (`get_fieldsets`), read like Django's
  read-only fields: admin methods in `readonly_fields` are shown too, as plain
  text. At most 40 fields, 10 values per many-to-many field.
* Fields whose name looks secret (`password`, `token`, `api_key`, `secret`…, as
  in Django's error reports) are left out.
* The object's image comes first: its first `ImageField` (or `kora_image_field`,
  see [Configuration](configuration.md#per-admin-attributes)), only if the form
  shows that field, or the URL given by `kora_image_url`.
* The object comes from the admin's `get_object()`, so from
  `get_queryset(request)`, and needs `has_view_permission(request, obj)`.

`KORA["quick_peek"] = False` removes it.

## Related objects

The change page of an object ends with a **Related objects** card: one line per
model pointing to it (a customer's orders, a category's products), with the
number of objects, a link to the list filtered on this object, and an **Add**
link that pre-fills the relation.

* Loaded after the page, so it never slows the form down.
* Only models the user may view are listed; counts go through the related
  admin's `get_queryset(request)`, so row filters apply. The Add link needs the
  add permission.
* Relations already edited as inlines, and hidden ones (`related_name="+"`), are
  left out. At most 12 relations, one `COUNT` each (on the foreign key's index).
* The card is hidden when nothing points to the object.

`KORA["related_objects"] = False` removes it.
