"""Fixtures spécifiques aux tests d'intégration (DuckDB + FastAPI réels)."""

from __future__ import annotations

import pytest

# Marker auto-appliqué : tous les tests sous tests/integration/ portent
# implicitement le marker `integration`. Permet de les sélectionner via
# `pytest -m integration` ou de les exclure via `-m "not integration"`.


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        if "tests/integration" in str(item.fspath).replace("\\", "/"):
            item.add_marker(pytest.mark.integration)
