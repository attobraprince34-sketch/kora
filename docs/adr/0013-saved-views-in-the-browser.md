# ADR 0013 — Saved views kept in the browser

* Status: accepted (2026-12-20)
* Date: 2026-12-20

## Context

People who spend their day in the admin come back to the same filtered lists
("orders pending for more than 3 days"). Django has no way to save them. They can
be kept in two places:
* **in the browser** (`localStorage`): nothing to migrate, Kora stays a one-line
  install, but views do not follow the user to another browser and cannot be
  shared;
* **in a Kora table**: shareable and synchronised, but Kora would need
  `migrate`, while "no migration" is one of its promises.

## Decision

* **Views live in the browser.** The key is `kora.views.<site>.<user pk>`, so
  people sharing a browser keep their own views and two admin sites do not mix.
  A view is `{name, title, path, query}`: the change list path, its query string
  without the page number, and the model's plural name for the palette.
* **A view is only a link.** The server never reads the views. Opening one goes
  through `admin_view`, the model permissions and `get_queryset` like any page.
* **Stored data is untrusted.** Each view is checked on every read: a path must
  start with a single `/` (no `//`, no `javascript:`), names and titles are
  inserted with `textContent`, and an unreadable store is treated as empty.
* **Limits.** 20 views per list, 60 characters per name. When the browser refuses
  to store (private mode, quota), the bar says so.
* **`KORA["saved_views"]`** (default `True`) removes the bar and the palette
  group.

## Consequences

* No migration and no server state; nothing to clean when a user is deleted.
* Views are personal and per browser. Sharing views would need a table: an
  opt-in model can be added later without changing the stored format.
