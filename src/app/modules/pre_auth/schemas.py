"""DTO модуля pre_auth: данные anonymous-сессии и параметры её операций.

PreAuthSession — внутреннее представление сессии (из hash в Valkey);
email_enc/phone_enc хранятся зашифрованными (Fernet), расшифровка —
только внутри модуля. PreAuthSessionData — публичный DTO для потребителей
(public_api): содержит уже расшифрованные email/phone.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

PreAuthType = Literal["registration", "login"]
"""Тип сессии: registration или login — определяет state-машину."""

PreAuthStatus = Literal["active", "completed", "failed"]
"""Статус сессии: active (в процессе), completed (успех), failed (ошибка)."""


@dataclass(frozen=True)
class PreAuthSession:
    """Внутреннее представление anonymous-сессии (из hash в Valkey).

    Поля email/phone — в открытом виде (расшифрованы модулем при чтении);
    хранилище (Valkey) видит только *_enc.
    """

    pre_auth_id: str
    type: PreAuthType
    step: str
    status: PreAuthStatus
    ip: str
    user_agent: str
    created_at: datetime
    email: str | None = None
    phone: str | None = None
    login_hash: str | None = None
    keycloak_sid: str | None = None


@dataclass(frozen=True)
class PreAuthSessionData:
    """Публичный DTO сессии для потребителей (registration/authz).

    Содержит расшифрованные email/phone — только для внутреннего использования
    модулем-потребителем; в логи и БД не передаётся (правило 12).
    """

    pre_auth_id: str
    type: PreAuthType
    step: str
    status: PreAuthStatus
    email: str | None = None
    phone: str | None = None
    login_hash: str | None = None
    keycloak_sid: str | None = None


@dataclass(frozen=True)
class CreateSessionInput:
    """Входные параметры создания anonymous-сессии."""

    type: PreAuthType
    ip: str
    user_agent: str
    login_hash: str | None = None
    keycloak_sid: str | None = None


@dataclass(frozen=True)
class StepInput:
    """Входные параметры обновления шага сессии."""

    pre_auth_id: str
    step: str
    email: str | None = None
    phone: str | None = None
