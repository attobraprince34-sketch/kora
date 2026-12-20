# Benchmarks

The demo project, measured with the stock Django admin and with Kora, on the same
PostgreSQL database. The script is in the repository,
[`example_project/benchmark.py`](https://github.com/attobraprince34-sketch/kora/blob/main/example_project/benchmark.py):
run it to get the numbers for your own machine.

## Results

Measured with PostgreSQL 16.16, Python 3.13.12, Django 6.1.4, on a Windows 10 laptop
(Intel Core i5-7300U, 8 GB of memory, PostgreSQL in Docker). Data: 100,000 orders, 20,000 customers, 2,000 products.
Median of 20 requests after two warm-up requests, logged in as a superuser.

| Page | Queries (Django → Kora) | Server time (Django → Kora) | HTML (Django → Kora) |
|---|---|---|---|
| Home page | 3 → 2 | 11 ms → 14 ms | 8.7 KB → 26 KB |
| Orders, unfiltered | 5 → 4 | 56 ms → 77 ms | 40 KB → 65 KB |
| Orders, filtered | 5 → 4 | 77 ms → 108 ms | 44 KB → 69 KB |
| Order, add form | 5 → 5 | 1,944 ms → 34 ms | 1,026 KB → 27 KB |
| Order, change form | 8 → 7 | 2,239 ms → 48 ms | 1,126 KB → 31 KB |
| Customers, unfiltered | 6 → 6 | 64 ms → 90 ms | 41 KB → 65 KB |

Kora's home page then loads its 12 dashboard widgets, each from its own URL:

| Dashboard widgets, all together | Queries | Server time | JSON |
|---|---|---|---|
| Empty cache | 47 | 331 ms | 6.9 KB |
| Cached | 25 | 60 ms | 6.9 KB |

## What the numbers say

* **Forms are where Django hurts most.** An order points to one of 20,000
  customers, and each order line to one of 2,000 products: the stock admin writes
  every one of them into a `<select>`, for about 1 MB of HTML and two seconds of
  server time per form. Kora turns those fields into autocompletes
  ([Performance](performance.md#3-giant-select-for-foreign-keys)): 30 KB and about
  40 ms, **50 times faster**.
* **Lists run the same queries or fewer.** On the 100,000 orders, Kora replaces
  the second `COUNT(*)` with the planner's estimate. PostgreSQL counts 100,000 rows
  in a few milliseconds, so the gain is small here; it grows with the table, as a
  `COUNT(*)` reads every row.
* **Kora's pages are heavier to render.** The sidebar with its icons, the command
  palette's list of pages and the user menu add about 25 KB of HTML and 15 to
  30 ms per list on this machine. Kora's own Python code takes about 6 ms of it;
  the rest is template rendering.
* **The home page renders without reading any model.** The dashboard widgets load
  afterwards, in parallel in the browser, and are cached for
  `KORA["dashboard_cache_ttl"]` seconds (300 by default). With a warm cache, each
  widget costs the two queries of any admin request (session and user).

## Static files

Downloaded once, then cached by the browser. Kora serves its own files and no
CDN; Django's admin CSS and JavaScript are loaded as usual.

| File | Size | Gzipped |
|---|---|---|
| `kora.css` | 78 KB | 13 KB |
| `kora.js` | 22 KB | 6.6 KB |
| `kora-theme.js` | 1.1 KB | 0.6 KB |
| `kora-dashboard.js` (home page only) | 12 KB | 4.6 KB |
| `icons.svg` | 15 KB | 4.1 KB |
| Outfit font (`woff2`, already compressed) | 32 KB | 32 KB |
| **Total** | **160 KB** | **61 KB** |

Every page stays under the project's budget of 200 KB of Kora files.

## Run it yourself

From the repository root, with Docker:

```console
$ docker compose up -d postgres
$ cd example_project
$ pip install "psycopg[binary]"
$ export DEMO_DB=postgres
$ python manage.py migrate
$ python manage.py seed_demo --reset
$ python manage.py createsuperuser
$ python benchmark.py --runs 20
```

The script measures each mode in its own process, with a persistent database
connection and `DEBUG = False`, through Django's test client: server time only,
no browser and no network. It runs `ANALYZE` first, as autovacuum would.
