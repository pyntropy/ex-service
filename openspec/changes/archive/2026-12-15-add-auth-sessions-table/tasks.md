# Tasks

## 1. Миграция

- [x] 1.1 Создать `src/alembic/versions/0003_auth_sessions.py`: enum `auth_session_status` (`active`, `expired`, `revoked`), таблица `auth_sessions` (id UUID v7 PK, created_at/updated_at/ended_at TIMESTAMPTZ, user_id UUID FK → users.id NOT NULL, keycloak_sid UUID UNIQUE NOT NULL, device_info jsonb NOT NULL, status auth_session_status NOT NULL DEFAULT 'active', last_activity_at/expires_at TIMESTAMPTZ NOT NULL). **Порядок колонок:** id → даты (created_at, updated_at, ended_at) → данные (user_id, keycloak_sid, device_info) → статус → таймстемпы активности (last_activity_at, expires_at). Индексы: `(user_id, status)`, `(status, expires_at)`, UNIQUE `keycloak_sid`. Проверка: `alembic upgrade head` проходит.

## 2. Модель

- [x] 2.1 Расширить `src/app/modules/identity/models.py`: модель `AuthSession` (SQLAlchemy 2.0, async, mapped_column, enum для status, FK на User). Проверка: `uv run python -c "from app.modules.identity.models import AuthSession"` работает.

## 3. Репозиторий

- [x] 3.1 Расширить `src/app/modules/identity/repository.py`: класс `AuthSessionRepository` с методами `create()`, `get_by_id()`, `get_by_keycloak_sid()`, `get_active_by_user_id()`, `update_last_activity()`, `close_session()`. Все запросы через UoW. Проверка: unit-тесты с FakeUoW проходят.

## 4. Тесты

- [x] 4.1 Unit-тесты: создание сессии, уникальность keycloak_sid, поиск по keycloak_sid, обновление last_activity, закрытие сессии. Проверка: `uv run pytest tests/unit/` проходит.

## 5. Проверка

- [x] 5.1 Прогнать: `uv run pytest`, `ruff check app tests`, `pyright`. Проверка: все проверки проходят.