# Design

## Context

`complete_registration.py` проверяет только `password == password_confirm` (шаг 3). Complexity (цифра + заглавная + строчная + спецсимвол) не проверяется нигде: Pydantic даёт только `min_length=12`. Спека требует: пароль без complexity → `400 weak_password` (через `Err(WeakPasswordError())`).

## Goals / Non-Goals

**Goals:**
- Complexity-проверка в Use Case до создания пользователя (fail-fast, до внешних вызовов)
- `Err(WeakPasswordError())` → 400 weak_password (существующий маппинг в router.py)
- Тесты: unit + integration
- Спеки

**Non-Goals:**
- Complexity в authz/login (пароль уже выдан, проверка на входе — отдельный flow)
- Rate-limit на attempts пароля (есть в rate_limit: `ip:logins` — login-flow, не registration)
- Проверка по словарям утёкших паролей (HIBP и т.п.) — отдельный change

## Decisions

### 1. Проверка до создания пользователя

**Решение:** complexity-проверка — шаг 3 Use Case (сразу после проверки pre_auth, до `keycloak_admin.create_user`). Провал → `Err(WeakPasswordError())`: пользователь Keycloak не создаётся, транзакция UoW не открывается, compensation не нужна.

**Обоснование:** fail-fast — не тратим ресурсы Keycloak на заведомо невалидный пароль.

### 2. Реализация проверки

**Решение:** `_check_password_complexity(password) -> bool` в том же Use Case:
- есть цифра: `any(c.isdigit() for c in password)`
- есть заглавная: `any(c.isupper() for c in password)`
- есть строчная: `any(c.islower() for c in password)`
- есть спецсимвол: `any(not c.isalnum() for c in password)`

Использование: одно место (Use Case) — хелпер не выносим в `core/` (правило: абстракции без второго использования — мусор).

**Обоснование:** стандартные str-методы, без зависимостей; unicode-спецсимволы (не-alnum) считаются спецсимволами — шире, чем ASCII-таблица, но безопасно.

### 3. Сообщения об ошибке

**Решение:** лог `registration_weak_password` с `pre_auth_id` (без пароля — маскирование ПДн); ответ клиенту — общий `weak_password` (детали не раскрываются, правило 5).

### 4. Тесты

**Решение:**
- unit: пароль без цифры / без заглавной / без строчной / без спецсимвола → `Err(WeakPasswordError)`; `keycloak_admin.calls == []` (пользователь не создан); валидный пароль → успех (существующий тест)
- integration: `password="alllowercase123"` (нет заглавной/спец) → 400 weak_password; `password="Str0ngP@ssw0rd!"` → успех (существующий)

**Обоснование:** покрывают новые ветки; существующие тесты не ломаются (валидный пароль проходит).

## Risks / Trade-offs

**[Trade-off] unicode-спецсимволы как «спец»** → **Принято:** шире ASCII-таблицы; пароль с кириллицей/эмодзи проходит — это не уязвимость (длина ≥ 12 + остальные категории обязательны).

**[Риск] Слом существующих тестов с простыми паролями** → **Проверено:** unit-тесты используют `Str0ngP@ssw0rd!` (валидный), integration — тот же. Нет.