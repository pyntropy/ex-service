"""Use Case: разблокировка IP или учётки (1 файл = 1 действие).

Сценарий: админ-разблокировка или автоматическая разблокировка по TTL.
DEL ключа блокировки. Fail-closed: Valkey недоступен → ProviderUnavailable
(503).
"""

import structlog
from app.modules.rate_limit.errors import ProviderUnavailable
from app.modules.rate_limit.ports import RateLimitPort
from app.modules.rate_limit.schemas import UnblockInput

logger = structlog.get_logger()


class UnblockUseCase:
    """Сценарий разблокировки: порт.unblock (DEL)."""

    def __init__(self, port: RateLimitPort) -> None:
        """Сохраняет зависимость от хранилища (инжект через конструктор, D-4).

        Args:
            port: хранилище rate-limit (Valkey или mock).
        """
        self._port = port

    async def execute(self, input: UnblockInput) -> None:
        """Разблокирует IP или учётку.

        Args:
            input: scope, идентификатор.

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        try:
            await self._port.unblock(input)
            logger.info(
                "rate_limit_unblocked",
                scope=input.scope,
                identifier=input.identifier,
            )
        except ProviderUnavailable:
            logger.warning("rate_limit_unblock_failed", scope=input.scope)
            raise
