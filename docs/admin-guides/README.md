# Руководства администратора ex-service

**Дата:** 2026-12-15

Инструкции для администраторов и разработчиков сервиса ex-service.

---

## Содержание

| Документ | Описание |
|----------|----------|
| [startup.md](startup.md) | Как поднять сервис (инфраструктура, миграции, запуск) |
| [logs-viewing.md](logs-viewing.md) | Как смотреть логи (Loki, Grafana, Promtail) |
| [database-access.md](database-access.md) | Как подключиться к БД (DBeaver, psql, миграции) |

---

## Быстрые команды

```bash
# Поднять инфраструктуру
docker compose up -d

# Применить миграции
cd src && uv run alembic upgrade head

# Запустить сервис
cd src && uv run uvicorn app.main:app

# Применить миграции + запустить
cd src && uv run alembic upgrade head && uv run uvicorn app.main:app
```

---

## Доступы (dev)

| Сервис | URL | Логин/Пароль |
|--------|-----|--------------|
| Postgres | `localhost:15432` | `ex_service` / `ex_service_dev` |
| Keycloak | `localhost:18080` | admin / admin |
| Valkey | `localhost:16379` | пароль: `ex` |
| Loki | `localhost:3100` | — |
| Grafana | `localhost:3000` | admin / admin |
| valkey-admin | `localhost:18081` | — |

---

## Ссылки

- Архитектура: `instructions/architecture.md`
- Черновик проекта: `docs/draft.md`
- OpenSpec specs: `openspec/specs/`