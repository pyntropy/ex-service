# ex-service — личный кабинет Ex-bank (backend)

## What This Is

Backend личного кабинета банка **Ex-bank** для клиентов — юридических лиц и ИП (физлиц банк не обслуживает). Это **не ДБО**: кабинет закрывает документооборот по продуктам банка — заявки, документы жизненного цикла продукта, запросы на изменение, коммуникация с банком, календарь событий и задач. Фронтенд (Vue) — отдельный проект.

## Core Value

Клиент может пройти путь «анкета юрлица → заявка на продукт → подписание документов КЭП → отслеживание статусов и сроков» без визита в банк: всё, что нужно для документооборота, работает сквозным слоем и сразу деплоится в боевом контуре.

## Business Context

- **Customer**: клиенты банка — юрлица и ИП (представители/подписанты организации); сотрудники банка — верификация и сопровождение.
- **Revenue model**: часть банковских продуктов (гарантии, экспортные кредиты, расчётное обслуживание) — доход банка; кабинет — канал обслуживания, а не продажи.
- **Success metric**: доля клиентских операций документооборота, завершённых в кабинете без визита в отделение.
- **Strategy notes**: домен и scope — `.planning/project-description.md`; норматив архитектуры — `.planning/architecture.md`.

## Requirements

### Validated

- ✓ Каркас FastAPI (`src/app/main.py`) с health-эндпоинтом `/api/v1/health`, линт (ruff) и smoke-тест проходят — existing
- ✓ Локальная инфраструктура: Postgres 17, Keycloak 26 (IdP), Valkey 8 в `docker-compose.yml` — existing
- ✓ Единый архитектурный регламент и целевая структура (`AGENTS.md`, `.planning/architecture.md`) — existing

### Active

- [ ] Идентификация и анкета юрлица: регистрация компании, анкета (реквизиты, бенефициары, подписанты), верификация сотрудником банка, подтверждённая анкета — вход во все функции
- [ ] Аутентификация и авторизация: JWT через Keycloak, роли (клиент-представитель, сотрудник банка), управление пользователями организации
- [ ] Документооборот по продуктам: заявки на продукты (гарантии, кредиты, расчётные сервисы), загрузка/подписание документов, статусы из АБС, запросы на изменение
- [ ] Подписание документов УКЭП через КриптоПро (боевой + mock-адаптер)
- [ ] Хранение документов в S3/MinIO (боевой + local-адаптер)
- [ ] Календарь событий и задач: сроки по заявкам/документам (подача, досбор, продление, истечение), напоминания
- [ ] Коммуникация: сообщения между клиентом и банком в контексте заявок/документов
- [ ] Интеграция с АБС: обмен статусами и документами (боевой + mock-адаптер)
- [ ] Аудит критичных операций (append-only журнал, слушает доменные события)
- [ ] Автоматический деплой сервиса в боевое окружение

### Out of Scope

- ДБО: платежи, переводы, проведение операций — никогда, это принцип проекта
- Публичный сайт банка, пресс-центр, раскрытие информации — отдельный продукт
- UI/фронтенд — отдельный Vue-проект; здесь только backend
- Клиенты-физлица — банк их не обслуживает
- Верификация анкеты через гос-системы (СМЭВ, ФНС) — вне MVP; верификация вручную сотрудником банка

## Context

- **Текущее состояние**: greenfield-plus — есть каркас (`src/app/main.py`, дымовой тест) и спецификации; бизнес-кода нет. Codebase map: `.planning/codebase/`.
- **Архитектура**: модульный монолит с вертикальными bounded contexts (`identity`, `kyc`, `documents`, `communications`, `tasks`, `accounts`, `credits`, `trade_finance`, `audit`); слоистость router → use_cases → public_api, Unit of Work, Result[T, DomainError], transactional outbox, Protocol-контракты + ModuleRegistry, import-linter для границ. Норматив: `.planning/architecture.md`.
- **Стек**: Python ≥3.12, FastAPI, SQLAlchemy 2.0 (async) + asyncpg, Alembic, Pydantic v2 + pydantic-settings, uv; ruff + ty; structlog с маскированием ПДн.
- **Интеграции**: АБС (статусы/документы), КриптоПро/УКЭП, S3/MinIO, Kafka (событийный обмен + брокер Celery), Keycloak (JWT). Для каждой внешней системы — боевой и mock-адаптер.
- **Принципы разработки**: Vertical Slicing (фича от схемы БД до API и деплой), Tracer Bullet (минимальный путь фронт→БД до бизнес-логики), никакого овер-инжиниринга; боевое окружение с первого коммита.

## Constraints

- **Tech stack**: Python 3.12+, FastAPI, PostgreSQL 17, SQLAlchemy 2.0 async, Alembic — зафиксированы, менять нельзя без явного решения
- **Формат ошибок**: RFC 7807 для HTTP-слоя; ожидаемые ошибки — Result Err, не exceptions
- **Безопасность**: ПДн маскируются во всех логах; аудит append-only; JWT-проверка только в core/security.py
- **Границы модулей**: импорт между модулями только через public_api; enforce'ится import-linter'ом
- **Асинхронность**: блокирующие вызовы (КриптоПро, sync-SDK АБС) — только через threadpool
- **Frontend**: не часть этого репозитория; API-контракт проектируется под отдельный Vue-проект

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Модульный монолит вместо микросервисов | Один продукт, одна команда; границы enforced import-linter'ом | — Pending |
| Вертикальные срезы (Vertical Slicing) вместо горизонтальных слоёв | Боевой результат с первой фазы, ранняя проверка инфраструктуры | — Pending |
| Mock-адаптеры для всех внешних систем с первого дня | АБС/КриптоПро недоступны в dev; разработка не блокируется | — Pending |
| SQLAlchemy 2.0 async с самого начала | Запрос только в repository-слое, generic-типы, переносимость | — Pending |
| uv вместо pip/poetry | Быстрее, lock-файл, группы зависимостей | ✓ Good |
| Единый источник правды по архитектуре — `.planning/architecture.md` | Убраны дубли реглaментов и папка instructions/ | ✓ Good |

---

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-12-09 after initialization*