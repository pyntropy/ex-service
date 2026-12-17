"""DTO модуля otp: данные OTP-записи и параметры её операций.

OtpRecord — внутреннее представление записи из hash в Valkey.
OtpChannel — канал отправки (email/phone).
SendOtpInput/VerifyOtpInput/ResendOtpInput — входные параметры для use cases.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

OtpChannel = Literal["email", "phone"]
"""Канал OTP: email (Keycloak Verify Email) или phone (SMS-шлюз ex-service)."""


@dataclass(frozen=True)
class OtpRecord:
    """Внутреннее представление OTP-записи (из hash в Valkey).

    Поле code_hash — argon2id-хеш 6-значного кода; открытый код не хранится.
    """

    code_hash: str
    attempts: int
    max_attempts: int
    sent_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class SendOtpInput:
    """Входные параметры отправки OTP."""

    pre_auth_id: str
    channel: OtpChannel
    destination: str  # email или телефон (E.164)


@dataclass(frozen=True)
class VerifyOtpInput:
    """Входные параметры проверки OTP."""

    pre_auth_id: str
    channel: OtpChannel
    code: str  # 6-значный код от пользователя


@dataclass(frozen=True)
class ResendOtpInput:
    """Входные параметры повторной отправки OTP."""

    pre_auth_id: str
    channel: OtpChannel
    destination: str  # email или телефон (E.164)
