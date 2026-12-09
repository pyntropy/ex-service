---
last_mapped_commit: 75f72ea0b6bee39c32b04a7d9290fdd005083204
last_mapped_at: 2026-12-09
---
# Testing Patterns

**Analysis Date:** 2026-12-09

> Код пока greenfield: есть один дымовой тест `src/tests/test_health.py`.
> Структура и правила — по `AGENTS.md` §13 и `instructions/coding-conventions.md`
> (зафиксированы целевые паттерны, применяй их к новому коду).

## Test Framework

**Runner:**
- pytest 9.2.0 (в `src/pyproject.toml`: `pytest>=8.3`, группа `dev`)
- Config: `src/pyproject.toml` → `[tool.pytest.ini_options]`, `testpaths = ["tests"]`
- Все команды — из каталога `src/` (корень uv-проекта).

**Assertion Library:**
- Встроенные `assert` pytest (отдельной библиотеки нет).

**Run Commands:**
```bash
cd src
uv run pytest                 # все тесты
uv run pytest tests/test_health.py   # один файл
uv run pytest -q              # тихий режим
```
Coverage-инструмент (pytest-cov) пока не подключён — см. раздел Coverage.

## Test File Organization

**Location:**
- Отдельный каталог `src/tests/` (не co-located). Целевая структура
  (`instructions/project-structure.md`):
```
src/tests/
├── unit/            # UseCase + FakeUoW + FakePublicApi (без БД, без HTTP)
├── integration/     # API через httpx + тестовая БД
└── test_architecture.py   # import-linter как тест (когда появится .importlinter)
```
- Сейчас все тесты лежат плоско: `src/tests/test_health.py`.
  Новый код раскладывай по `unit/` и `integration/`.

**Naming:**
- Файлы: `test_<scope>.py` (`test_health.py`); Use Case — `test_<verb>_<noun>.py`.
- Функции: `test_<что_проверяет>()` → `test_health_returns_ok()`.

**Structure:**
- Docstring модуля на русском (одно предложение) и docstring у каждого теста —
  что проверяет. Пример — `src/tests/test_health.py`.

## Test Structure

**Suite Organization (реальный паттерн из `src/tests/test_health.py`):**
```python
"""Дымовой тест эндпоинта живости /api/v1/health."""

from app.main import app
from fastapi.testclient import TestClient


def test_health_returns_ok() -> None:
    """GET /api/v1/health отвечает 200 и status=ok без БД."""
    client = TestClient(app)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
```

**Patterns:**
- Setup: создание `TestClient(app)` прямо в тесте (fixture пока не используются).
- Teardown: не требуется — `TestClient` закрывается сам; БД в дымовом тесте нет.
- Assertions: `response.status_code`, сравнение `response.json()` целиком.
- Типизация: аннотация возврата `-> None` обязательна (правило type hints).

## Mocking

**Framework:** пока не используется (только дымовой тест без моков).

**Паттерны по регламенту (`AGENTS.md` §13):**
- `tests/unit/` — Use Case тестируется с `FakeUoW` и `FakePublicApi`:
  no БД, no HTTP. Fakes — обычные классы с теми же методами, что и реальные
  порты/UoW; пиши их рядом с тестами или в `tests/unit/fakes.py`.
- Для портов (S3/MinIO, Kafka, КриптоПро, АБС) существуют mock-адаптеры
  (`infrastructure/.../mock_adapter.py` по `instructions/project-structure.md`) —
  выбирай mock-адаптер через env в `core/config.py`, а не `if` в бизнес-коде.
- Use Case получает зависимости через конструктор — подставляй fake в конструкторе.

**What to Mock:**
- UoW (`uow.commit/rollback`), порты внешних систем, `PublicApiProtocol` чужих
  модулей (через `module_registry`).

**What NOT to Mock:**
- Use Case под тестом; доменные модели/DTO; в `tests/integration/` — реальную
  тестовую БД (но не боевую: unit-тест, ходящий в реальную БД, запрещён).

## Fixtures and Factories

**Test Data:**
- Пока нет фикстур/фабрик — тесты конструируют данные inline.
- Целевое место: `src/tests/unit/fakes.py` (FakeUoW, FakePublicApi) и
  фабрики доменных объектов в `tests/` рядом с тестируемым модулем.

**Location:**
- `src/tests/` (общее), без conftest.py пока.

## Coverage

**Requirements:** None enforced (нет pytest-cov, нет CI).

**View Coverage:**
```bash
# не настроено; при необходимости:
cd src && uv run pytest --cov=app   # потребует добавить pytest-cov в dev-группу
```
Регламент `AGENTS.md` §13: каждый Use Case обязан иметь unit-тест на успех
и на каждый `Err`-сценарий — это де-факто требование к покрытию бизнес-логики.

## Test Types

**Unit Tests:**
- `tests/unit/` — UseCase + FakeUoW + FakePublicApi, без БД и без HTTP.
- Один файл Use Case → тест на успех + тест на каждый `Err`-сценарий.

**Integration Tests:**
- `tests/integration/` — API через httpx + тестовая БД (Postgres/SQLite;
  код переносим между SQLite и Postgres — generic-типы SQLAlchemy).
- Репозитории тестируются здесь же (на тестовой БД).

**Architecture Tests:**
- `tests/test_architecture.py` — запускает `lint-imports` (import-linter)
  как обычный тест; CI падает при нарушении границ. Файл и `.importlinter`
  появятся при первом новом модуле (см. `CONCERNS.md`).

**E2E Tests:**
- Not used. Дымовой `test_health.py` — фактически integration- smoke
  (TestClient + приложение).

## Common Patterns

**Async Testing:**
- Сейчас нет async-тестов (`test_health.py` — sync `TestClient`).
- Целевой паттерн (по `AGENTS.md` §13 и async-стек `AsyncSession`):
  async Use Case тестируется через `pytest.mark.asyncio` / `anyio`
  (добавь `pytest-asyncio` в dev-группу при первом async-тесте);
  HTTP-интеграции — `httpx.AsyncClient` с `ASGITransport(app)`.

**Error Testing:**
- Ожидаемые доменные ошибки — это `Err`, а не `raise`: проверяй
  `result.is_err()` / тип `DomainError`, а не `pytest.raises`.
- `raise` (непредвиденные ошибки) проверяй только на интеграции через
  глобальный exception handler → 500 в формате RFC 7807.

---

*Testing analysis: 2026-12-09*
