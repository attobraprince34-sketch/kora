# Kora Doctor

Kora Doctor audits every `ModelAdmin` of your project. It reports what will make
the admin slow or hard to use, and gives the change that fixes it, ready to
paste.

Run it from the command line:

```console
$ python manage.py kora_doctor
Kora Doctor  94/100 · Healthy

shop.Order  72/100 · Needs attention
  CRITICAL KD101 Filter on status has no index
    Order has about 100,000 rows and status has no index: the database reads
    the whole table for every page.
      # shop/models.py
      class Order(models.Model):
          ...

          class Meta:
              indexes = [models.Index(fields=["status"])]
```

Superusers can also open the report in the admin: **user menu → Kora Doctor**
(`/admin/kora/doctor/`). The page opens on four cards:

![Kora Doctor page](images/doctor.png)


* **To fix**: one tile per admin with findings, worst first, with its counts by
  severity and its score; a tile jumps to the admin's details. A dark banner
  says what to do first (critical problems, then warnings).
* **Health**: the overall score, its verdict and one dot per admin.
* **Scores by admin**: one column per admin (eight at most, worst first).
* **Findings by severity**: how many critical problems, warnings and notes.

The details follow, admin by admin. Each fix has a **Copy** button. The page
draws without JavaScript and without inline styles (bar lengths are CSS classes),
so it works under a strict Content Security Policy.

Kora Doctor only reads. It never changes your data, your models or your
migrations: you decide which fixes to apply.

## Checks

| Code | Problem | Severity | Fix suggested |
|---|---|---|---|
| `KD101` | A `list_filter` or `date_hierarchy` column has no index. | Info from 1,000 rows, Warning from 10,000, Critical from `estimated_count_threshold` (100,000) | `models.Index` in the model's `Meta` (the related model's, for `customer__city`) |
| `KD102` | The default ordering (`ModelAdmin.ordering`, else `Meta.ordering`) uses a column without an index. | Same as KD101 | `models.Index` |
| `KD201` | `search_fields` without a prefix (`^`, `=`, `@`) on a table of `estimated_count_threshold` rows or more: a `LIKE '%…%'` scan. | Warning | PostgreSQL: a trigram `GinIndex`; other databases: `^field` prefix searches |
| `KD301` | A `list_display` column runs at least one query per row (N+1). | Warning, Critical from 3 queries per row | `list_select_related` with the relations read, or `prefetch_related` for reverse and many-to-many relations |
| `KD302` | `__str__` runs a query. | Warning | `list_select_related` for the relations read |
| `KD401` | No `search_fields`: the model cannot be found from the search box nor the command palette. | Info, Warning from 1,000 rows | `search_fields` with the model's short text columns |
| `KD501` | A relation filter (`list_filter = ["customer"]`) lists every row of a related table of `fk_autocomplete_threshold` rows or more. | Warning, Critical from `estimated_count_threshold` | `admin.RelatedOnlyFieldListFilter` |

Boolean columns are not reported by KD101: with two values, an index rarely
helps. Filters given as a `SimpleListFilter` class, or with an explicit filter
class, are left alone.

## Score

Each admin starts at 100 and loses 20 points per critical finding, 8 per warning
and 2 per info (never below 0). The project's score is the mean of its admins'
scores: **Healthy** from 90, **Needs attention** from 70, **At risk** below.

## How the row checks work

KD301 and KD302 can only be seen at run time. Kora Doctor builds each change
list as the admin does, with Kora's joins, then renders every column of its
first 5 rows and counts the queries. This runs inside a transaction that is
always rolled back, so a column with side effects changes nothing.

The command needs a user for this: `--user`, or the first active superuser. With
no user, or with `--no-probe`, the row checks are skipped and the report says
so.

## Command options

| Option | Meaning |
|---|---|
| `app_label.Model …` | Only these admins (case-insensitive). |
| `--format json` | Machine-readable output. |
| `--fail-on critical\|warning\|info` | Exit with status 1 when a finding reaches that level (default `never`). Use it in continuous integration. |
| `--user USERNAME` | Build the change lists as this user. |
| `--no-probe` | Skip the row checks: no rows are read. |

For example, in CI:

```console
$ python manage.py kora_doctor --fail-on critical
```

## Settings

`KORA["doctor"] = False` hides the page and its menu link. The command always
works. See [Configuration](configuration.md).
