"""Use Case: завершение anonymous-сессии pre_auth (1 файл = 1 действие).

Сценарий: конец многошагового процесса — регистрация (профиль создан) или
вход (OTP подтверждён). Помечает сессию completed, возвращает данные для
создания auth_sessions / токенов потребителю.
"""

import structlog
from app.core.result import Err, Ok, Result
from app.modules.pre_auth.errors import InvalidStep, PreAuthError
from app.modules.pre_auth.ports import PreAuthPort
from app.modules.pre_auth.schemas import PreAuthSession
from app.modules.pre_auth.state_machine import next_step

logger = structlog.get_logger()


class CompletePreAuthSessionUseCase:
    """Сценарий завершения anonymous-сессии."""

    def __init__(self, port: PreAuthPort) -> None:
        """Сохраняет зависимость от хранилища (инжект через конструктор, D-4).

        Args:
            port: порт хранилища anonymous-сессий (Valkey или mock).
        """
        self._port = port

    async def execute(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
        """Завершает сессию: проверяет состояние, помечает completed.

        Валидирует, что сессия в завершаемом состоянии (phone_verified для
        регистрации, otp_pending для входа). Расшифрованные ПДн (email/phone)
        и keycloak_sid возвращаются в сессии для потребителя.

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSession) с данными сессии; Err(InvalidStep) если
            состояние не завершаемое; Err(PreAuthExpired) при истёкшей сессии.
        """
        session_result = await self._port.get(pre_auth_id)
        if session_result.is_err:
            return Err(session_result.error)
        session = session_result.value

        # Завершение возможно только из последнего активного шага.
        expected = next_step(session.type, session.step)
        if expected != "completed":
            logger.warning(
                "pre_auth_complete_invalid_state",
                pre_auth_id=pre_auth_id,
                step=session.step,
            )
            return Err(InvalidStep())

        result = await self._port.complete(pre_auth_id)
        if result.is_err:
            return Err(result.error)

        logger.info(
            "pre_auth_session_completed",
            pre_auth_id=pre_auth_id,
            session_type=session.type,
        )
        return Ok(result.value)


class FailPreAuthSessionUseCase:
    """Сценарий отказа anonymous-сессии (компенсация сбоя)."""

    def __init__(self, port: PreAuthPort) -> None:
        """Сохраняет зависимость от хранилища (инжект через конструктор, D-4).

        Args:
            port: порт хранилища anonymous-сессий (Valkey или mock).
        """
        self._port = port

    async def execute(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
        """Помечает сессию failed (компенсация при сбое внешнего процесса).

        Используется registration при провале компенсации (БД упала после
        создания пользователя в Keycloak, delete_user не сработал):
        сессия помечается failed для ИБ-алерта и ручного разбора (решение Q12).

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSession) с данными сессии; Err(PreAuthExpired) при
            истёкшей сессии.
        """
        result = await self._port.fail(pre_auth_id)
        if result.is_err:
            return Err(result.error)

        logger.warning(
            "pre_auth_session_failed",
            pre_auth_id=pre_auth_id,
        )
        return Ok(result.value)
