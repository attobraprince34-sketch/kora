# ADR 0007 — Supported Django / Python versions

* Status: **pending maintainer decision** (see plan, Q2)
* Date: 2026-12-17

## Context

The brief asks for Django 4.2 → 6.1 and Python 3.10 → 3.14. As of 2026-12-17:

| Django | Python supported upstream | Upstream status |
|---|---|---|
| 4.2 LTS | 3.8 – 3.12 | end of life (April 2026) |
| 5.0 | 3.10 – 3.12 | end of life (April 2025) |
| 5.1 | 3.10 – 3.13 | end of life (December 2025) |
| 5.2 LTS | 3.10 – 3.14 | supported until April 2028 |
| 6.0 | 3.12 – 3.14 | supported until April 2027 |
| 6.1 | 3.12 – 3.14 | current release |

Python 3.10 reached end of life in October 2026.

## Proposed decision

* Officially supported and tested in CI: **Django 4.2, 5.2, 6.0, 6.1** (4.2 kept
  because it is still widely deployed), on the Python versions each one supports.
* 5.0 and 5.1: tested in CI on one Python version as *best effort* (cheap, since
  their admin is close to 5.2), not advertised in classifiers.
* All version branches live in `kora/compat.py`; `mypy --strict` runs against the
  latest supported Django (stubs track the latest version).

## Consequences

* Smaller matrix (≈ 14 jobs instead of ≈ 20), focus on versions users can still get
  security fixes for.
