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
  * `postgresql`: `SELECT reltuples::bigint FROM pg_class WHERE oid = %s::regclass`
    (table name quoted with `connection.ops.quote_name`, passed as a parameter);
  * `mysql` (includes MariaDB): `information_schema.TABLES.TABLE_ROWS` for
    `TABLE_SCHEMA = DATABASE()`;
  * anything else (SQLite, Oracle, third-party): no estimate.
* A strategy returns `None` when no reliable statistic exists (`reltuples < 0` i.e.
  never analysed on PG ≥ 14, `0` on a partitioned parent, missing row, any DB error).
* `EstimatedCountPaginator.count` uses the estimate **only if** the queryset has no
  `WHERE` clause (`not queryset.query.where`), no `DISTINCT`, no slicing, no
  `GROUP BY`/annotations that change cardinality, **and** the estimate is ≥
  `estimated_count_threshold` (default 100 000). Otherwise real `count()`.
* The paginator exposes `is_estimated`; templates render "≈ 1 234 567".
* `estimated_count` feature also sets `show_full_result_count = False` when the
  developer did not set it, removing the second count.

## Consequences

* + No full count on unfiltered large lists (proven by query-capture tests on PG).
* − Estimates can be off (MySQL InnoDB: ±40 %); page links near the end may 404 →
  the paginator clamps out-of-range pages to the last real page.
* − Filtered lists still do a real count (correct numbers when the user filters).
