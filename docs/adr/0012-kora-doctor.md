# ADR 0012 — Kora Doctor: an audit of the admins with fixes to copy

* Status: accepted (2026-12-20)
* Date: 2026-12-20

## Context

Kora fixes some performance problems by itself: estimated counts, joined
relations, autocomplete widgets. Others need a change in the project:
* an index on a filtered column;
* a trigram index for substring searches;
* a relation read by a custom column;
* a `__str__` that queries.

Developers rarely know which of their admins have these problems until a table
grows.

## Decision

* **A `kora.doctor` package (layer 3)** runs a fixed list of rules on each
  registered `ModelAdmin`. A rule returns findings: a stable code (`KD101`…), a
  severity, a translated title and detail, and the code that fixes it.
* **Static rules** read the admin's options and the models' `Meta`. They check
  indexes (fields, `Meta.indexes`, unique constraints, `unique_together`,
  `index_together` through `compat`), search fields and relation filters. Table
  sizes come from Kora's estimates (`approximate_count`), so the severity follows
  the real size of the table.
* **Row checks** measure N+1 columns and querying `__str__`, which only show at
  run time. They build the real change list, render 5 rows and record queries
  with `connection.execute_wrapper`. Everything runs in a transaction that is
  always rolled back. The tables read are mapped back to relation paths to
  suggest `list_select_related` or `prefetch_related`.
* **Two entry points.**
  * `manage.py kora_doctor`, with text or JSON output and `--fail-on` for CI.
    It uses `--user` or the first active superuser to build change lists.
  * A page at `/admin/kora/doctor/`, behind `admin_view`, for superusers only.
    It describes every model of the site, beyond any single permission. It
    takes no parameters, and `KORA["doctor"] = False` disables it.
* **Never breaks.** A rule or a probe that fails is logged on the `kora` logger
  and skipped; the rest of the report is produced.
* **Score.** Each admin starts at 100 and loses 20 points per critical finding,
  8 per warning and 2 per info. The project's score is the mean.

## Consequences

* The audit reads only: it never writes migrations or code. The suggested
  snippets are meant to be reviewed.
* The row checks run the project's own code (columns, `__str__`) on 5 rows.
  The rollback makes side effects harmless, but slow columns make the page
  slow. The page is meant for occasional use, and the command can skip the row
  checks with `--no-probe`.
* New rules can be added to `STATIC_RULES` or `PROBED_RULES`. Codes are part of
  the public contract (CI pipelines may grep for them): they are never reused.
