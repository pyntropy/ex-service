# Подключение к базе данных ex-service

**Дата:** 2026-12-15
**Для кого:** администратор/разработчик, подключающийся к БД через DBeaver или psql.

---

## 1. Параметры подключения (dev)

| Параметр | Значение         |
| -------- | ---------------- |
| Host     | `localhost`      |
| Port     | `15432`          |
| Database | `ex_service`     |
| User     | `ex_service`     |
| Password | `ex_service_dev` |
| SSL      | выключен (dev)   |

**DSN (Postgres):**
```
postgresql://ex_service:ex_service_dev@localhost:15432/ex_service
```

**DSN (SQLAlchemy async):**
```
postgresql+asyncpg://ex_service:ex_service_dev@localhost:15432/ex_service
```

---

## 2. DBeaver

### 2.1 Создание подключения

1. **New Database Connection** → выберите **PostgreSQL**.
2. Заполните параметры:
   - **Host:** `localhost`
   - **Port:** `15432`
   - **Database:** `ex_service`
   - **Username:** `ex_service`
   - **Password:** `ex_service_dev`
3. **Test Connection** → должно быть успешно.
4. **Finish**.

### 2.2 Выполнение SQL

1. Откройте **SQL Editor** (F3 или Query → New SQL Editor).
2. Выполните запрос:
   ```sql
   SELECT * FROM alembic_version;
   ```
3. Для применения миграций:
   ```bash
   cd src && uv run alembic upgrade head
   ```

---

## 3. psql (командная строка)

### 3.1 Подключение

```bash
psql -h localhost -p 15432 -U ex_service -d ex_service
```

Или через DSN:
```bash
psql postgresql://ex_service:ex_service_dev@localhost:15432/ex_service
```

### 3.2 Полезные команды

```sql
-- Список таблиц
\dt

-- Описание таблицы
\d users

-- Применить миграции (из shell)
\! cd src && uv run alembic upgrade head

-- Выйти
\q
```

---

## 4. Переменные окружения

DSN для приложения задаётся в `.env` (корень `src/`):

```bash
EX_DB_URL=postgresql+asyncpg://ex:ex@localhost:15432/ex_service
```

**Пример `.env`:**
```bash
EX_DB_URL=postgresql+asyncpg://ex_service:ex_service_dev@localhost:15432/ex_service
VALKEY_URL=redis://:ex@localhost:16379/0
APP_ENV=dev
LOG_FORMAT=json
```

---

## 5. Миграции (Alembic)

### 5.1 Применение

```bash
cd src
uv run alembic upgrade head
```

### 5.2 Откат

```bash
cd src
uv run alembic downgrade -1
```

### 5.3 Статус

```bash
cd src
uv run alembic current
uv run alembic history
```

---

## 6. Проверка подключения

### 6.1 Через приложение

```bash
cd src
uv run python -c "
from app.core.config import get_settings
settings = get_settings()
print(settings.ex_db_url.get_secret_value())
"
```

### 6.2 Через SQL

```sql
-- Проверить версию Postgres
SELECT version();

-- Проверить список баз
\l

-- Проверить таблицы в схеме public
\dt
```

---

## 7. Проблемы и решения

### 7.1 «Connection refused»

**Проблема:** Postgres не запущен.

**Решение:**
```bash
docker compose up -d postgres
```

### 7.2 «Database does not exist»

**Проблема:** база `ex_service` не создана.

**Решение:**
```bash
docker compose exec postgres psql -U ex -c "CREATE DATABASE ex_service;"
```

### 7.3 «Password authentication failed»

**Проблема:** неверный пароль или пользователь.

**Решение:** проверьте `.env` и параметры в docker-compose.yml.

---

## 8. Безопасность (prod)

**В prod:**
- Используйте SSL (`sslmode=require`).
- Пароль через секреты (не в `.env` в репозитории).
- Ограничьте доступ по IP (firewall).
- Используйте read-only реплику для отчётов.

---

## Ссылки

- Docker Compose: `docker-compose.yml` (сервис `postgres`).
- Миграции: `src/alembic/`.
- Конфигурация: `src/app/core/config.py`.
- Инструкция по запуску сервиса: `docs/admin-guides/startup.md`.