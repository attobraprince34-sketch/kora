# ADR 0009: Command palette, global search and CSV export

* Status: accepted (2026-12-17)
* Date: 2026-12-17

## Context

The palette must reach any model page and find objects across the admin, and
every change list must offer a CSV export. Both are cross-model features, so they
are the easiest way to leak a model or a row the user cannot see, and the easiest
way to fire expensive queries (`LIKE '%q%'` on many tables, exports of millions of
rows).

## Decision

* **Navigation reuses Django's own app list.** Palette pages come from the
  `available_apps` that `AdminSite.each_context` already built for the page (module
  and model permissions applied by Django). They are injected with `json_script`
  and filtered in the browser: no endpoint, no extra query.
* **Object search delegates to each admin.** `/admin/kora/search/` (behind
  `admin_view`) accepts only `q`, 2 to 100 characters after stripping (anything else:
  400). It searches only admins the user can view
  (`permissions.visible_model_admins`) that declare `search_fields`, with
  `get_search_results(request, get_queryset(request), q)`, so a project's custom
  search and row-level filtering apply unchanged. Each object is re-checked with
  `has_view_permission(request, obj)`. Admins without `search_fields` are not
  searched (Q12): searching introspected fields would scan tables the developer
  never chose to expose to search.
* **Bounded fan-out.** At most 10 models (in `label_lower` order), 5 rows per model
  (one more is fetched to know whether there are more), 20 in all; the response's
  `truncated` flag says when results were cut. The client debounces (200 ms) and
  aborts stale requests.
* **Failure isolation.** Each model is searched in a savepoint on its read
  database; an exception is logged on the `kora` logger and the model is skipped.
* **CSV export is an action, not an endpoint.** It goes through Django's action
  machinery (selection, "select all", CSRF, permissions), with the change list's
  own columns (`get_list_display`). The `CsvExportMixin.get_actions` override has
  the Django 6.1 `action_location` signature (no deprecation warning); the action
  only exists on change lists. `compat.parent_actions` and `compat.build_action`
  hide the tuple vs `Action` difference between versions.
* **Streaming and injection-safe.** `StreamingHttpResponse` over
  `QuerySet.iterator(chunk_size=2000)` with the displayed relations joined; a UTF-8
  BOM for spreadsheets. Text cells starting with `= + - @ \t \r` are prefixed with
  `'`; numbers are written as numbers (a negative amount stays a number).

## Consequences

* A project gets global search for exactly the admins it made searchable; adding
  `search_fields` is the way to opt a model in.
* The export reflects what the user sees, not the whole model: columns hidden
  from the change list are not exported.
* A customised `get_actions` disables the export for that admin (Kora never
  overrides a customisation); the developer can add `kora_export_csv` to
  `actions` explicitly.
