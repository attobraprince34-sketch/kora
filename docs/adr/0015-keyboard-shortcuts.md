# ADR 0015 — Keyboard shortcuts and palette commands

* Status: accepted (2026-12-20)
* Date: 2026-12-20

## Context

People who live in the admin want to move through lists and save forms without
the mouse. Single-key shortcuts are fast but risky: they can steal keys from
fields, from the browser, from screen readers or from the project's own scripts.
The palette already lists pages; it can also run commands and reopen recent
objects.

## Decision

* **Shortcuts act through the page.** Each shortcut focuses or clicks an element
  Django already rendered (`#searchbar`, a row's link, its `action-select`
  checkbox, the quick look button, `.object-tools a.addlink`, the `_continue` or
  `_save` button). No shortcut calls an endpoint: permissions, validation and
  CSRF stay those of the page, and a missing element means the shortcut does
  nothing.
* **Single keys only when safe.** They are ignored with `Ctrl`, `Alt` or `⌘`,
  while focus is in an editable element, and while a dialog is open. The only
  modified shortcut besides `Ctrl K` is `Ctrl S` / `⌘S`, and only on change
  forms. Sequences (`g h`) expire after 1.5 seconds.
* **The help is generated.** `?` opens a `<dialog>` built from the same table
  that drives the shortcuts, with translated labels from `kora-shortcuts-data`
  (`json_script`).
* **Commands are a closed list.** The palette gets `commands` from the server:
  each is either a URL (Kora Doctor, only when the user may open it) or the name
  of one of the commands `palette.js` knows (`theme`, `shortcuts`, `logout`).
  Nothing from the data is evaluated. Logging out submits Django's own
  `#logout-form` (POST with CSRF).
* **Recent objects live in the browser**, like saved views (ADR 0013): key
  `kora.recent.<site>.<user pk>`, 8 entries `{path, label, model}`, written by
  change pages from a `data-kora-recent` marker and checked on every read (a
  same-origin path, text inserted with `textContent`).
* **`KORA["keyboard_shortcuts"]`** (default `True`) removes the shortcuts, their
  help and the palette's *Keyboard shortcuts* command.

## Consequences

* No new endpoint and no server state.
* Shortcuts may collide with browser extensions that also use single keys; the
  setting turns them off.
* Recent objects are per browser and may name an object since deleted or no
  longer visible; opening it then shows the admin's usual 404 or 403.
