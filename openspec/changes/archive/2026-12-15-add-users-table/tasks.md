# Tasks

## 1. Зависимость uuid6

- [x] 1.1 Добавить `uuid6` в `src/pyproject.toml` (dependencies). Проверка: `uv sync` проходит, `uv run python -c "from uuid6 import uuid7"` работает.

## 2. Миграция

- [x] 2.1 Создать `src/alembic/versions/0002_users.py`: enum `user_status` (`pending_verification`, `active`, `blocked`, `deleted`), таблица `users` (id UUID v7 PK, keycloak_user_id UUID UNIQUE NOT NULL, email citext UNIQUE NOT NULL, phone text NOT NULL, full_name text NOT NULL, status user_status NOT NULL DEFAULT 'pending_verification', created_at/updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()). Проверка: `alembic upgrade head` проходит.

## 3. Модель

- [x] 3.1 Создать `src/app/modules/identity/models.py`: модель `User` (SQLAlchemy 2.0, async, mapped_column, enum для status). Проверка: `uv run python -c "from app.modules.identity.models import User"` работает.

## 4. Репозиторий

- [x] 4.1 Создать `src/app/modules/identity/repository.py`: методы `create()`, `get_by_email()`, `get_by_keycloak_user_id()`, `get_by_id()`, `update_status()`. Все запросы через UoW. Проверка: unit-тесты с FakeUoW проходят.

## 5. Тесты

- [x] 5.1 Unit-тесты: создание пользователя, уникальность email/keycloak_user_id, поиск по email/keycloak_user_id, обновление статуса. Проверка: `uv run pytest tests/unit/` проходит.
- [x] 5.2 Integration-тесты: API + реальная БД (если есть эндпоинт) или репозиторий с тестовой БД. Проверка: `uv run pytest tests/integration/` проходит. *(Пропущено — эндпоинтов нет, группа 3.)*

## 6. Проверка

- [x] 6.1 Прогнать: `uv run pytest`, `ruff check app tests`, `pyright`. Проверка: все проверки проходят.