"""DTO модуля rate_limit: операции и параметры для методов порта.

RateLimitOperation — Literals операций (ip:flows, ip:otp, ip:logins, acct,
email, phone).
CheckLimitInput/IncrementInput/BlockInput/UnblockInput — входные параметры
для use cases.
"""

from dataclasses import dataclass
from typing import Literal

RateLimitOperation = Literal[
    "ip:flows",  # Созданий pre_auth с IP (порог 5, окно 1 час)
    "ip:otp",  # OTP-запросов с IP (порог 3, окно 1 час)
    "ip:otp_verify",  # Проверок OTP-кода с IP (порог 10, окно 1 час)
    "ip:logins",  # Попыток входа с IP (порог 5, окно 1 мин)
    "acct",  # Неудачных логинов на учётку (порог 10, окно 1 час)
    "email",  # Email-OTP запросов на email (порог 3, окно 1 час)
    "phone",  # Phone-OTP запросов на телефон (порог 3, окно 1 час)
]
"""Операция rate-limit: что считаем."""

BlockScope = Literal["ip", "acct"]
"""Scope блокировки: IP или учётка."""

THRESHOLDS: dict[str, int] = {
    "ip:flows": 5,  # Созданий pre_auth с IP (порог 5)
    "ip:otp": 3,  # OTP-запросов с IP (порог 3)
    "ip:otp_verify": 10,  # Проверок OTP-кода с IP (порог 10)
    "ip:logins": 5,  # Попыток входа с IP (порог 5)
    "acct": 10,  # Неудачных логинов на учётку (порог 10)
    "email": 3,  # Email-OTP запросов на email (порог 3)
    "phone": 3,  # Phone-OTP запросов на телефон (порог 3)
}
"""Пороги операций: сколько запросов допустимо за окно (D-3)."""

WINDOWS: dict[str, int] = {
    "ip:flows": 3600,  # 1 час
    "ip:otp": 3600,  # 1 час
    "ip:otp_verify": 3600,  # 1 час
    "ip:logins": 60,  # 1 мин
    "acct": 3600,  # 1 час
    "email": 3600,  # 1 час
    "phone": 3600,  # 1 час
}
"""Окна сброса счётчиков в секундах (D-3)."""


@dataclass(frozen=True)
class CheckLimitInput:
    """Входные параметры проверки лимита."""

    operation: RateLimitOperation
    identifier: str  # IP, HMAC логина, HMAC email/телефона


@dataclass(frozen=True)
class IncrementInput:
    """Входные параметры инкремента счётчика."""

    operation: RateLimitOperation
    identifier: str


@dataclass(frozen=True)
class BlockInput:
    """Входные параметры блокировки."""

    scope: BlockScope
    identifier: str  # IP или HMAC логина
    duration: int  # длительность блока в секундах (15–60 мин)
    reason: str  # причина блокировки (для аудита)


@dataclass(frozen=True)
class UnblockInput:
    """Входные параметры разблокировки."""

    scope: BlockScope
    identifier: str
