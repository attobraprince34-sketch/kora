# Keyboard

Kora lets you work in the admin without the mouse. Press `?` on any admin page
to see the shortcuts.

## Shortcuts

| Keys | Where | Action |
|---|---|---|
| `Ctrl K` / `⌘K` | everywhere | Open the command palette. |
| `/` | everywhere | Focus the search box of a change list, or open the palette elsewhere. |
| `j` / `k` | change lists | Move to the next / previous row. |
| `Enter` or `o` | change lists | Open the current row. |
| `x` | change lists | Select the current row for an action. |
| `p` | change lists | Open the [quick look](change-lists.md#quick-look) of the current row. |
| `n` | change lists | Add an object (the page's **Add** button). |
| `g` then `h` | everywhere | Go to the dashboard. |
| `Ctrl S` / `⌘S` | change forms | Save and continue editing. |
| `?` | everywhere | Show the list of shortcuts. |

* Single-key shortcuts never fire while you type in a field, while a dialog is
  open, or with `Ctrl`, `Alt` or `⌘` held: they do not take keys away from the
  browser or from your own scripts.
* A shortcut whose target is missing does nothing: `n` without add permission,
  `x` on a list without actions.
* `Ctrl S` clicks the form's own button (**Save and continue editing**, or
  **Save** when the admin hides it): validation and permissions are unchanged.
* `KORA["keyboard_shortcuts"] = False` turns them all off. `Ctrl K` belongs to
  the palette and stays.

## Palette commands

When the palette (`Ctrl K`) is empty, it lists:

* **Recently viewed**: the last objects you opened (up to 8, 5 shown before you
  type). Like [saved views](change-lists.md#saved-views), they are kept in the
  browser, per admin site and user, and are only links: opening one goes
  through the admin's permissions. Add forms and popups are not remembered.
* **Pages** and **Saved views**, as before.
* **Actions**: *Switch the theme*, *Keyboard shortcuts*, *Kora Doctor* (for
  superusers, when enabled) and *Log out*.

Type to filter all of them, then `Enter` to run the highlighted one.
