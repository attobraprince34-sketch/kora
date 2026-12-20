# ADR 0016 — Customisable dashboard and custom widgets

* Status: accepted (2026-12-20); the layout part was withdrawn on 2026-12-20, see below
* Date: 2026-12-20

## Context

The dashboard chooses its widgets automatically (ADR 0008). People want to put
what matters to them first and hide the rest; developers want numbers the
automatic rules cannot guess ("orders to ship", "low stock").

## Decision

* **The layout lives in the browser**, like saved views (ADR 0013): key
  `kora.layout.<site>.<user pk>`, value `{order: [ids], hidden: [ids]}`. It only
  ever reorders and hides widgets the server rendered for this user: unknown ids
  are ignored, so a layout can never reveal a widget. Hidden widgets are not
  fetched. KPI cards and grid widgets keep their own containers (the grid's
  spans depend on the kind).
* **Moving is accessible.** Each widget gets a handle (a button): pointer drag,
  or arrow keys, `Home` and `End` on the focused handle, with the new position
  announced in a live region. Drag listeners sit on the document, as moving a
  card in the DOM drops pointer capture.
* **Custom widgets reuse the three data kinds** the front end already draws:
  KPI, distribution and ranked list. A developer subclasses `KpiWidget`,
  `DistributionWidget` or `ListWidget`, implements one method and calls
  `register`. Kora formats and validates the result (finite numbers, text
  labels, links limited to site paths and http(s)), so a widget cannot inject
  HTML or script and needs no template or JavaScript.
* **Same access rule as every widget.** A custom widget is part of the layout
  only if the user can view all of its `models` and `has_permission(request)`
  is true (superusers only without `models`, so a forgotten rule denies). The
  widget endpoint rebuilds that layout, so an id is never a capability.
* **Cached per user.** Custom data may depend on the user, so its cache scope is
  always the user; `cache_timeout` overrides `dashboard_cache_ttl`.
* **`KORA["customize_dashboard"]`** (default `True`) removes the customisation
  mode; custom widgets do not depend on it.

## Consequences

* No migration, no server state; a layout does not follow the user to another
  browser.
* Custom widgets cannot draw new chart types. A fourth kind, if needed, would be
  added with its renderer rather than opening the page to arbitrary HTML.
* At most 12 custom widgets are shown, to keep the page light.

## Withdrawal of the layout (2026-12-20)

The **Customize** mode (reordering and hiding widgets, the `kora.layout.*` key
and `KORA["customize_dashboard"]`) was removed before any release, at the
maintainer's request: the automatic layout is the product, and one more mode
was more interface than it was worth. Custom widgets stay as decided above.
