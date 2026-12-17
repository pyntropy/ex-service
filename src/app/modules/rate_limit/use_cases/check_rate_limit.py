"""Use Case: проверка rate-limit (1 файл = 1 действие).

Сценарий: проверка лимита перед дорогой операцией (создание pre_auth,
отправка OTP, password grant). GET + сравнение с порогом; при превышении —
RateLimitExceeded (429). Fail-closed: Valkey недоступен → ProviderUnavailable
(503).
"""

import structlog
from app.modules.rate_limit.errors import (
    AccountLocked,
    IpBlocked,
    ProviderUnavailable,
    RateLimitExceeded,
)
from app.modules.rate_limit.ports import RateLimitPort
from app.modules.rate_limit.schemas import THRESHOLDS, CheckLimitInput

logger = structlog.get_logger()


class CheckRateLimitUseCase:
    """Сценарий проверки rate-limit: порт.check_limit + сравнение с порогом."""

    def __init__(self, port: RateLimitPort) -> None:
        """Сохраняет зависимость от хранилища (инжект через конструктор, D-4).

        Args:
            port: хранилище rate-limit (Valkey или mock).
        """
        self._port = port

    async def execute(self, input: CheckLimitInput) -> None:
        """Проверяет лимит; при превышении — RateLimitExceeded.

        Args:
            input: операция, идентификатор.

        Raises:
            RateLimitExceeded: порог превышен.
            IpBlocked: IP заблокирован.
            AccountLocked: учётка заблокирована.
            ProviderUnavailable: Valkey недоступен.
        """
        # Проверяем блокировку (если scope=ip или acct).
        if input.operation.startswith("ip:"):
            if await self._port.is_blocked("ip", input.identifier):
                raise IpBlocked()
        elif input.operation == "acct":
            if await self._port.is_blocked("acct", input.identifier):
                raise AccountLocked()

        # Проверяем счётчик через порт.
        try:
            await self._port.check_limit(input)
        except ProviderUnavailable:
            logger.warning("rate_limit_check_failed", operation=input.operation)
            raise
        except RateLimitExceeded:
            threshold = THRESHOLDS[input.operation]
            logger.warning(
                "rate_limit_exceeded",
                operation=input.operation,
                identifier=input.identifier,
                threshold=threshold,
            )
            raise
