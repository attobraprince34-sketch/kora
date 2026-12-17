# ADR 0002 — URL wiring and augmentation trigger, without touching `urls.py`

* Status: accepted (2026-12-17)
* Date: 2026-12-17

## Context

Kora needs its own endpoints (widget JSON, global search, FK search, theme CSS)
under the admin prefix, but the developer must not edit `urls.py`.

Kora must also augment admins **after** all of them are registered. `"kora"` has to
precede `django.contrib.admin` in `INSTALLED_APPS` so that its templates win, which
means `KoraConfig.ready()` runs **before** `AdminConfig.ready()` (which calls
`autodiscover()`): the registry is empty at that time.

## Decision

In `KoraConfig.ready()`, `bootstrap` wraps two methods **of the `admin.site`
instance** (not of the `AdminSite` class, not of any module):

* `get_urls()`: on its first call, run `ensure_augmented(site)` (idempotent, guarded
  by a lock), then return `[path("kora/", include(kora_urls)), *original_urls]`.
  Every Kora view is wrapped with `site.admin_view(...)`.
* `each_context(request)`: add a `kora` key (settings, sidebar tree, flags). Templates
  use the presence of this key to decide whether to render Kora or stock Django.

`admin.site.urls` is evaluated when the root URLconf is imported, which happens
before any admin view runs and after every `admin.py` was imported by
`autodiscover()`. Registrations done in `urls.py` *before* `admin.site.urls`
(a common pattern) are also covered.

Other `AdminSite` instances are not wrapped: no `kora` context key, stock rendering.

## Consequences

* + No change to `urls.py`, Kora URLs are namespaced `admin:kora_*`.
* + Single, explicit trigger point; testable (`ensure_augmented` is public for tests
  and for the system check).
* − Admins registered after the first URLconf load are not augmented (logged).
* − If a project never routes `admin.site.urls` (e.g. only a custom site), Kora is
  inactive — consistent with "V1 = default site only".
* − Instance-level wrapping is still a form of patching, limited to one object Kora
  is explicitly documented to enhance; reversible by removing the app.
