# ADR 0010: Accessible colours for any accent, translation catalogs, browser tests

* Status: accepted (2026-12-17)
* Date: 2026-12-17

## Context

Kora targets WCAG 2.2 AA in both themes while letting projects choose any accent
colour. A phase 8 audit, written as tests, found that links derived from the accent
by a fixed CSS `color-mix` fell to 2.4 to 3.5:1 for light accents (yellow, white) or a
black accent in the dark theme. Button text on mid-tone accents (`#6666ff`) reached
neither 4.5:1 with white nor with near-black `#111827`, and form field borders were
at 1.65:1 (WCAG 1.4.11 asks 3:1).

Kora also ships French and English, and its JavaScript must not carry strings of
its own.

## Decision

* **Colours are computed, not assumed.** `kora/ui.py` computes, from the accent:
  the button foreground (white or pure black: the better of the two always reaches
  √21 ≈ 4.58:1), and one link colour per theme (`accent_text`): the accent blended
  towards black (light theme) or white (dark theme) in 5 % steps until it reaches
  4.5:1 on every page background and on the accent-tinted selection. Values travel
  as `<meta>` tags and are applied through the CSSOM (ADR 0005); the CSS
  `color-mix` stays as a fallback. A readable accent is left untouched.
* **Tokens are tested.** `tests/unit/test_contrast.py` parses `tokens.css`: text,
  muted and status colours ≥ 4.5:1 on every background of both themes, field
  borders (`--kora-input-border`) ≥ 3:1, the system dark theme identical to the
  explicit one, Python's copy of the backgrounds identical to the CSS, and 216
  accents across the RGB cube.
* **Every user-visible string is translated in Python or templates.** JavaScript
  receives its strings with `json_script` or a `<meta>` tag. Plurals are never
  assembled client-side (`"Results: %(count)s"`, not `"%(count)s results"`).
* **Catalogs live in `kora/locale/{en,fr}`, compiled `.mo` committed.**
  `nox -s i18n` regenerates them (GNU gettext, `--add-location=file` so moving code
  does not churn the files); the CI runs it with `--check`. A unit test compares
  each `.mo` with its `.po` (no gettext needed), requires a complete French
  catalog without fuzzy entries and identical `%(name)s` placeholders.
* **Browser tests are a separate session.** `tests/e2e` (Playwright, Chromium) runs
  in `nox -s e2e` with `KORA_E2E=1` and an on-disk SQLite database: the live server
  answers from several threads, which an in-memory database serialises. Each test
  fails on any JavaScript error or HTTP error response. Elsewhere the module is
  skipped with that reason.

## Consequences

* The default link colour is now the accent itself in the light theme (it already
  passes); a configured accent never produces unreadable links or button text.
* Adding a user-visible string means running `nox -s i18n` and translating it,
  or the CI fails.
* Browser tests cover what unit tests cannot (focus, keyboard, downloads, themes)
  without slowing down the 20-session matrix.
