# ADR 0008: Dashboard with lazy widgets, request-scoped ids and a scoped cache

* Status: accepted (2026-12-17)
* Date: 2026-12-17

## Context

The index page must show KPIs, curves, donuts, a top list and recent activity for
any project, without configuration, without slowing the index down, and without
ever exposing a model or row the user cannot see (including through the cache or
through a guessed URL). Projects frequently filter rows in `get_queryset`
(multi-tenancy).

## Decision

* **Selection is pure.** `builders.build_layout` turns model profiles and the
  admins' `kora_dashboard` / `kora_kpi_sum` attributes into a `DashboardLayout` of
  `WidgetSpec`s. No query, fully unit tested. Ordering: forced models, project
  models, `django.contrib` models (not by table size, which would need queries).
* **The page never aggregates.** `each_context` adds a `LazyDashboard` callable;
  only `admin/index.html` resolves it (once). The page renders skeletons and
  `dashboard.js` fetches each widget from `/admin/kora/widget/<id>/`.
* **An id is not a capability.** The endpoint rebuilds the layout from the models
  the current user can view (`permissions.visible_model_admins`) and serves the id
  only if it belongs to it; otherwise 404, the same answer as an unknown id.
* **Row-level filtering is honoured.** Every query starts from
  `model_admin.get_queryset(request)`; top lists only show related objects present
  in the related admin's queryset.
* **Cache scope.** Payloads are cached for `dashboard_cache_ttl` seconds under a key
  holding the version, a generation counter, the widget, the period, the day, time
  zone, language and a scope: global when every admin involved uses Django's own
  `get_queryset`, the user otherwise. `kora.dashboard.invalidate()` bumps the
  generation. A failing cache backend falls back to computing.
* **Activity feed** (plan Q6): everyone's actions with `admin.view_logentry`,
  otherwise the user's own; always restricted to models the user can view. Not
  cached.
* **Failures are contained.** A failing dashboard renders the stock index; a
  failing widget answers JSON 500 (logged) and shows an error state with "Retry".
* **Charts** (ADR 0004): uPlot for the line chart, SVG for donuts and sparklines.
  Series colours come from a fixed, validated categorical palette (colour-vision
  deficiency checked on Kora's light and dark surfaces), never from the configurable
  accent. Variations are neutral (arrow + signed number): Kora cannot know whether
  "up" is good. Every chart value is also reachable without hovering (legend
  values, table view).

## Consequences

* + Fast index; secure by construction; works with multi-tenant admins.
* − Per-user cache entries for admins with a custom `get_queryset`.
* − Widgets need JavaScript; without it the cards stay as skeletons (the sidebar
  and every admin page still work).
