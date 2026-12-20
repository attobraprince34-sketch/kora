# ADR 0014 — Related objects and quick look: two read-only JSON endpoints

* Status: accepted (2026-12-20)
* Date: 2026-12-20

## Context

Two questions come up all day in an admin:
* "what depends on this object?" (a customer's orders, a category's products):
  Django answers it only on the delete confirmation page;
* "what is in this row?": opening each object and coming back to the list loses
  the filters and the scroll position.

Both read objects the user may not be allowed to see, and both must not slow the
pages down.

## Decision

* **Two JSON endpoints behind `admin_view`**, `/admin/kora/related/` and
  `/admin/kora/peek/`. They take only `model` (`app_label.model_name`) and `id`
  (quoted as in admin URLs); anything else is a 400.
* **The object is read as the change page reads it** (`kora.objects.find_object`):
  the model must be registered on the site; the module and view permissions are
  checked, then `get_object()` (so `get_queryset(request)`: rows the admin hides
  are a 404), then `has_view_permission(request, obj)`.
* **Related objects** are the reverse relations of the model:
  * only from models the user may view (`permissions.visible_model_admins`);
  * counted through the related admin's `get_queryset(request)`;
  * linked to the related change list filtered with Django's own lookup
    (`<fk>__<target>__exact`, as `RelatedFieldListFilter` builds it);
  * with an add link only for users with the add permission.
  
  Inlines and hidden relations are skipped, and at most 12 relations are
  counted. Each count runs in a savepoint; a failure is logged and skipped.
* **The quick look** shows the fields of `get_fieldsets(request, obj)` through
  `lookup_field` and `display_for_field`, as the change page shows read-only
  fields:
  * values are plain text (tags stripped), inserted with `textContent`;
  * fields whose name matches Django's secret pattern are left out;
  * at most 40 fields are shown.
* **Loaded on demand** by `related.js` (after the change page) and `peek.js` (on
  click). Their URLs are reversed in Python: a site without Kora's URLs simply
  gets neither, and its pages keep working.
* `KORA["related_objects"]` and `KORA["quick_peek"]` turn them off.

## Consequences

* The change form does not wait for the counts; the quick look adds no query to
  the change list.
* A model pointing twice to the same model gets two groups, named after their
  fields.
* Generic relations (`contenttypes`) are not listed.
