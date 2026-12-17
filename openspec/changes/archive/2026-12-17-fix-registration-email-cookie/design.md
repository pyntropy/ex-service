# Design

## Context

Шаг 1 регистрации (`POST /api/v1/registration/email`) создаёт pre_auth-сессию в Valkey, но `pre_auth_id` не возвращается наружу — cookie `reg_pre_auth` не устанавливается (TODO в router.py). Шаг 2 (`email/verify`) читает cookie → 403. Спека `docs/API/registration/email.md` (шаг 5) уже описывает установку cookie — код ей не соответствует.

## Goals / Non-Goals

**Goals:**
- Use Case возвращает `pre_auth_id` в DTO
- Роутер ставит cookie `reg_pre_auth` (HttpOnly, Secure, SameSite=Strict, Path=/api/v1/registration)
- Занятый email — без cookie (сессия не создаётся)
- Тесты unit + integration

**Non-Goals:**
- Cookie `login_pre_auth` (authz)
- Изменение state-машины регистрации

## Decisions

### 1. DTO RegistrationEmailResponse

**Решение:** добавить поле `pre_auth_id: str | None` (None при занятом email — сессия не создаётся). Ответ JSON содержит `step` + `pre_auth_id`.

**Обоснование:** user enumeration закрыт — при занятом email `pre_auth_id=None` (как и раньше, ответ одинаковый), при свободном — UUID сессии.

### 2. Роутер

**Решение:** после `result.is_ok` — `response.set_cookie("reg_pre_auth", value=result.value.pre_auth_id, httponly=True, secure=True, samesite="strict", path="/api/v1/registration")` если `pre_auth_id` не None. Паттерн — как `refresh_token` в profile-роутере.

**Обоснование:** единый стиль установки cookie; Path изолирует cookie модуля регистрации.

### 3. Тесты

**Решение:**
- unit: `test_send_email_otp_use_case.py` — проверка `pre_auth_id` в DTO (успех + занятый email)
- integration: `test_registration_email.py` — Set-Cookie в заголовках ответа (успех) + отсутствие (занятый email)

**Обоснование:** покрывают новую ветку cookie.

## Risks / Trade-offs

**[Риск] pre_auth_id в ответе — утечка UUID сессии** → **Принято:** UUID v7 анонимной сессии не является ПДн; cookie HttpOnly всё равно обязательна. Ответ нужен клиенту для последующих шагов.

**[Trade-off] Поле pre_auth_id в DTO ответа (видимо в JSON)** → **Принято:** альтернатива — возвращать через заголовок; DTO проще и тестируемо.