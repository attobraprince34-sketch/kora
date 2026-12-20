# ADR 0018: Releases through PyPI trusted publishing

* Status: accepted (2026-12-20)
* Date: 2026-12-20

## Context

Kora 0.2.0 is the first release on PyPI. Publishing from a laptop with an API token
means a long-lived secret on a machine or in the repository settings, and a manual
step that can skip the checks. A version published on PyPI can never be replaced.

## Decision

* **A tag publishes.** Pushing `vX.Y.Z` runs `.github/workflows/publish.yml`; the
  workflow refuses a tag that differs from `kora.__version__`.
* **Trusted publishing.** PyPI and TestPyPI accept uploads from this workflow and
  environment only (OpenID Connect, `id-token: write`); no password or token exists.
* **TestPyPI first.** The same files go to TestPyPI, are installed from there and
  imported; only then are they published to PyPI. Django is installed from PyPI so
  that TestPyPI can never provide a dependency.
* **The files are built once** (`nox -s build`, which runs `twine check --strict`
  and checks the wheel's contents) and the same artefacts go to both indexes.

## Consequences

* The maintainer declares the publisher once on each index (see
  [Development](../development.md#releasing)).
* A failed TestPyPI check stops the release before PyPI. A broken PyPI release is
  fixed with a new version, never by replacing files.
