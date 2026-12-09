# Requirements: ex-service

**Defined:** 2026-12-09
**Core Value:** Клиент может пройти путь «анкета юрлица → заявка на продукт → подписание документов КЭП → отслеживание статусов и сроков» без визита в банк.

Подход к scope: **микрофазы** — требования добавляются по одному перед каждой фазой, roadmap растёт по одной фазе за раз. Полный доменный scope — в `PROJECT.md` и `project-description.md`.

## v1 Requirements

### Logging (Фаза 1)

- [ ] **LOG-01**: Сервис пишет структурированные логи (structlog) с request-id и уровнем, формат настраивается через env
- [ ] **LOG-02**: Все логи маскируют ПДн (ФИО, паспортные данные, счета) — ни один secret/ПДн не уходит в лог в открытом виде
- [ ] **LOG-03**: Логи пишутся в stdout (для контейнерного рантайма) и читаются в dev-режиме локально

### Core config (Фаза 1)

- [ ] **CFG-01**: Конфигурация сервиса загружается из env через pydantic-settings (`core/config.py`); ни один hardcoded DSN/пароль в коде
- [ ] **CFG-02**: Значения по умолчанию не дают приложению стартовать без обязательных переменных (fail-fast при старте)

### Database (Фаза 1)

- [ ] **DB-01**: При старте сервиса устанавливается соединение с Postgres (SQLAlchemy 2.0 async, asyncpg); health-эндпоинт отражает состояние БД
- [ ] **DB-02**: Alembic инициализирован; первая миграция (baseline) создаёт пустую схему приложения и применяется автоматически при деплое

## v2 Requirements

Не определены — добавляются по мере продвижения по микрофазам (см. PROJECT.md → Active).

## Out of Scope

| Feature | Reason |
|---------|--------|
| ДБО: платежи, переводы | Никогда — принцип проекта |
| UI/фронтенд | Отдельный Vue-проект |
| Клиенты-физлица | Банк их не обслуживает |
| Верификация через СМЭВ/ФНС | Вне MVP; вручную сотрудником банка |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| LOG-01 | Phase 1 | Pending |
| LOG-02 | Phase 1 | Pending |
| LOG-03 | Phase 1 | Pending |
| CFG-01 | Phase 1 | Pending |
| CFG-02 | Phase 1 | Pending |
| DB-01 | Phase 1 | Pending |
| DB-02 | Phase 1 | Pending |

**Coverage:**
- v1 requirements: 7 total
- Mapped to phases: 7
- Unmapped: 0 ✓

---
*Requirements defined: 2026-12-09*
*Last updated: 2026-12-09 after initial definition (micro-phase mode: scope добавляется по фазам)*