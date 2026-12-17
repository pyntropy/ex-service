"""Use Case: блокировка IP или учётки (1 файл = 1 действие).

Сценарий: блокировка при превышении порога (например, 5 неудачных попыток
входа). SET + TTL (длительность блока). Fail-closed: Valkey недоступен →
ProviderUnavailable (503).
"""

import structlog
from app.modules.rate_limit.errors import ProviderUnavailable
from app.modules.rate_limit.ports import RateLimitPort
from app.modules.rate_limit.schemas import BlockInput

logger = structlog.get_logger()


class BlockUseCase:
    """Сценарий блокировки: порт.block (SET + TTL)."""

    def __init__(self, port: RateLimitPort) -> None:
        """Сохраняет зависимость от хранилища (инжект через конструктор, D-4).

        Args:
            port: хранилище rate-limit (Valkey или mock).
        """
        self._port = port

    async def execute(self, input: BlockInput) -> None:
        """Блокирует IP или учётку.

        Args:
            input: scope, идентификатор, длительность, причина.

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        try:
            await self._port.block(input)
            logger.info(
                "rate_limit_blocked",
                scope=input.scope,
                identifier=input.identifier,
                duration=input.duration,
                reason=input.reason,
            )
        except ProviderUnavailable:
            logger.warning("rate_limit_block_failed", scope=input.scope)
            raise
