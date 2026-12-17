# Design

## Context

`complete_registration.py` пишет `UserRegisteredEvent` в `outbox` (published_at=NULL) в той же транзакции, что users/auth_sessions. Публикатора нет — события копятся. Архитектура (draft.md §4.4): фоновый outbox-воркер (Celery) забирает unpublish-нутые строки и публикует в event bus; при падении — повтор (at-least-once). Valkey уже в compose (брокер); celery в зависимостях нет.

## Goals / Non-Goals

**Goals:**
- Периодический воркер: outbox → EventBus → published_at (at-least-once)
- Хелпер `app/core/hashing.py` — уже есть; здесь не нужен (payload уже без открытых ПДн)
- Тесты (unit + integration)
- Документация: профиль-спека, .env.example

**Non-Goals:**
- Подписчики audit (audit_logs) — отдельный change
- Docker-compose сервис воркера — prod-деплой, отдельный change
- Kafka-брокер — отдельный change
- Retry-политики с exponential backoff — на MVP фиксированный beat-интервал

## Decisions

### 1. Celery + Valkey (redis)

**Решение:** Celery с broker = Valkey (`valkey_url` из конфига, редис-совместимый URL `redis://:pass@host:port/0`). Перiodic task — beat-расписание `publish_outbox_events` каждые `OUTBOX_WORKER_INTERVAL` секунд (дефолт 5).

**Обоснование:** Valkey уже в compose и конфиге; Celery — стандарт для фоновых задач (stack.md: «Celery (брокер — Valkey/Redis)»).

### 2. Публикация → пометка, атомарно на строку

**Решение:** для каждой строки outbox: `publish(event)` → `mark_published([id])` (UPDATE published_at=NOW()). Если публикация упала — строка остаётся unpublish-нутой, следующий тик повторит (at-least-once). Дублиаты допустимы (подписчики должны быть идемпотентны — это зафиксировано в спеке).

**Обоснование:** simplest reliable; at-least-once — требование draft.md §4.4.

### 3. Реестр событий

**Решение:** `src/app/infrastructure/tasks/outbox_worker.py`: словарь `EVENT_REGISTRY: dict[str, type]` — `{"UserRegisteredEvent": UserRegisteredEvent}`. Payload из outbox (jsonb) → kwargs dataclass. Неизвестный `event_type` → лог warning + `mark_published` (чтобы не залипать в цикле).

**Обоснование:** outbox хранит event_type строкой; строгая привязка к `shared/events.py` через registry — минимальная прослойка.

### 4. Repository-методы (registration)

**Решение:** `fetch_unpublished(limit: int) -> Sequence[Outbox]` — `SELECT ... WHERE published_at IS NULL ORDER BY created_at LIMIT limit` (использует частичный индекс 0005). `mark_published(ids: Sequence[uuid.UUID]) -> int` — `UPDATE outbox SET published_at=NOW() WHERE id = ANY(...)`.

**Обоснование:** запросы — только в repository-слое (правило архитектуры); UoW не нужен (read + single UPDATE вне транзакции Use Case'а — воркер не часть request-path).

### 5. EventBus

**Решение:** `EventBus` из `core/event_bus.py` — один экземпляр на приложение, создаётся в main.py и сохраняется в `app.state.event_bus`. Воркер получает его через DI (конструктор задачи — Celery task function принимает зависимости при вызове; в тесте — fake).

**Обоснование:** единая шина; подписчики (audit) появятся позже и подписятся на ту же шину.

### 6. Тесты

**Решение:**
- unit: `fetch_unpublished` (только NULL, порядок, limit), `mark_published` (обновляет, считает); воркер: выборка+публикация+пометка; неизвестный event_type → пометка+warning; падение publish → без пометки
- integration: insert Outbox → вызов задачи → published_at != NULL; при未知 event_type — тоже помечается

**Обоснование:** покрывают новую логику; integration — реальный тестовый БД (Postgres через compose-порт 15432 или SQLite generic — как в существующих интеграционных тестах).

## Risks / Trade-offs

**[Риск] Дубликат публикации при падении между publish и mark** → **Принято:** at-least-once; подписчики идемпотентны (зафиксировано в спеке).

**[Trade-off] Celery beat в одном процессе с воркером** → **Принято:** для MVP достаточно (один инстанс); горизонтальное масштабирование — отдельная задача.

**[Риск] Unknown event_type залипает** → **Принято:** помечается published_at + warning в лог; при ошибке маппинга payload (неизвестные поля) — Err → без пометки (повтор).