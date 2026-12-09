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

## Session Memory

- 2026-12-09: Project initialized. Подход — микрофазы: roadmap растёт по одной фазе за раз через `/gsd-phase add`.
- 2026-12-09: Домен и scope — `.planning/project-description.md`; норматив архитектуры — `.planning/architecture.md`.
- 2026-12-09: Инфраструктура поднимается через `docker compose up -d` (Postgres 17 :15432, Keycloak :18080, Valkey :16379).

---
*Last updated: 2026-12-09 after initialization*