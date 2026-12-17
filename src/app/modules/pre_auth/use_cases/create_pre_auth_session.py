"""Use Case: создание anonymous-сессии pre_auth (1 файл = 1 действие).

Сценарий: начало многошагового процесса (регистрация или вход).
Запись только в Valkey (ephemeral), в БД ничего не пишется (A4/A8).
"""

import structlog
from app.core.result import Err, Ok, Result
from app.modules.pre_auth.errors import PreAuthError
from app.modules.pre_auth.ports import PreAuthPort
from app.modules.pre_auth.schemas import CreateSessionInput, PreAuthSession

logger = structlog.get_logger()


class CreatePreAuthSessionUseCase:
    """Сценарий создания anonymous-сессии (registration/login)."""

    def __init__(self, port: PreAuthPort) -> None:
        """Сохраняет зависимость от хранилища (инжект через конструктор, D-4).

        Args:
            port: порт хранилища anonymous-сессий (Valkey или mock).
        """
        self._port = port

    async def execute(self, input: CreateSessionInput) -> Result[PreAuthSession, PreAuthError]:
        """Создаёт anonymous-сессию с sliding TTL 30 минут.

        Args:
            input: тип сессии, IP, User-Agent, опционально login_hash/keycloak_sid.

        Returns:
            Ok(PreAuthSession) при успехе; Err с доменной ошибкой, если
            хранилище недоступно. HTTP-слой не знает: маппинг Err в
            статус-коды делает router.py потребителя (правило 5).
        """
        result = await self._port.create(input)
        if result.is_err:
            logger.warning(
                "pre_auth_create_failed",
                session_type=input.type,
                reason=result.error.code,
            )
            return Err(result.error)
        session = result.value
        logger.info(
            "pre_auth_session_created",
            pre_auth_id=session.pre_auth_id,
            session_type=session.type,
        )
        return Ok(session)
