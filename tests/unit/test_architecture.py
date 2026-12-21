"""Enforces the one-way layering described in docs/architecture.md."""

import ast
from pathlib import Path

import pytest

import kora

PACKAGE_DIR = Path(kora.__file__).parent

# A module may import Kora modules of a strictly lower level, or modules of its own
# top-level package. Every top-level module must be listed here.
LAYERS: dict[str, int] = {
    "colors": 0,
    "compat": 0,
    "conf": 0,
    "xlsx": 0,
    "design": 1,
    "icons": 1,
    "images": 1,
    "introspection": 1,
    "db": 1,
    "filters": 2,
    "paginator": 2,
    "permissions": 2,
    "augment": 3,
    "dashboard": 3,
    "doctor": 3,
    "objects": 3,
    "search": 3,
    "checks": 4,
    "views": 4,
    "ui": 4,
    "urls": 5,
    "management": 5,
    "templatetags": 5,
    "bootstrap": 6,
    "apps": 7,
}


def _top_level(path: Path) -> str:
    relative = path.relative_to(PACKAGE_DIR).with_suffix("")
    return relative.parts[0]


def _kora_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    targets: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module] + [f"{node.module}.{alias.name}" for alias in node.names]
        else:
            continue
        for name in names:
            parts = name.split(".")
            # Skip non-Kora imports and package attributes such as kora.__version__.
            if parts[0] == "kora" and len(parts) > 1 and not parts[1].startswith("_"):
                targets.add(parts[1])
    return targets


SOURCES = sorted(
    p for p in PACKAGE_DIR.rglob("*.py") if p.name != "__init__.py" or p.parent != PACKAGE_DIR
)


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: str(p.relative_to(PACKAGE_DIR)))
def test_module_respects_layers(path: Path) -> None:
    own = _top_level(path)
    assert own in LAYERS, f"{own!r} must be given a layer in LAYERS"
    for target in _kora_imports(path) - {own}:
        assert target in LAYERS, f"{path.name} imports unknown Kora module {target!r}"
        assert LAYERS[target] < LAYERS[own], f"{own} (layer {LAYERS[own]}) imports {target}"
