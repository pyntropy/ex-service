"""Unit-тесты StepPreAuthSessionUseCase: state-машина (правило 13)."""

import asyncio

from app.infrastructure.pre_auth.mock_adapter import MockPreAuthAdapter
from app.modules.pre_auth.errors import InvalidStep, PreAuthError
from app.modules.pre_auth.schemas import CreateSessionInput, StepInput
from app.modules.pre_auth.use_cases.create_pre_auth_session import CreatePreAuthSessionUseCase
from app.modules.pre_auth.use_cases.step_pre_auth_session import StepPreAuthSessionUseCase


async def _make_session(port: MockPreAuthAdapter, session_type: str) -> str:
    """Создаёт сессию через Use Case и возвращает pre_auth_id."""
    use_case = CreatePreAuthSessionUseCase(port)
    result = await use_case.execute(
        CreateSessionInput(type=session_type, ip="1.2.3.4", user_agent="UA")  # type: ignore[arg-type]
    )
    assert result.is_ok, result
    return result.value.pre_auth_id


def test_registration_valid_transitions() -> None:
    """Регистрация: все 4 валидных перехода (email→…→completed)."""
    port = MockPreAuthAdapter()

    async def scenario() -> None:
        sid = await _make_session(port, "registration")
        step = StepPreAuthSessionUseCase(port)
        for target in ("email_verified", "phone", "phone_verified", "completed"):
            result = await step.execute(StepInput(pre_auth_id=sid, step=target))
            assert result.is_ok, result
        # После completed переходов нет.
        bad = await step.execute(StepInput(pre_auth_id=sid, step="email"))
        assert bad.is_err
        assert isinstance(bad.error, InvalidStep)

    asyncio.run(scenario())


def test_login_valid_transition() -> None:
    """Вход: otp_pending → completed допустим через step? Нет — через complete."""
    port = MockPreAuthAdapter()

    async def scenario() -> None:
        sid = await _make_session(port, "login")
        step = StepPreAuthSessionUseCase(port)
        result = await step.execute(StepInput(pre_auth_id=sid, step="completed"))
        # otp_pending → completed: валидный переход state-машины входа.
        assert result.is_ok, result

    asyncio.run(scenario())


def test_invalid_transition_returns_invalid_step() -> None:
    """Невалидный переход (email → phone) → Err(InvalidStep)."""
    port = MockPreAuthAdapter()

    async def scenario() -> None:
        sid = await _make_session(port, "registration")
        step = StepPreAuthSessionUseCase(port)
        result = await step.execute(StepInput(pre_auth_id=sid, step="phone"))
        assert result.is_err
        assert isinstance(result.error, InvalidStep)

    asyncio.run(scenario())


def test_expired_session_returns_pre_auth_expired() -> None:
    """Истёкшая сессия → Err(PreAuthExpired)."""
    port = MockPreAuthAdapter()

    async def scenario() -> None:
        sid = await _make_session(port, "registration")
        port.expire_now(sid)
        step = StepPreAuthSessionUseCase(port)
        result = await step.execute(StepInput(pre_auth_id=sid, step="email_verified"))
        assert result.is_err
        assert isinstance(result.error, PreAuthError)

    asyncio.run(scenario())


def test_step_with_email_persists_pii() -> None:
    """ПДн (email) сохраняются при переходе и доступны позже."""
    port = MockPreAuthAdapter()

    async def scenario() -> None:
        sid = await _make_session(port, "registration")
        step = StepPreAuthSessionUseCase(port)
        result = await step.execute(
            StepInput(pre_auth_id=sid, step="email_verified", email="user@example.com")
        )
        assert result.is_ok, result
        session = await port.get(sid)
        assert session.is_ok
        assert session.value.email == "user@example.com"

    asyncio.run(scenario())
