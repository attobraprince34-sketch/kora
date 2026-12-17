# ADR 0001 — Augmentation by dynamic subclass

* Status: accepted (2026-12-17)
* Date: 2026-12-17

## Context

Kora must improve every `ModelAdmin` registered on `admin.site` (including
`django.contrib.auth` and third-party packages) without the developer changing
code. Alternatives:

1. Require inheritance from a Kora base class (Unfold's approach): breaks zero config
   and forces re-registering third-party admins.
2. Monkey-patch `django.contrib.admin.options.ModelAdmin`: global, affects every
   admin site, hard to reason about, forbidden by the project rules.
3. Mutate attributes on each registered *instance*: silently overrides customisations,
   hard to undo, invisible in tracebacks.
4. For each registered admin, build a subclass `Kora<AdminName>(*mixins, AdminCls)`
   and replace the instance in the site registry.

## Decision

Option 4. For each `(model, admin)` in the registry, the `AugmentationEngine`
builds `type(f"Kora{AdminCls.__name__}", (*feature_mixins, AdminCls), attrs)`,
instantiates it with `(model, site)` and stores it in place of the original.

* A feature contributes a mixin and/or class attributes **only** if the targeted
  name is not customised (`is_customised(cls, name)`: present in the `__dict__` of a
  class in the MRO before Django's `BaseModelAdmin`/`ModelAdmin`).
* Mixins call `super()`, so behaviour composes with the original class.
* Each model and each feature is isolated in `try/except`; on failure the original
  admin (or the subclass without that feature) is kept and the error is logged.
* Registry access (`site._registry`, a private API) goes through
  `compat.get_registry()` / `compat.replace_registered_admin()`.
* The subclass keeps the original `__module__` and is named `Kora<AdminName>`, so
  tracebacks show both Kora's involvement and the original class; the original
  class is exposed as `Sub.kora_original_class`, the applied feature keys as
  `Sub.kora_features`.
* Safety net: the candidate subclass is run through Django's admin system checks;
  if it introduces a serious check message the original admin did not have, the
  augmentation is dropped for that model (status `reverted`, logged).

## Consequences

* + Zero config, no global side effects, works with third-party admins.
* + Reversible: `kora_enabled = False` or removing `"kora"` restores stock behaviour.
* − `isinstance(site._registry[M], OriginalAdmin)` stays true, but
  `type(...) is OriginalAdmin` does not. Code relying on exact type identity
  (rare) could notice. Documented.
* − Admins registered **after** augmentation (e.g. registered lazily at request
  time) are not augmented; logged at DEBUG. See ADR 0002.
* − Django's admin system checks run against the subclass; features must never
  produce a configuration that fails `admin.E*` checks (hence `fk_autocomplete`
  does not write `autocomplete_fields`, see ADR 0006).
