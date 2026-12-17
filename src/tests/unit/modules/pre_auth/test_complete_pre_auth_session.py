"""Unit-тесты CompletePreAuthSessionUseCase (правило 13)."""

import asyncio

from app.infrastructure.pre_auth.mock_adapter import MockPreAuthAdapter
from app.modules.pre_auth.errors import InvalidStep, PreAuthError
from app.modules.pre_auth.schemas import CreateSessionInput, StepInput
from app.modules.pre_auth.use_cases.complete_pre_auth_session import CompletePreAuthSessionUseCase
from app.modules.pre_auth.use_cases.create_pre_auth_session import CreatePreAuthSessionUseCase
from app.modules.pre_auth.use_cases.step_pre_auth_session import StepPreAuthSessionUseCase


async def _make_session(port: MockPreAuthAdapter, session_type: str) -> str:
    """Создаёт сессию и возвращает pre_auth_id."""
    use_case = CreatePreAuthSessionUseCase(port)
    result = await use_case.execute(
        CreateSessionInput(type=session_type, ip="1.2.3.4", user_agent="UA")  # type: ignore[arg-type]
    )
    assert result.is_ok, result
    return result.value.pre_auth_id


async def _advance_registration(port: MockPreAuthAdapter, sid: str) -> None:
    """Доводит сессию регистрации до phone_verified."""
    step = StepPreAuthSessionUseCase(port)
    for target in ("email_verified", "phone", "phone_verified"):
        result = await step.execute(StepInput(pre_auth_id=sid, step=target))
        assert result.is_ok, result


def test_complete_registration_from_phone_verified() -> None:
    """Регистрация: завершение из phone_verified → status=completed."""
    port = MockPreAuthAdapter()

    async def scenario() -> None:
        sid = await _make_session(port, "registration")
        await _advance_registration(port, sid)
        complete = CompletePreAuthSessionUseCase(port)
        result = await complete.execute(sid)
        assert result.is_ok, result
        assert result.value.status == "completed"

    asyncio.run(scenario())


def test_complete_login_from_otp_pending() -> None:
    """Вход: завершение из otp_pending → status=completed."""
    port = MockPreAuthAdapter()

    async def scenario() -> None:
        sid = await _make_session(port, "login")
        complete = CompletePreAuthSessionUseCase(port)
        result = await complete.execute(sid)
        assert result.is_ok, result
        assert result.value.status == "completed"

    asyncio.run(scenario())


def test_complete_from_invalid_state() -> None:
    """Завершение из email (не завершаемый шаг) → Err(InvalidStep)."""
    port = MockPreAuthAdapter()

    async def scenario() -> None:
        sid = await _make_session(port, "registration")
        complete = CompletePreAuthSessionUseCase(port)
        result = await complete.execute(sid)
        assert result.is_err
        assert isinstance(result.error, InvalidStep)

    asyncio.run(scenario())


def test_complete_expired_session() -> None:
    """Истёкшая сессия → Err(PreAuthExpired)."""
    port = MockPreAuthAdapter()

    async def scenario() -> None:
        sid = await _make_session(port, "login")
        port.expire_now(sid)
        complete = CompletePreAuthSessionUseCase(port)
        result = await complete.execute(sid)
        assert result.is_err
        assert isinstance(result.error, PreAuthError)
        assert result.error.code == "pre_auth_expired"

    asyncio.run(scenario())
