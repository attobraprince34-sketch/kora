# V1 implementation plan

> Status: **draft (Phase 0)**, waiting for maintainer validation. Questions Q1–Q12
> at the bottom must be answered (or the proposed defaults accepted) before Phase 1.

## Phase 1 — Foundation

**Deliverables:** `pyproject.toml` (hatchling, `src/` layout, ruff/mypy/pytest config,
`dev` dependency group), `src/kora/{__init__,apps,bootstrap,conf,checks,compat}.py`,
`tests/settings.py` (DB selected by `KORA_TEST_DB=sqlite|postgres|mysql`),
`tests/testapp` (models covering FK, nullable FK, choices, booleans, numerics,
`auto_now_add`, date-only, no date, custom admin, failing admin, unregistered
related model), `noxfile.py`, `.github/workflows/ci.yml` (lint, mypy, matrix, PG/MySQL
services, build + `twine check`), `.pre-commit-config.yaml`, `LICENSE`, `CHANGELOG.md`,
architecture contract test (layer imports).

**Exit criteria:** `ruff`, `mypy --strict`, `pytest` green locally (SQLite);
CI green on the full matrix once a remote exists (Q10). `KoraSettings` tested
(defaults, valid overrides, unknown key → check warning, bad type → check error).

## Phase 2 — Introspection

**Deliverables:** `introspection/profile.py`, `heuristics.py`; unit tests: one per rule
and edge cases (abstract/proxy/unmanaged models, multi-table inheritance, swapped
user model, `GenericForeignKey`, `ArrayField`/JSON ignored, `kora_date_field` pointing
to a missing field → system check).

**Exit criteria:** 100 % branch coverage on `heuristics.py`; `build_profile` proven
query-free (`django_assert_num_queries(0)`).

## Phase 3 — Augmentation engine

**Deliverables:** `augment/{base,registry,engine}.py`, `is_customised()`,
`features/select_related.py`, `features/smart_list_display.py`, bootstrap wiring
(`get_urls`/`each_context` wrappers, ADR 0002).

**Tests:** every registered admin augmented (incl. `auth.UserAdmin`); customised
attributes untouched (parametrised over every attribute/method each feature can
touch); `kora_enabled = False`; per-feature opt-out (settings and admin attribute);
admin whose `__init__`/introspection raises → original admin kept and still serves
its change list; `manage.py check` green with augmentation; N+1 removed
(`django_assert_num_queries` on a change list with FK columns: constant query count
for 1 vs 50 rows).

## Phase 4 — Performance

**Deliverables:** `db/counting.py` + backends, `paginator.py`,
`features/estimated_count.py`, `features/fk_autocomplete.py`, Kora FK search view.

**Tests:** strategies on real PostgreSQL and MySQL (ANALYZE'd table → estimate,
fresh table → `None`, filtered queryset → real count); captured SQL contains no
`COUNT(*)` on an unfiltered large list (PG); out-of-range page clamped; FK widget
selection (registered with/without `search_fields`, unregistered → raw id);
FK search endpoint: anonymous, staff without view perm, field not on a registered
admin, `limit_choices_to` respected, parameter validation.

## Phase 5 — Front-end and theme

**Deliverables:** `frontend/` (package.json with pinned versions, `build.mjs`,
Tailwind v4, tokens), `kora.js` / `kora.css` / `kora-theme.js` / Inter woff2,
templates (`admin/base.html`, `login.html`, `nav_sidebar.html`, `pagination.html`),
`theme.css` view, `scripts/check_asset_budget.py`, CI job "assets reproducible + budget".

**Tests:** template rendering on every Django version (sidebar, breadcrumbs, login);
project overriding `admin/base_site.html` still gets the Kora shell; second
`AdminSite` renders stock; no inline `<script>` without `src`/`type=application/json`
and no `style=` attribute in Kora-rendered HTML (HTML parser test); CSP header test
with Django 6's CSP middleware where available.

## Phase 6 — Dashboard

**Deliverables:** `dashboard/{widgets,builders,queries,cache}.py`, `index.html`,
widget endpoint, `dashboard.js`, `charts.js` (uPlot + SVG donut), activity feed.

**Tests:** builders (pure, from profiles); queries on SQLite/PG/MySQL (`TruncDate`
timezone handling); cache keys (global vs per user when `get_queryset` is
customised); permissions: user without view perm never sees the model in the page
HTML, and gets 403/404 on the widget URL; `range` whitelist; activity feed rule (Q6).

## Phase 7 — Command palette and CSV export

**Deliverables:** `search/global_search.py`, search endpoint, `palette.js`
(dialog, `aria-activedescendant`, focus trap, `Ctrl/Cmd+K`), `features/csv_export.py`.

**Tests:** search only on visible models with `search_fields`, uses
`get_search_results(request, get_queryset(request), q)`, per-model and global caps,
min length; forbidden objects never returned (direct URL tests); CSV streaming
(`StreamingHttpResponse`, constant memory on 10 k rows), formula-injection
escaping, action only offered with view permission.

## Phase 8 — i18n, accessibility, polish

**Deliverables:** `locale/{fr,en}` `.po` + compiled `.mo`, CI check "`.mo` up to date",
empty/error states, contrast check of tokens (script computing WCAG ratios on both
themes), Playwright smoke tests (login, dashboard, `Ctrl+K`, theme toggle, list, form).

## Phase 9 — Example project and docs

**Deliverables:** `example_project/` (Category, Customer, Product, Order, OrderLine),
`seed_demo` (~100 000 orders, bulk_create, deterministic seed, no Faker dependency),
README (screenshots/GIF, 2-line install, honest comparison table), MkDocs Material
site, `CHANGELOG.md` 0.1.0, `python -m build` + `twine check` + install-the-wheel
smoke test in CI.

---

## Risks

| # | Risk | Impact | Mitigation |
|---|---|---|---|
| R1 | `KoraConfig.ready()` runs before admin autodiscovery (kora must be first). | Nothing to augment at `ready()`. | Augment lazily on first `get_urls()` (ADR 0002). |
| R2 | Restyling Django's admin DOM, which changes between 4.2 → 6.1. | Visual regressions per version. | Selectors isolated in one CSS layer, template tests and Playwright on oldest + newest Django. |
| R3 | Dashboard aggregations on large, unindexed date columns. | Slow index page. | Lazy widgets, cache, cap on models/widgets, date filters only on detected field, per-widget error state; document indexing advice. |
| R4 | Row-level security implemented in `get_queryset` (multi-tenant admins). | Leak through dashboard/search/estimates. | Always aggregate/search on `get_queryset(request)`; estimates only when the queryset has no `WHERE`; per-user cache scope when `get_queryset` is customised. |
| R5 | `LogEntry.object_repr` reveals objects the user cannot see. | Information leak. | Activity rule Q6; filter by content types the user can view. |
| R6 | Global search fan-out (`LIKE '%q%'` on N big tables). | Slow palette. | Only admins with `search_fields`, ≤ 5 results/model, ≤ 10 models, min 2 chars, debounce client side. |
| R7 | Estimated counts wrong (MySQL ±40 %, stale stats). | Pagination oddities. | "≈" label, clamp out-of-range pages, threshold. |
| R8 | Strict CSP vs. theme flash and dynamic accent colour. | FOUC or CSP violations. | Blocking external theme script + generated `theme.css` (ADR 0005). |
| R9 | `mypy --strict` with a multi-version code base. | Noise in `compat.py`. | Type-check against latest Django; `compat.py` exposes typed wrappers. |
| R10 | Budget 200 KB with uPlot + Tailwind output. | CI failure late. | Budget check from Phase 5 day one; uPlot ≈ 50 KB, target ≤ 140 KB total. |
| R11 | `RelatedFieldListFilter` on a large FK loads every row (another perf trap). | Slow change lists despite Kora. | Out of V1 scope; documented in `performance.md`, candidate for V1.1. |
| R12 | Phase 1 exit criterion "nox green on the full matrix" is not reproducible on this Windows machine (needs 5 Pythons + PG + MySQL). | Can't prove it locally. | Local: SQLite on available Python; full proof = GitHub Actions (needs Q10). Docker Desktop can run PG/MySQL locally if desired. |

---

## Contradictions and ambiguities found in the brief (with proposed resolution)

**Q1 — Conflicting project rules. RESOLVED (2026-12-17): Kora is a new, independent project; `kora/CLAUDE.md` states that the Desktop file does not apply.** Original note: `C:\Users\…\Desktop\CLAUDE.md` belongs to
the *Tontine REMUCI* project but sits in a parent folder, so it is loaded for Kora too.
It conflicts with this brief: it requires Django REST Framework, PostgreSQL only and
"never SQLite" in tests, `uv`, French docs, a `src/modules/` layout, `make check`, etc.
*Proposal:* move that file into the REMUCI project folder, or add a
`kora/CLAUDE.md` stating that only the Kora brief applies here. Until then I follow the
Kora brief for everything in `kora/`.

**Q2 — Version matrix includes end-of-life versions.** Django 4.2, 5.0, 5.1 and Python 3.10
are end of life on today's date, and Django 4.2 doesn't support Python ≥ 3.13.
*Proposal:* ADR 0007 (support 4.2, 5.2, 6.0, 6.1; 5.0/5.1 best effort; exclude invalid pairs).

**Q3 — "Compiled at release" vs "static/kora/ generated, versioned".** §4 says assets are
built at release time; §5.1 says they are committed. *Proposal:* commit them, and CI
checks that they are reproducible (ADR 0004).

**Q4 — `Feature.applies` signature.** §5.2.2 uses `applies(model, admin_cls, profile)`,
§5.2.3 uses `applies(ctx)`. *Proposal:* `AugmentContext` dataclass (model, admin_cls,
profile, settings, site), as in §5.2.3.

**Q5 — Template to override.** The brief lists `admin/base_site.html`. Many projects
override that file themselves (branding), which would silently disable the Kora theme.
*Proposal:* hook into `admin/base.html` via recursive extends (ADR 0005); also add
`nav_sidebar.html` and `pagination.html` to the list of minimal overrides.

**Q6 — Recent activity feed scope. RESOLVED (phase 6): implemented as proposed.** Django's index shows only the *current user's*
actions. Showing everyone's actions exposes other staff activity and `object_repr` of
possibly filtered objects. *Proposal:* all actions if the user has
`admin.view_logentry` (superusers included), otherwise only their own; in both cases
restricted to content types they can view.

**Q7 — Inlines. RESOLVED (before phase 9): `fk_autocomplete` extended to inlines (`inline_fk_autocomplete`); `select_related` for inlines not needed (inline forms render widgets, not related objects).** Large FK `<select>`s also appear in inlines (e.g. OrderLine → Product),
but inlines are not in `admin.site._registry`. *Proposal:* apply `fk_autocomplete`
(and `select_related` for tabular inlines) to inline classes through the parent admin's
`get_inline_instances` mixin, same "never override" rule. This slightly widens F5 —
your call.

**Q8 — `smart_list_display` is not specified.** It appears in the tree but not in the
feature table. *Proposal:* only when `list_display` is the default `("__str__",)`:
show `__str__` + date field + up to 3 of (first choices field, first boolean, first FK).

**Q9 — Which models appear on the dashboard by default? RESOLVED (phase 6):** implemented as proposed, except the ordering by estimated size, dropped so that the index page renders without any query and in a stable order (see `docs/configuration.md`, Dashboard). Admins with `kora_enabled = False` are excluded too. "4 KPI cards" but a project may
have 40 models. *Proposal:* models with `kora_dashboard = True` first; otherwise
automatic selection among visible models that have a date field, project apps before
`django.contrib.*`, ordered by estimated size, max 4 KPIs; main curve = first KPI model;
donuts/top-N from the first two models that have choices/boolean/FK fields.
`kora_dashboard = False` excludes a model.

**Q10 — Git remote / CI.** The folder was not a Git repo (I ran `git init`). Phase 1's
exit criterion needs GitHub Actions: is there a GitHub repository to push to, and do you
want me to push at the end of each phase or only commit locally?

**Q11 — Documentation language.** The brief is in French but the package targets an
international audience. *Proposal:* code, docs, ADRs and README in English; French
provided as a UI translation (F9). Phase-end summaries to you in French.

**Q12 — Global search on admins without `search_fields`. RESOLVED (phase 7): implemented as proposed.** `get_search_results` returns the
whole queryset when `search_fields` is empty. *Proposal:* such models appear in the
palette for navigation only, not in object search (FK search, ADR 0006, is the only
place where Kora searches introspected fields).
