# Design

## Context

Модель `User` (identity, миграция 0002) хранит ФИО единой колонкой `full_name` — Use Case `complete_registration` пишет `f"{last_name} {first_name}"`, отчество теряется. Спека регистрации (`docs/API/registration/profile.md`) требует три колонки. Production не развёрнут — миграция безопасна, данные переносим из `full_name`.

## Goals / Non-Goals

**Goals:**
- Три колонки `last_name`/`first_name`/`middle_name` в `users` (middle_name nullable)
- Миграция 0006: перенос данных из `full_name`, удаление колонки
- Use Case пишет три колонки; логгер маскирует новые поля
- Спеки синхронизированы

**Non-Goals:**
- Production-данные (не развёрнуты)
- Изменение схемы Keycloak (отчество уже передаётся)

## Decisions

### 1. Миграция 0006

**Решение:** `ALTER TABLE users ADD COLUMN last_name text NOT NULL, ADD COLUMN first_name text NOT NULL, ADD COLUMN middle_name text NULL`; заполнение из `full_name`: `last_name = split_part(full_name, ' ', 1)`, `first_name = split_part(full_name, ' ', 2)`; `DROP COLUMN full_name`.

**Обоснование:** данные «Фамилия Имя» → две колонки; отчество в старых записях отсутствует (не сохранялось) — остаётся NULL. NOT NULL для last/first — как было для full_name.

### 2. ORM-модель

**Решение:** в `User` заменить `full_name` на `last_name: Mapped[str]`, `first_name: Mapped[str]`, `middle_name: Mapped[str | None]`. Порядок колонок: id → даты → данные (keycloak_user_id, email, phone, last_name, first_name, middle_name) → статус.

**Обоснование:** единый источник правды — ORM; комментарии на русском.

### 3. Use Case

**Решение:** в `complete_registration.py` `user_values` — три колонки вместо `full_name`; отчество из `input.middle_name` (nullable).

**Обоснование:** прямой перенос; `middle_name` уже в `ProfileRequest`.

### 4. Логгер

**Решение:** PII_FIELDS — заменить `full_name` на `last_name`, `first_name`, `middle_name` (`fio` остаётся — агрегатное поле).

**Обоснование:** маскирование ПДн (правило 12) — новые поля ФИО тоже маскируются.

### 5. Тесты

**Решение:** `tests/unit/test_identity_repository.py` — `full_name=` → `last_name=`/`first_name=`/`middle_name=`; integration-тест profile (если проверяет БД) — проверить.

**Обоснование:** модель меняется — тесты обновляем.

## Risks / Trade-offs

**[Риск] Миграция DROP COLUMN — данные без отчества не восстанавливаются** → **Принято:** отчество никогда не сохранялось, потеря нет.

**[Риск] split_part при пустом full_name** → **Принято:** в dev-БД нет данных; на production-миграции данных нет (не развёрнут).