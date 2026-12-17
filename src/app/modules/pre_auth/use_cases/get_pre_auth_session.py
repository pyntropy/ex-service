"""Use Case: чтение anonymous-сессии pre_auth (1 файл = 1 действие).

Сценарий: проверка статуса сессии перед OTP и другими операциями
(потребители: registration/authz). Только чтение, без изменения состояния.
"""

import structlog
from app.core.result import Err, Ok, Result
from app.modules.pre_auth.errors import PreAuthError
from app.modules.pre_auth.ports import PreAuthPort
from app.modules.pre_auth.schemas import PreAuthSession

logger = structlog.get_logger()


class GetPreAuthSessionUseCase:
    """Сценарий чтения anonymous-сессии по идентификатору."""

    def __init__(self, port: PreAuthPort) -> None:
        """Сохраняет зависимость от хранилища (инжект через конструктор, D-4).

        Args:
            port: порт хранилища anonymous-сессий (Valkey или mock).
        """
        self._port = port

    async def execute(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
        """Читает сессию с расшифрованными ПДн.

        Args:
            pre_auth_id: идентификатор сессии из cookie.

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если сессия
            истекла или не найдена.
        """
        result = await self._port.get(pre_auth_id)
        if result.is_err:
            logger.warning(
                "pre_auth_get_failed",
                pre_auth_id=pre_auth_id,
                reason=result.error.code,
            )
            return Err(result.error)
        return Ok(result.value)
