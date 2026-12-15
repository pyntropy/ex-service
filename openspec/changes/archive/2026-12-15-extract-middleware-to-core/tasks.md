# Tasks

## 1. Перенос RequestIdMiddleware

- [x] 1.1 Создать `src/app/core/middleware/` с `__init__.py` (экспорт `RequestIdMiddleware`) и `request_id.py` (код класса из `logger.py` без изменений поведения). Проверка: `grep -rn "class RequestIdMiddleware" src/app/core/middleware/` находит класс; `uv run python -c "from app.core.middleware import RequestIdMiddleware"` проходит.
- [x] 1.2 Удалить `RequestIdMiddleware` и ставшие ненужными импорты (`time`, `uuid`, `Mapping/MutableMapping/Sequence` при отсутствии других dùng, ASGI-типы) из `src/app/core/logger.py`. Проверка: `grep -n "RequestIdMiddleware\|import time\|import uuid" src/app/core/logger.py` — пусто; `uv run ruff check app/core/logger.py` — без ошибок.
- [x] 1.3 Обновить импорт в `src/app/main.py`: `from app.core.middleware import RequestIdMiddleware`. Проверка: `grep -n "RequestIdMiddleware" src/app/main.py` — импорт из `app.core.middleware`; `uv run python -c "import app.main"` проходит.

## 2. Проверка поведения

- [x] 2.1 Прогнать интеграционные тесты request-id: `uv run pytest tests/integration/test_request_id.py` — все тесты проходят (заголовок echoing, UUID, обрезка, `http_request` в логах).
- [x] 2.2 Прогнать полный набор: `uv run pytest`, `uv run ruff check app tests`, `uv run pyright` — зелёные. Проверка: все команды завершаются без ошибок.

## 3. Документация

- [x] 3.1 Обновить `docs/middleware/request-id.md`: поле «Файл» → `src/app/core/middleware/request_id.py`, раздел «Реализация» — каталог `core/middleware/`, ссылки. Проверка: документ содержит актуальный путь, старый путь `core/logger.py` не упоминается как местоположение middleware.
- [x] 3.2 Обновить `docs/infrastructure/logging.md`: раздел 1.5 —middleware живёт в `src/app/core/middleware/request_id.py`. Проверка: документ ссылается на новый путь.
- [x] 3.3 Внести правки в `.planning/architecture.md`: добавить `middleware/` в целевую структуру `src/app/core/` (подпункт к «Ядро фреймворка») и зафиксировать правило размещения middleware (pure-ASGI, по одному классу на файл, каталог `core/middleware/`). Проверка: `grep -n "middleware" .planning/architecture.md` — структура и правило описаны; регламент в разделе 2 дополнён.

## Workflow follow-up

- Архивировать change после ревью (`openspec archive extract-middleware-to-core`).