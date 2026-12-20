# Performance

Kora removes the three classic slowdowns of the Django admin on large tables.
The [benchmarks](benchmarks.md) measure them on the demo project.

## 1. `COUNT(*)` on change lists

Django counts the rows of every change list twice: once for pagination, once for
"N results (M total)". On PostgreSQL a `COUNT(*)` scans the whole table.

Kora's `estimated_count` feature (ADR 0003):

* uses the planner statistics (`pg_class.reltuples` on PostgreSQL,
  `information_schema.TABLES.TABLE_ROWS` on MySQL/MariaDB) when the list is **not
  filtered** and the estimate reaches `KORA["estimated_count_threshold"]`
  (default 100 000); the count is then shown as approximate;
* skips the second, unfiltered count on those large tables;
* counts exactly as soon as a filter or a search is applied.

SQLite and other backends have no cheap statistics: Django's behaviour is kept.

The estimate itself is cached for 60 seconds in Django's cache: a change list asks for
it up to three times, and statistics change slowly.

Keep statistics fresh: PostgreSQL's autovacuum does it; on MySQL 8, statistics in
`information_schema` are cached for `information_schema_stats_expiry` seconds
(24 h by default).

## 2. N+1 queries on foreign keys in `list_display`

The `select_related` feature joins exactly the relations displayed, including
nullable foreign keys and `customer__email`-style lookups (Django ≥ 5.1). Callables
in `list_display` cannot be analysed: use `list_select_related` for them.

## 3. Giant `<select>` for foreign keys

Above `KORA["fk_autocomplete_threshold"]` related rows (default 500), the
`fk_autocomplete` feature renders the field as an autocomplete (ADR 0006). For the
best results, give the related admin `search_fields`; otherwise Kora searches the
text fields it detects. Unregistered related models get a raw id input.

## 4. Dashboard aggregations

The index page renders without querying any model: each widget then loads its
data from its own endpoint, and the results are cached (`dashboard_cache_ttl`).
Each widget runs one or two `GROUP BY` queries filtered on the model's reference
date over at most 180 days. **Index the reference date** (`created_at`,
`kora_date_field`…) of large tables. KPI totals of large unfiltered tables use the
same estimates as change lists; sums (`kora_kpi_sum`) scan the table, cached.

Days are calendar days in the current time zone. On MySQL/MariaDB with
`USE_TZ = True`, load the time zone tables (`mysql_tzinfo_to_sql`), as Django
requires for any date lookup.

## Not covered in 0.1

* `list_filter` on a foreign key (`RelatedFieldListFilter`) still loads every related
  row. Prefer filters on fields with few values, or `autocomplete` filter packages.
* Inline forms keep Django's widgets.
