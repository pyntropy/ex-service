# Tasks

## 1. Миграция

- [x] 1.1 Создать `src/alembic/versions/0004_security_events.py`: enum `security_event_type` (`ip_blocked`, `account_locked`, `account_unlocked`, `ip_unblocked`, `risk_alert`), enum `subject_type` (`ip`, `account`, `user`), таблица `security_events` (id UUID v7 PK, created_at TIMESTAMPTZ NOT NULL, event_type security_event_type NOT NULL, subject_type subject_type NOT NULL, subject_hash bytea NOT NULL, ip_address inet NOT NULL, details jsonb NOT NULL). **Порядок колонок:** id → даты (created_at) → данные (event_type, subject_type, subject_hash, ip_address, details). Индексы: `(event_type, created_at)`, `(subject_hash)`, `(ip_address)`. Проверка: `alembic upgrade head` проходит.

## 2. Модель

- [x] 2.1 Создать `src/app/modules/audit/__init__.py` и `src/app/modules/audit/models.py`: модель `SecurityEvent` (SQLAlchemy 2.0, async, mapped_column, enum для event_type/subject_type). Проверка: `uv run python -c "from app.modules.audit.models import SecurityEvent"` работает.

## 3. Репозиторий

- [x] 3.1 Создать `src/app/modules/audit/repository.py`: класс `SecurityEventRepository` с методом `create()` (только INSERT, append-only). Проверка: unit-тесты с FakeUoW проходят.

## 4. Тесты

- [x] 4.1 Unit-тесты: создание вердикта, проверка что нет методов update/delete. Проверка: `uv run pytest tests/unit/` проходит.

## 5. Проверка

- [x] 5.1 Прогнать: `uv run pytest`, `ruff check app tests`, `pyright`. Проверка: все проверки проходят.