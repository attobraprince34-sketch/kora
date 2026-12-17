# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Project foundation: `src/` layout, hatchling build, `KoraConfig`, typed
  `KoraSettings` built from the optional `KORA` setting, Django system checks
  (`INSTALLED_APPS` order, unknown or invalid settings), `kora.compat`.
- Test project (`tests/testapp`), nox matrix, GitHub Actions CI, pre-commit.
- Query-free model introspection (`kora.introspection`): reference date field,
  choices, booleans, numerics, foreign keys and searchable fields, with the
  `kora_date_field` override and the `kora.E002` system check.
