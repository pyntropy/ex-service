"""Use Case: инкремент счётчика rate-limit (1 файл = 1 действие).

Сценарий: инкремент счётчика перед отправкой OTP или созданием pre_auth.
INCR + TTL (окно сброса). Fail-closed: Valkey недоступен → ProviderUnavailable
(503).
"""

import structlog
from app.modules.rate_limit.errors import ProviderUnavailable
from app.modules.rate_limit.ports import RateLimitPort
from app.modules.rate_limit.schemas import IncrementInput

logger = structlog.get_logger()


class IncrementRateLimitUseCase:
    """Сценарий инкремента счётчика: порт.increment + TTL."""

    def __init__(self, port: RateLimitPort) -> None:
        """Сохраняет зависимость от хранилища (инжект через конструктор, D-4).

        Args:
            port: хранилище rate-limit (Valkey или mock).
        """
        self._port = port

    async def execute(self, input: IncrementInput) -> int:
        """Инкрементирует счётчик; возвращает новое значение.

        Args:
            input: операция, идентификатор.

        Returns:
            новое значение счётчика.

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        try:
            new_value = await self._port.increment(input)
            logger.info(
                "rate_limit_incremented",
                operation=input.operation,
                identifier=input.identifier,
                count=new_value,
            )
            return new_value
        except ProviderUnavailable:
            logger.warning("rate_limit_increment_failed", operation=input.operation)
            raise
