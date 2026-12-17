# ADR 0003 — Estimated row counts

* Status: accepted (2026-12-17)
* Date: 2026-12-17

## Context

The change list runs `SELECT COUNT(*)` for pagination and a second one for
"N results (M total)". On large PostgreSQL tables `COUNT(*)` is a full scan
(seconds on 10^7 rows). Catalog statistics give a cheap estimate.

## Decision

* `db.counting.CountStrategy` (Strategy pattern) chosen per `connection.vendor`
  of the database the queryset uses (`queryset.db`):
  * `postgresql`: `SELECT reltuples::bigint, relkind FROM pg_class WHERE oid = to_regclass(%s)`
    (table name quoted with `connection.ops.quote_name`, passed as a parameter);
  * `mysql` (includes MariaDB): `information_schema.TABLES.TABLE_ROWS` for
    `TABLE_SCHEMA = DATABASE()`;
  * anything else (SQLite, Oracle, third-party): no estimate.
* A strategy returns `None` when no reliable statistic exists (`reltuples < 0` i.e.
  never analysed on PG ≥ 14, not a plain table, e.g. partitioned parent or view,
  unknown table, any DB error). The catalog query runs in a savepoint so that an
  error never aborts the caller's PostgreSQL transaction.
* `EstimatedCountPaginator.count` uses the estimate **only if** the queryset has no
  `WHERE` clause (`not queryset.query.where`), no `DISTINCT`, no slicing, no
  `GROUP BY`/annotations that change cardinality, **and** the estimate is ≥
  `estimated_count_threshold` (default 100 000). Otherwise real `count()`.
* The paginator exposes `is_estimated`; templates render "≈ 1 234 567".
* Django runs a second, unfiltered `COUNT(*)` on every change list while
  `show_full_result_count` is true. When the developer did not set it, the
  `estimated_count` feature replaces it with a property that is false only when the
  table's estimate reaches the threshold (small tables keep "N results (M total)").

## Consequences

* + No full count on unfiltered large lists (proven by query-capture tests on PG).
* − Estimates can be off (MySQL InnoDB: ±40 %, and MySQL 8 caches
  `information_schema` statistics for 24 h by default). An over-estimate gives
  trailing empty pages (rendered empty, no error); an under-estimate makes the last
  real rows reachable only through filters or ordering. Acceptable for tables of
  100 000+ rows; documented in `docs/performance.md`.
* − Filtered lists still do a real count (correct numbers when the user filters).
