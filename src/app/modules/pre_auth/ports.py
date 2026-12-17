"""Порт модуля pre_auth: контракт хранилища anonymous-сессий (приватно).

Модуль не знает об адаптерах (правила 1 и 7 архитектуры): зависимость
инжектится в Use Case через конструктор; реализация —
infrastructure/pre_auth/ (ValkeyPreAuthAdapter, MockPreAuthAdapter).

Порт работает с зашифрованными ПДн (email_enc/phone_enc) — шифрование
выполняет адаптер (Fernet, ключ из env). Use Case видит только открытые
данные (модуль расшифровывает/шифрует внутри себя).
"""

from typing import Protocol

from app.core.result import Result
from app.modules.pre_auth.errors import PreAuthError
from app.modules.pre_auth.schemas import (
    CreateSessionInput,
    PreAuthSession,
)


class PreAuthPort(Protocol):
    """Контракт хранилища anonymous-сессий (Valkey).

    Все методы асинхронные и возвращают Result — ожидаемые ошибки (истёкшая
    сессия, Valkey недоступен) не бросаются как исключения (правило 5).
    """

    async def create(self, input: CreateSessionInput) -> Result[PreAuthSession, PreAuthError]:
        """Создаёт anonymous-сессию с sliding TTL 30 минут.

        Args:
            input: тип сессии, IP, User-Agent, опционально login_hash/keycloak_sid.

        Returns:
            Ok(PreAuthSession) при успехе; Err(EncryptionError) при ошибке
            шифрования; Err(ProviderUnavailable) если Valkey недоступен.
        """
        ...

    async def get(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
        """Читает сессию по pre_auth_id (с расшифровкой ПДн).

        Args:
            pre_auth_id: идентификатор сессии из cookie.

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если сессия
            истекла (TTL) или не найдена; Err(EncryptionError) при ошибке
            расшифровки; Err(ProviderUnavailable) если Valkey недоступен.
        """
        ...

    async def update_fields(
        self, pre_auth_id: str, fields: dict[str, str]
    ) -> Result[PreAuthSession, PreAuthError]:
        """Обновляет поля сессии (step, email_enc, phone_enc, ...) и обновляет TTL.

        ПДн (email/phone) должны приходить уже зашифрованными (адаптер
        шифрует их при записи через update_fields_enc).

        Args:
            pre_auth_id: идентификатор сессии.
            fields: поля для обновления (например, {"step": "email_verified"}).

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если сессия
            истекла; Err(EncryptionError) при ошибке; Err(ProviderUnavailable)
            если Valkey недоступен.
        """
        ...

    async def update_fields_enc(
        self,
        pre_auth_id: str,
        encrypted: dict[str, str],
        plain: dict[str, str | None],
    ) -> Result[PreAuthSession, PreAuthError]:
        """Обновляет поля сессии с записью расшифрованных ПДн.

        Адаптер записывает encrypted-поля (email_enc/phone_enc) в hash и
        обновляет TTL. plain-поля (email/phone в открытом виде) адаптер
        использует только для возврата обновлённой сессии.

        Args:
            pre_auth_id: идентификатор сессии.
            encrypted: зашифрованные поля для записи ({"email_enc": "..."}).
            plain: открытые значения для возврата ({"email": "..."}).

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если сессия
            истекла; Err(ProviderUnavailable) если Valkey недоступен.
        """
        ...

    async def complete(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
        """Помечает сессию как completed (status=completed) и обновляет TTL.

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если сессия
            истекла; Err(ProviderUnavailable) если Valkey недоступен.
        """
        ...

    async def fail(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
        """Помечает сессию как failed (status=failed).

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если сессия
            истекла; Err(ProviderUnavailable) если Valkey недоступен.
        """
        ...

    async def close(self) -> None:
        """Закрывает соединение с Valkey (вызывается composition root при остановке)."""
        ...
