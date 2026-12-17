# Tasks

## 1. Зависимости и конфиг

- [x] 1.1 `src/pyproject.toml`: добавить `celery[redis]>=5.4`; `uv sync --group dev`
- [x] 1.2 `.env.example`: блок `OUTBOX_WORKER_INTERVAL` (дефолт 5) — период выборки unpublish-нутых (сек)

## 2. Repository

- [x] 2.1 `src/app/modules/registration/repository.py`: `fetch_unpublished(limit) -> Sequence[Outbox]` (WHERE published_at IS NULL, ORDER BY created_at, LIMIT) и `mark_published(ids) -> int` (UPDATE published_at=NOW())

## 3. Воркер

- [x] 3.1 `src/app/infrastructure/tasks/outbox_worker.py`: Celery-приложение (broker = valkey_url), periodic beat `publish_outbox_events` (interval из конфига), задача: выборка → маппинг event_type → dataclass (EVENT_REGISTRY) → EventBus.publish → mark_published; unknown event_type → пометка + warning; падение публикации → без пометки
- [x] 3.2 `src/app/main.py`: `app.state.event_bus = EventBus()` (единая шина приложения); Celery-приложение не импортируется в main (отдельный процесс)

## 4. Тесты

- [x] 4.1 `tests/unit/modules/registration/test_repository.py` (или расширение существующего): fetch_unpublished (только NULL, limit, порядок), mark_published (обновляет)
- [x] 4.2 `tests/unit/infrastructure/test_outbox_worker.py` (новый): публикация+пометка; unknown event_type → пометка; падение publish → без пометки
- [x] 4.3 `tests/integration/test_outbox_worker.py` (новый): insert Outbox → задача → published_at != NULL
- [x] 4.4 `uv run pytest tests/ -q` — все проходят

## 5. Спеки и проверка

- [x] 5.1 `docs/API/registration/profile.md`: раздел «Расхождения» — пункт 7 → «согласовано»; шаг 10 — уточнить техническую деталь (воркер реализован, как запускать)
- [x] 5.2 `openspec/specs/outbox-worker/spec.md` — синк новой capability
- [x] 5.3 `uv run ruff check app tests && uv run ruff format --check app tests` — без ошибок
- [x] 5.4 `uv run pyright app/infrastructure/tasks/ app/modules/registration/repository.py app/main.py` — без ошибок