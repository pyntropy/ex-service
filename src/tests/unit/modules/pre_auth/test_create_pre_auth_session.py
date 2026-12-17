"""Unit-тесты CreatePreAuthSessionUseCase: FakePreAuthPort, без БД и HTTP (правило 13)."""

import asyncio
from typing import cast

from app.core.result import Err, Result
from app.infrastructure.pre_auth.mock_adapter import MockPreAuthAdapter
from app.modules.pre_auth.errors import PreAuthError
from app.modules.pre_auth.ports import PreAuthPort
from app.modules.pre_auth.schemas import CreateSessionInput, PreAuthSession
from app.modules.pre_auth.use_cases.create_pre_auth_session import CreatePreAuthSessionUseCase


class FakePreAuthPort:
    """Fake-порт: записывает create()-вызовы и возвращает заданный результат."""

    def __init__(self, result: Result[PreAuthSession, PreAuthError]) -> None:
        """Сохраняет результат, который вернёт create()."""
        self._result = result
        self.calls: list[CreateSessionInput] = []

    async def create(self, input: CreateSessionInput) -> Result[PreAuthSession, PreAuthError]:
        """Записывает вызов и возвращает заданный результат."""
        self.calls.append(input)
        return self._result


def test_create_registration_session() -> None:
    """Создание сессии регистрации: initial step=email, status=active."""
    port = MockPreAuthAdapter()

    async def scenario() -> None:
        use_case = CreatePreAuthSessionUseCase(port)
        result = await use_case.execute(
            CreateSessionInput(type="registration", ip="1.2.3.4", user_agent="UA/1.0")
        )
        assert result.is_ok
        assert result.value.type == "registration"
        assert result.value.step == "email"
        assert result.value.status == "active"

    asyncio.run(scenario())


def test_create_login_session() -> None:
    """Создание сессии входа: initial step=otp_pending, login_hash/keycloak_sid."""
    port = MockPreAuthAdapter()

    async def scenario() -> None:
        use_case = CreatePreAuthSessionUseCase(port)
        result = await use_case.execute(
            CreateSessionInput(
                type="login",
                ip="1.2.3.4",
                user_agent="UA/1.0",
                login_hash="hmac-hash",
                keycloak_sid="kc-sid",
            )
        )
        assert result.is_ok
        assert result.value.type == "login"
        assert result.value.step == "otp_pending"
        assert result.value.login_hash == "hmac-hash"
        assert result.value.keycloak_sid == "kc-sid"

    asyncio.run(scenario())


def test_create_propagates_port_error() -> None:
    """Ошибка хранилища (Valkey недоступен) возвращается как Err (правило 5)."""

    class FailingPort:
        """Fake-порт, возвращающий ошибку хранилища."""

        async def create(self, input: CreateSessionInput) -> Result[PreAuthSession, PreAuthError]:
            return Err(PreAuthError())

    async def scenario() -> None:
        use_case = CreatePreAuthSessionUseCase(cast(PreAuthPort, FailingPort()))
        result = await use_case.execute(
            CreateSessionInput(type="registration", ip="1.2.3.4", user_agent="UA")
        )
        assert result.is_err

    asyncio.run(scenario())
