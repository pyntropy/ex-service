# Как смотреть логи ex-service (для администратора)

**Дата:** 2026-12-15
**Для кого:** администратор/дежурный, расследующий инциденты или наблюдающий за сервисом.

---

## 1. Где живут логи

| Режим | Куда пишутся | Как смотреть |
|---|---|---|
| `APP_ENV=dev` (локально) | stdout (терминал) + файл `src/logs/app.log` | терминал, файл, Grafana |
| `APP_ENV=prod` (контейнер) | stdout контейнера → Docker → Loki | Grafana |
| Loki (после сборки Promtail) | хранилище Loki (volume `loki-data`) | Grafana Explore / LogQL |

**Важно:** все логи маскируются в приложении до записи — ПДн (ФИО, паспорт, СНИЛС, ИНН, счета, телефон, email) и секреты (пароль, токен, DSN) заменяются на `***`. В логах их нет в открытом виде.

---

## 2. Хосты и порты

| Сервис | Адрес | Логин | Пароль |
|---|---|---|---|
| Grafana | `http://localhost:3000` | `admin` | `admin` (задаётся `GRAFANA_ADMIN_PASSWORD`) |
| Loki API | `http://localhost:3100` | — (без auth, только localhost) | — |
| Valkey admin | `http://localhost:18081` | — | `valkey_dev` |
| Keycloak | `http://localhost:18080` | `admin` | `admin_dev` |

**Смена пароля Grafana:** переменная `GRAFANA_ADMIN_PASSWORD` в `.env` или через UI (Profile → Change password). В prod — обязательно сменить и не выставлять Grafana в интернет (только VPN/SSO).

---

## 3. Как посмотреть логи в Grafana

### 3.1 Дашборд «Ошибки и latency»

1. Открой `http://localhost:3000`, войди как `admin/admin`.
2. Слева → **Dashboards** → «ex-service: Ошибки и latency».
3 Панели:
   - **Ошибки (level=error) по времени** — бар-чарт, ошибки/мин.
   - **Latency (duration_ms) по endpoint'ам** — средняя длительность запросов.
   - **Последние ошибки** — лог-поток level=error.

### 3.2 Explore (произвольные запросы)

1. Слева → **Explore** → выбери datasource **Loki**.
2. Введи LogQL-запрос (см. раздел 4).

---

## 4. Примеры LogQL-запросов

```logql
# Все ошибки за последний час
{service="ex-service", level="error"}

# Запросы по конкретному endpoint'у с ошибкой 500
{service="ex-service"} | json | path="/api/v1/kyc/submit" | status="500"

# Трассировка по request_id (все события запроса)
{service="ex-service"} | json | request_id="a1b2c3d4e5f6"

# Все действия конкретного пользователя (авторизованная зона, после реализации user_id)
{service="ex-service"} | json | user_id="550e8400-e29b-41d4-a716-446655440000"

# Суммарная длительность запросов по endpoint'ам (latency-дашборд)
sum by (path) (avg_over_time({service="ex-service"} | json | unwrap duration_ms [5m]))
```

**Где взять request_id:** он возвращается клиенту в заголовке ответа `x-request-id` — попроси пользователя сообщить его при обращении в поддержку.

---

## 5. Что делать при инциденте (порядок действий)

1. **Grafana → Explore** — таймлайн: найди события по `request_id` или `path`/`status`. Отсюда — что происходило и когда.
2. **security_events (Postgres)** — какие вердикты защиты сработали (ip_blocked, account_locked, risk_alert). Таблица в БД ex-service.
3. **auth_sessions (Postgres)** — какие сессии созданы/отозваны, с каких устройств. Таблица в БД ex-service.
4. **Keycloak Admin** (`http://localhost:18080`, admin/admin_dev) — UserSession по `sid`, история аутентификаций, состояние учётки.

Сводная таблица «что и где смотрим» — `docs/draft.md` §3.4.7.

---

## 6. Логи без Grafana (быстрый доступ)

```bash
# Файл логов (dev-режим):
tail -f src/logs/app.log

# stdout контейнера (prod, когда сервис в Docker):
docker logs ex-service -f

# Loki API напрямую (только localhost):
curl -s "http://localhost:3100/loki/api/v1/query_range?query=%7Bservice%3D%22ex-service%22%7D&start=$(date -v-5M +%s)000000000&end=$(date +%s)000000000" | python3 -m json.tool
```

---

## 7. Ретенция логов

- Loki хранит логи **30 дней** (настраивается `LOKI_RETENTION_PERIOD`, по умолчанию `720h`).
- Для ИБ: при инциденте заморозь ретенцию для затронутого периода (не удаляй логи).
- Подробно — `docs/infrastructure/logging.md` §5.6.

---

## Ссылки

- Как поднять сервис — `docs/admin/startup.md`.
- Формат логов, обязательные поля, маскирование — `docs/infrastructure/logging.md`.
- Отложенные задачи (user_id в логах) — `docs/infrastructure/deferred-user-id-logging.md`.