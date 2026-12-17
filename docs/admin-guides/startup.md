# Как поднять сервис ex-service (для администратора)

**Дата:** 2026-12-15
**Для кого:** администратор/разработчик, поднимающий сервис локально или на сервере.

---

## 1. Что нужно заранее (prerequisites)

| Компонент | Версия | Зачем |
|---|---|---|
| Docker + Docker Compose | 24+ | инфраструктура (Postgres, Keycloak, Valkey, Loki, Grafana) |
| uv | 0.5+ | Python-менеджер (установка зависимостей, запуск сервиса) |
| Python | 3.12+ | рантайм приложения |

Проверка:

```bash
docker --version
uv --version
python3 --version
```

---

## 2. Инфраструктура (БД, Keycloak, Valkey)

Из корня репозитория:

```bash
docker compose up -d
```

Поднимутся: `ex-postgres` (15432), `ex-keycloak-postgres`, `ex-keycloak` (18080), `ex-valkey` (16379), `ex-valkey-admin` (18081).

Проверка:

```bash
docker compose ps
# все контейнеры — Up (healthy)
```

Переменные берутся из `.env` (см. `src/.env.example`) или дефолтами в `docker-compose.yml`. Для локальной разработки дефолты подходят — менять не нужно.

---

## 3. Лог-стек (Loki + Promtail + Grafana)

Отдельный профиль `logging` — поднимается только когда нужен:

```bash
docker compose --profile logging up -d
```

Поднимутся: `ex-loki` (127.0.0.1:3100), `ex-promtail`, `ex-grafana` (127.0.0.1:3000).

Проверка:

```bash
docker compose --profile logging ps
# ex-loki, ex-promtail, ex-grafana — Up (healthy)
curl -s http://localhost:3100/ready        # → ready
curl -s http://localhost:3000/api/health   # → {"database":"ok",...}
```

---

## 4. Запуск приложения ex-service

Из каталога `src/`:

```bash
cd src
uv sync --group dev          # установка зависимостей (первый раз)
uv run uvicorn app.main:app  # запуск сервиса
```

Сервис будет доступен на `http://localhost:8000`.

Проверка живости:

```bash
curl http://localhost:8000/api/v1/health
# → {"status":"ok"}
```

---

## 5. Переменные окружения

Файл `src/.env` (скопируй из `src/.env.example`). Обязательные:

| Переменная | Пример | Что это |
|---|---|---|
| `EX_DB_URL` | `postgresql+asyncpg://ex_service:ex_service_dev@localhost:15432/ex_service` | DSN Postgres |
| `VALKEY_URL` | `redis://:valkey_dev@localhost:16379/0` | URL Valkey |

Опциональные (дефолты подходят для dev):

| Переменная | Дефолт | Что это |
|---|---|---|
| `APP_ENV` | `dev` | окружение (логи: stdout + файл) |
| `LOG_FORMAT` | `json` | формат логов |
| `AUTH_PROVIDER` | `keycloak` | провайдер учёток |
| `KC_URL` | `http://localhost:18080` | Keycloak |
| `PRE_AUTH_ENCRYPTION_KEY` | — | Fernet-ключ шифрования ПДн в кеше (модуль `pre_auth`, Q11). Генерация: `uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |

Переменные лог-стека (для профиля `logging`):

| Переменная | Дефолт | Что это |
|---|---|---|
| `LOKI_RETENTION_PERIOD` | `720h` (30 дней) | срок хранения логов в Loki |
| `GRAFANA_PORT` | `3000` | порт Grafana |
| `GRAFANA_ADMIN_USER` | `admin` | логин Grafana |
| `GRAFANA_ADMIN_PASSWORD` | `admin` | пароль Grafana (сменить в prod!) |

---

## 6. Порядок полного старта (шпаргалка)

```bash
# 1. Инфраструктура
docker compose up -d

# 2. Лог-стек (опционально)
docker compose --profile logging up -d

# 3. Приложение
cd src && uv sync --group dev && uv run uvicorn app.main:app

# 4. Проверка
curl http://localhost:8000/api/v1/health
open http://localhost:3000  # Grafana (admin/admin)
```

---

## 7. Остановка

```bash
# 1. Приложение: Ctrl+C в терминале (или kill процесса uvicorn).
#    Если сервис запущен в фоне — найти и убить:
#      pkill -f "uvicorn app.main:app"

# 2. Инфраструктура:
docker compose down                # инфраструктура (контейнеры)
docker compose --profile logging down   # лог-стек
# С данными (Volumes): docker compose down -v
```

---

## Ссылки

- Как смотреть логи — `docs/admin/logs-viewing.md`.
- Формат логов и схема Loki/Grafana — `docs/infrastructure/logging.md`.
- Отложенные задачи (user_id) — `docs/infrastructure/deferred-user-id-logging.md`.