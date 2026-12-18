# ADR 0006 — Large foreign keys as autocomplete

* Status: accepted (2026-12-17)
* Date: 2026-12-17

## Context

A FK to a large table renders a `<select>` with every row. Django's
`autocomplete_fields` fixes this but requires `search_fields` on the related admin
(system check `admin.E040`), and the decision ("is the table large?") needs a
database query, which is forbidden at app-loading time.

## Decision

* The decision is **lazy and per request**: the `fk_autocomplete` mixin overrides
  `formfield_for_foreignkey` (only if not customised). For each FK not already in
  `autocomplete_fields`/`raw_id_fields`/`radio_fields`, it asks the count strategy
  (estimate, else real count) whether the related table exceeds
  `fk_autocomplete_threshold` (default 500). Result cached (Django cache, TTL 1 h).
* If large:
  * related model registered **with** `search_fields` → Django's own
    `AutocompleteSelect` widget (native endpoint, native behaviour);
  * registered **without** `search_fields` → a subclass of `AutocompleteSelect`
    whose URL points to Kora's `/admin/kora/fk-search/` endpoint; it returns the same
    JSON contract, searches the introspected `searchable_fields`, applies
    `limit_choices_to`, and performs the same permission checks as Django's
    `AutocompleteJsonView` (view permission on the related model, source field
    belongs to a registered admin the user can access);
  * related model not registered, or the user cannot view it → `ForeignKeyRawIdWidget`
    (an autocomplete would only return 403 to that user).
* Kora's endpoint requires add or change permission on the source model (through
  its admin, or its model permissions when the model is only edited as an inline), view
  permission on the related model, and `to_field_allowed`; it searches
  `get_queryset(request)` of the related admin (row-level rules apply), applies
  `limit_choices_to`, pages by slicing (no `COUNT`), and matches the primary key
  for numeric terms.
* `autocomplete_fields` is never written as a class attribute, so admin checks stay
  green.

## Consequences

* + No giant `<select>`; reuses Django's widget and assets (no new JS).
* − Kora's search endpoint must be kept in sync with Django's autocomplete JSON
  contract across versions (covered by integration tests on the matrix).
* Inlines (Q7, resolved): the `inline_fk_autocomplete` feature makes the parent
  admin's `get_inlines` return generated `Kora<Inline>` subclasses carrying the same
  mixin. Django still instantiates and permission-checks them (`max_num`, add/change
  rights). An inline with its own `formfield_for_foreignkey`, `kora_enabled = False`
  or a `kora_disabled_features` entry is kept as is, and so is a parent whose
  `get_inlines` is customised.
