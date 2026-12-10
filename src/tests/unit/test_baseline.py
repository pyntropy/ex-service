"""Unit-тесты baseline-миграции ex-service (без БД, архитектура §13).

Модуль миграции загружается по пути src/alembic/versions/0001_baseline.py
через importlib — без alembic-контекста и подключения к БД.
"""

import importlib.util
from pathlib import Path

# src/ — корень Python-проекта (parents[2] от tests/unit/test_baseline.py).
_BASELINE_PATH = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "0001_baseline.py"


def _load_baseline_module():
    """Загружает модуль baseline-миграции по файлу.

    Возвращает:
        ModuleType: импортированный модуль 0001_baseline.
    """
    spec = importlib.util.spec_from_file_location("baseline_0001", _BASELINE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_baseline_file_name() -> None:
    """Имя файла строго 0001_baseline.py (D-11)."""
    assert _BASELINE_PATH.name == "0001_baseline.py"
    assert _BASELINE_PATH.exists()


def test_baseline_revision_identifiers() -> None:
    """revision == '0001', down_revision is None (первая ревизия)."""
    module = _load_baseline_module()
    assert module.revision == "0001"
    assert module.down_revision is None


def test_baseline_upgrade_noop() -> None:
    """upgrade() — no-op без аргументов, не бросает."""
    module = _load_baseline_module()
    assert module.upgrade() is None


def test_baseline_downgrade_noop() -> None:
    """downgrade() — no-op без аргументов, не бросает."""
    module = _load_baseline_module()
    assert module.downgrade() is None
