---
gsd_state_version: "1.0"
status: unknown
stopped_at: "Paused at revision 1/3: repeat planner revision spawn (2 checker warnings), then checker + coverage gates"
last_updated: "2026-12-09T14:42:49.894Z"
state_head: 362f489184bb1e12f0be4d2a9a677b36b12547ac
progress:
  total_phases: 2
  completed_phases: 0
  total_plans: 4
  completed_plans: 0
  percent: 0
---

Total Phases: 0

# State: ex-service

## Project Reference

See: .planning/PROJECT.md (updated 2026-12-09)

**Core value:** Клиент может пройти путь «анкета → заявка → подписание КЭП → статусы» без визита в банк.
**Current focus:** Phase 1 — Фундамент ядра (логи + конфиг + БД)

## Current Phase

**Phase 1: Фундамент ядра** — Pending (not started)

## Phase History

| Phase | Name | Status |
|-------|------|--------|
| 1 | Фундамент ядра (логи + конфиг + БД) | Pending |
| 2 | Observability (Loki + Alloy + Prometheus + Grafana) | Pending |

## Session Memory

- 2026-12-09: Project initialized. Подход — микрофазы: roadmap растёт по одной фазе за раз через `/gsd-phase add`.
- 2026-12-09: Домен и scope — `.planning/project-description.md`; норматив архитектуры — `.planning/architecture.md`.
- 2026-12-09: Инфраструктура поднимается через `docker compose up -d` (Postgres 17 :15432, Keycloak :18080, Valkey :16379).
- 2026-12-09: Добавлена Phase 2 — Observability (Loki + Alloy + Prometheus + Grafana), требования OBS-01..04 в REQUIREMENTS.md.
- 2026-12-09: Решение по маскированию ПДн в логах: structlog processor по allowlist полей (ФИО/паспорт/счёт → `***`), secrets — только из env, в логах не логируются.
- 2026-12-09: Стек логов: Alloy (не Promtail — EOL) + Loki + Prometheus + Grafana в docker-compose; логи ex-service → stdout → Alloy → Loki; метрики `/metrics` → Prometheus; просмотр — Grafana Explore (LogQL) + дашборд.

---
*Last updated: 2026-12-09 after initialization*

## Session

**Last session:** 2026-12-09T14:42:49.863Z
**Stopped at:** Paused at revision 1/3: repeat planner revision spawn (2 checker warnings), then checker + coverage gates
**Resume file:** .planning/phases/01-fundament-yadra-logi-konfig-bd/01-CONTEXT.md
