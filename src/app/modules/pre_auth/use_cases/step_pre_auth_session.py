"""Use Case: обновление шага anonymous-сессии pre_auth (1 файл = 1 действие).

Сценарий: переход state-машины (email → email_verified и т.д.) с записью
ПДн (email/phone) в зашифрованном виде. Валидация переходов — здесь
(правило 3: бизнес-логика в execute()).
"""

import structlog
from app.core.result import Err, Ok, Result
from app.modules.pre_auth.errors import InvalidStep, PreAuthError
from app.modules.pre_auth.ports import PreAuthPort
from app.modules.pre_auth.schemas import StepInput
from app.modules.pre_auth.state_machine import next_step

logger = structlog.get_logger()


class StepPreAuthSessionUseCase:
    """Сценарий обновления шага с валидацией state-машины."""

    def __init__(self, port: PreAuthPort) -> None:
        """Сохраняет зависимость от хранилища (инжект через конструктор, D-4).

        Args:
            port: порт хранилища anonymous-сессий (Valkey или mock).
        """
        self._port = port

    async def execute(self, input: StepInput) -> Result[None, PreAuthError]:
        """Переводит сессию на следующий шаг state-машины.

        Валидирует переход (текущий шаг → новый шаг допустим), записывает
        ПДн (email/phone) в зашифрованном виде через update_fields_enc,
        обновляет шаг и TTL.

        Args:
            input: pre_auth_id, новый шаг, опционально email/phone.

        Returns:
            Ok(None) при успехе; Err(InvalidStep) при недопустимом переходе;
            Err(PreAuthExpired) при истёкшей сессии; Err(ProviderUnavailable)
            если хранилище недоступно.
        """
        session_result = await self._port.get(input.pre_auth_id)
        if session_result.is_err:
            return Err(session_result.error)
        session = session_result.value

        expected = next_step(session.type, session.step)
        if expected is None or input.step != expected:
            logger.warning(
                "pre_auth_invalid_step",
                pre_auth_id=input.pre_auth_id,
                current=session.step,
                requested=input.step,
            )
            return Err(InvalidStep())

        # ПДн (email/phone) пишутся отдельным вызовом: адаптер шифрует их
        # и хранит в Valkey только шифротекст (email_enc/phone_enc).
        plain: dict[str, str | None] = {}
        if input.email is not None:
            plain["email"] = input.email
        if input.phone is not None:
            plain["phone"] = input.phone

        if plain:
            result = await self._port.update_fields_enc(
                input.pre_auth_id, encrypted={"step": input.step}, plain=plain
            )
        else:
            result = await self._port.update_fields(input.pre_auth_id, {"step": input.step})
        if result.is_err:
            return Err(result.error)

        logger.info(
            "pre_auth_step_updated",
            pre_auth_id=input.pre_auth_id,
            step=input.step,
        )
        return Ok(None)
