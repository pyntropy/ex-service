"""Порты модуля otp: контракты хранилища OTP, SMS-шлюза и email-шлюза (приватно).

Модуль не знает об адаптерах (правила 1 и 7 архитектуры): зависимости
инжектятся в Use Case через конструктор; реализации —
infrastructure/otp/ (ValkeyOtpAdapter, MockOtpAdapter, MockSmsAdapter,
MockEmailAdapter, SmtpEmailAdapter).

OtpPort — контракт хранилища: Use Case генерирует код и хеш, решает про
attempts/TTL и дерёт порт (save/load/increment_attempts/delete).
"""

from typing import Protocol, runtime_checkable

from app.modules.otp.schemas import OtpRecord


class OtpPort(Protocol):
    """Контракт хранилища OTP-записей (Valkey).

    Адаптеры не содержат бизнес-логики: только запись, чтение, инкремент
    attempts и удаление. Решения (какой код, когда истёк, лимит попыток)
    принимает Use Case.
    """

    async def save(
        self, record: OtpRecord, pre_auth_id: str, channel: str, ttl_seconds: int
    ) -> None:
        """Записывает OTP-запись в хранилище + TTL (жёсткий, не sliding).

        Args:
            record: OTP-запись (code_hash, attempts, max_attempts, sent_at,
                expires_at).
            pre_auth_id: идентификатор сессии.
            channel: канал (email/phone).
            ttl_seconds: TTL в секундах.
        """
        ...

    async def load(self, pre_auth_id: str, channel: str) -> OtpRecord | None:
        """Читает OTP-запись из хранилища.

        Args:
            pre_auth_id: идентификатор сессии.
            channel: канал (email/phone).

        Returns:
            OtpRecord или None, если ключ отсутствует (TTL истёк).
        """
        ...

    async def increment_attempts(self, pre_auth_id: str, channel: str) -> int:
        """Инкрементирует attempts при провале проверки.

        Args:
            pre_auth_id: идентификатор сессии.
            channel: канал (email/phone).

        Returns:
            новое значение attempts.
        """
        ...

    async def delete(self, pre_auth_id: str, channel: str) -> None:
        """Удаляет OTP-запись (успешная проверка — код больше не нужен).

        Args:
            pre_auth_id: идентификатор сессии.
            channel: канал (email/phone).
        """
        ...


class SmsPort(Protocol):
    """Контракт SMS-шлюза: отправка кодов на телефон.

    Mock-адаптер сейчас (лог в Loki); боевой провайдер — отдельный change.
    """

    async def send(self, phone: str, code: str) -> None:
        """Отправляет OTP-код на телефон.

        Args:
            phone: телефон получателя (E.164).
            code: 6-значный код.

        Raises:
            ProviderUnavailable: шлюз недоступен.
        """
        ...


@runtime_checkable
class EmailPort(Protocol):
    """Контракт email-шлюза: отправка OTP-кодов на email.

    Выбор провайдера через EMAIL_PROVIDER (mock/smtp): MockEmailAdapter —
    лог кода в Loki; SmtpEmailAdapter — боевая отправка через SMTP.
    """

    async def send(self, email: str, code: str) -> None:
        """Отправляет OTP-код на email.

        Args:
            email: адрес получателя.
            code: 6-значный код.

        Raises:
            ProviderUnavailable: провайдер недоступен.
        """
        ...
