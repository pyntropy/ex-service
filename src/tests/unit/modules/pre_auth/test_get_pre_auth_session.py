"""Unit-тесты GetPreAuthSessionUseCase (правило 13)."""

import asyncio
from typing import cast

from app.core.result import Err, Result
from app.infrastructure.pre_auth.mock_adapter import MockPreAuthAdapter
from app.modules.pre_auth.errors import PreAuthError
from app.modules.pre_auth.ports import PreAuthPort
from app.modules.pre_auth.schemas import (
    CreateSessionInput,
    PreAuthSession,
    StepInput,
)
from app.modules.pre_auth.use_cases.create_pre_auth_session import CreatePreAuthSessionUseCase
from app.modules.pre_auth.use_cases.get_pre_auth_session import GetPreAuthSessionUseCase
from app.modules.pre_auth.use_cases.step_pre_auth_session import StepPreAuthSessionUseCase


def test_get_session_with_decrypted_pii() -> None:
    """Чтение сессии: ПДн расшифрованы и доступны."""
    port = MockPreAuthAdapter()

    async def scenario() -> None:
        create = CreatePreAuthSessionUseCase(port)
        result = await create.execute(
            CreateSessionInput(type="registration", ip="1.2.3.4", user_agent="UA")
        )
        sid = result.value.pre_auth_id
        step = StepPreAuthSessionUseCase(port)
        await step.execute(StepInput(pre_auth_id=sid, step="email_verified", email="a@b.c"))
        get = GetPreAuthSessionUseCase(port)
        result = await get.execute(sid)
        assert result.is_ok
        assert result.value.email == "a@b.c"

    asyncio.run(scenario())


def test_get_missing_session() -> None:
    """Сессия не найдена → Err(PreAuthExpired)."""
    port = MockPreAuthAdapter()

    async def scenario() -> None:
        get = GetPreAuthSessionUseCase(port)
        result = await get.execute("nonexistent-id")
        assert result.is_err
        assert result.error.code == "pre_auth_expired"

    asyncio.run(scenario())


def test_get_expired_session() -> None:
    """Истёкшая сессия → Err(PreAuthExpired)."""
    port = MockPreAuthAdapter()

    async def scenario() -> None:
        create = CreatePreAuthSessionUseCase(port)
        result = await create.execute(
            CreateSessionInput(type="login", ip="1.2.3.4", user_agent="UA")
        )
        sid = result.value.pre_auth_id
        port.expire_now(sid)
        get = GetPreAuthSessionUseCase(port)
        result = await get.execute(sid)
        assert result.is_err
        assert result.error.code == "pre_auth_expired"

    asyncio.run(scenario())


def test_get_propagates_port_error() -> None:
    """Ошибка хранилища возвращается как Err."""

    class FailingPort:
        async def get(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
            return Err(PreAuthError())

    async def scenario() -> None:
        get = GetPreAuthSessionUseCase(cast(PreAuthPort, FailingPort()))
        result = await get.execute("some-id")
        assert result.is_err

    asyncio.run(scenario())
