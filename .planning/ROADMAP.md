# Roadmap: ex-service

**Created:** 2026-12-09
**Mode:** micro-phases — roadmap растёт по одной фазе за раз (`/gsd-phase add`), каждая фаза — законченный вертикальный срез.

## Phases

### Phase 1: Фундамент ядра (логи + конфиг + БД)

**Goal:** Сервис работает с Postgres: структурированное логирование с маскированием ПДн, конфиг из env, alembic-миграции применяются при старте/деплое. Health-эндпоинт подтверждает живость БД.

**Requirements:** LOG-01, LOG-02, LOG-03, CFG-01, CFG-02, DB-01, DB-02

**Plans:** 4 plans

Plans:
- [ ] 01-01-PLAN.md — Tracer: env → конфиг (fail-fast) → async engine → health с проверкой БД → JSON-лог с request_id
- [ ] 01-02-PLAN.md — Маскирование ПДн/секретов: allowlist + denylist + regex-fallback (LOG-02)
- [ ] 01-03-PLAN.md — Alembic: async env.py из core/config, baseline 0001, upgrade head (DB-02)
- [ ] 01-04-PLAN.md — X-Request-ID в ответе, dev-файл логов, .env.example по D-06/D-07, документация команды миграций

**Success Criteria** (observable behavior):
1. `uv run uvicorn app.main:app` стартует с env-переменными и подключается к Postgres (compose: localhost:15432)
2. `/api/v1/health` возвращает состояние БД (200 при живой БД; деградация видна в ответе)
3. Все логи — структурированные (JSON/structlog), ПДн-поля маскируются; secret'ы не попадают в лот в открытом виде
4. Alembic: `uv run alembic upgrade head` создаёт baseline-схему и проходит без ошибок
5. Запуск сервиса без обязательных env-переменных падает с понятной ошибкой (fail-fast)

**Что НЕ входит:** UoW, event_bus, модули, авторизация — это следующие микрофазы.

### Phase 2: Observability — локальный стек Loki + Alloy + Prometheus + Grafana

**Goal:** Логи ex-service (JSON/structlog из stdout) собираются через Grafana Alloy и поступают в Loki; метрики сервиса доступны Prometheus; всё это — единый Grafana (лог-лента «хвост», поиск/фильтрация, дашборды). Стек поднимается одной командой `docker compose` и работает на локальной машине разработчика.

**Requirements:** OBS-01, OBS-02, OBS-03, OBS-04

**Success Criteria** (observable behavior):
1. `docker compose up -d` поднимает loki + alloy + prometheus + grafana (порты 3100, 9090, 3000) без ручной настройки
2. После старта ex-service в его логах появляется запись, которая через <30 сек видна в Grafana → Explore (Loki) по лейблам `service=ex-service` и `level`
3. Поиск/фильтр по `level=error` и по request-id работает в LogQL-запросе
4. Prometheus скрейпит метрики ex-service (`/metrics`) и отдаёт их в Grafana; дашборд с базовыми метрика (requests, latency, ошибки) отображается
5. Grafana провижинится автоматически (datasources + стартовый дашборд), пароль admin задан через env

**Что НЕ входит:** алерминг-правила, трейсинг (Tempo), внешние SaaS — позже.

---

*Roadmap растёт: следующие фазы добавляются через `/gsd-phase add` по мере продвижения.*
