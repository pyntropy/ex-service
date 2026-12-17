# Proposal

## Why

Событие `UserRegisteredEvent` пишется в таблицу `outbox` в транзакции с `users`/`auth_sessions` (complete_registration, шаг 8), но **публикатор не реализован**: строки с `published_at=NULL` копятся в БД вечно (known limitation №7 в `docs/API/registration/profile.md`). Спека (draft.md §4.4) требует: фоновый outbox-воркер забирает unpublish-нутые события, публикует их в event bus, заполняет `published_at`; при падении — повтор (at-least-once). В `docker-compose.yml` уже есть Valkey (брокер), но celery-воркера нет.

## What Changes

- Зависимость: `celery` + `celery[redis]` в `src/pyproject.toml`
- `src/app/infrastructure/tasks/outbox_worker.py` — Celery-приложение + периодическая задача `publish_outbox_events` (beat): выборка unpublish-нутых строк (LIMIT batch), публикация в EventBus, `UPDATE outbox SET published_at=NOW()` (атомарно на строку: publish → mark; падение между ними → повтор, at-least-once)
- Реестр событий: `event_type` (строка в outbox) → dataclass из `shared/events.py` (`UserRegisteredEvent`); неизвестный `event_type` → `published_at` помечается, лог warning (не залипать)
- `src/app/modules/registration/repository.py`: методы `fetch_unpublished(limit)` и `mark_published(ids)` (только запросы, без бизнес-логики)
- main.py: EventBus — синглтон-экземпляр на app.state (для подписчиков в будущем)
- `.env.example`: `CELERY_BROKER_URL` (дефолт — `valkey_url`)
- Тесты: unit (fetch_unpublished/mark_published, выборка+публикация+пометка, неизвестный event_type → пометка, падение публикации → без пометки), integration (полный цикл: insert → воркер → published_at != NULL)

## Capabilities

### New Capabilities

- `outbox-worker`: фоновая публикация доменных событий из `outbox` в event bus (transactional outbox, at-least-once)

### Modified Capabilities

(нет — поведение request-path не меняется)

## Impact

- **Код:** `src/app/infrastructure/tasks/outbox_worker.py` (новый), `src/app/modules/registration/repository.py`, `src/app/main.py`, `src/pyproject.toml`, `src/uv.lock`, `src/.env.example`
- **Инфраструктура:** celery-воркер как процесс (`uv run celery -A app.infrastructure.tasks.outbox_worker worker --beat`) — запуск описан в README задачи; docker-compose — вне scope (prod-деплой — отдельный change)
- **Тесты:** `tests/unit/infrastructure/test_outbox_worker.py` (новый), `tests/unit/modules/registration/test_repository.py` (fetch/mark), `tests/integration/test_outbox_worker.py` (новый)
- **Спеки:** `docs/API/registration/profile.md` (пункт 7 «Расхождения» закрыт, шаг 10 — техническая деталь воркера), `openspec/specs/outbox-worker/spec.md` (новая capability)
- **Out-of-scope:** подписчики audit (audit_logs — отдельный change), docker-compose сервис воркера (prod-деплой), Kafka