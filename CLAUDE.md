# CLAUDE.md — Kora (django-kora)

> **Kora est un projet indépendant.** Le fichier `../CLAUDE.md` (Bureau) concerne le projet
> « Tontine REMUCI » et **ne s'applique pas ici** : ignorer ses règles (DRF, PostgreSQL seul,
> `uv`, `src/modules/`, `make check`, docs en français, etc.).

## Référence

- Cahier des charges : brief V1 fourni par le mainteneur (phases 0 à 9).
- Architecture : `docs/architecture.md` ; décisions : `docs/adr/` ; plan et questions ouvertes : `docs/plan.md`.

## Règles essentielles

- Paquet `django-kora`, module `kora`, layout `src/`, build hatchling. Zéro dépendance Python à l'exécution hors Django.
- Zéro config : `"kora"` avant `django.contrib.admin` suffit. Pas de modification de `urls.py`, pas d'héritage imposé.
- Augmentation par sous-classe dynamique (ADR 0001) ; jamais de monkey-patching de modules Django ; ne jamais écraser une personnalisation existante.
- Rien ne casse : en cas d'erreur Kora, l'admin d'origine fonctionne ; journaliser via `logging.getLogger("kora")`.
- Différences de versions Django uniquement dans `kora/compat.py`.
- Sécurité : `admin_site.admin_view` + permissions par modèle sur chaque endpoint, aucune interpolation SQL, pas de `mark_safe` sur des données, aucun script/style inline (CSP stricte).
- Front : JS vanilla + Tailwind v4 + esbuild (pas de bibliothèque de graphiques), < 200 Ko par page, pas de CDN.
- Qualité : `ruff`, `mypy --strict`, `pytest` (couverture ≥ 90 %), aucun test désactivé pour faire passer la CI.
- Commits conventionnels, une phase = un ou plusieurs commits ; ne pas passer à la phase suivante avec un test rouge ni sans validation du mainteneur.
