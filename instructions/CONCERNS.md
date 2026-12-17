---
last_mapped_commit: 75f72ea0b6bee39c32b04a7d9290fdd005083204
last_mapped_at: 2026-12-09
---
# Codebase Concerns

**Analysis Date:** 2026-12-09

Проект на старте (greenfield): каркас FastAPI + дымовой тест, линт и тесты проходят.
Опасения и долг накапливаются по мере появления кода — аудит обновляется через `/gsd-map-codebase`.

Сейчас актуальных опасений нет.

## Tech Debt

Нет — кодовая база только начинается.

## Known Bugs

Не обнаружено: `ruff check` и `pytest` проходят.

## Security Considerations

Нет критичных: публичный эндпоинт один (`/api/v1/health`), ПДн не обрабатываются.
Замечание на будущее (не concern сейчас): при появлении приватных эндпоинтов — JWT через `core/security.py`; дефолтные пароли compose допустимы только для dev-контура.

## Performance Bottlenecks

Не применимо — нагрузки и тяжёлых операций нет.

## Fragile Areas

Не применимо — ломаться пока нечему.

## Scaling Limits

Не применимо.

## Dependencies at Risk

Не обнаружено критичного. мелочь: `httpx` + `starlette.testclient` дают `StarletteDeprecationWarning` при прогоне pytest — следить за совместимостью при обновлении FastAPI/Starlette.

## Missing Critical Features

Не применимо для старта: функциональность появляется фазами по ROADMAP.md.

## Test Coverage Gaps

Покрыто только живость сервиса (`src/tests/test_health.py`) — для greenfield это норма. Структура `tests/unit/` + `tests/integration/` заводится вместе с первым модулем (регламент: `instructions/architecture.md` §13).

---

*Concerns audit: 2026-12-09*