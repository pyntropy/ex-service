"""Unit-тесты PreAuthPublicApi: делегирование Use Case и Protocol (правило 6)."""

import asyncio

from app.core.registry import ModuleRegistry
from app.core.result import Err, Result
from app.modules.pre_auth.errors import InvalidStep, PreAuthError, PreAuthExpired
from app.modules.pre_auth.public_api import (
    PreAuthPublicApi,
    PreAuthPublicApiProtocol,
    create_pre_auth_public_api,
)
from app.modules.pre_auth.schemas import (
    CreateSessionInput,
    PreAuthSession,
    PreAuthStatus,
    StepInput,
)


class FakePort:
    """Fake-порт PreAuthPort: возвращает заданные результаты и пишет вызовы."""

    def __init__(self, session: PreAuthSession | None = None) -> None:
        """Сохраняет сессию, которую вернут create/get/complete."""
        self._session = session
        self.calls: list[str] = []

    async def create(self, input: CreateSessionInput) -> Result[PreAuthSession, PreAuthError]:
        """Создаёт фиктивную сессию."""
        self.calls.append("create")
        return Err(PreAuthExpired()) if self._session is None else _ok(self._session)

    async def get(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
        """Читает фиктивную сессию."""
        self.calls.append("get")
        if self._session is None or self._session.pre_auth_id != pre_auth_id:
            return Err(PreAuthExpired())
        return _ok(self._session)

    async def update_fields(
        self, pre_auth_id: str, fields: dict[str, str]
    ) -> Result[PreAuthSession, PreAuthError]:
        """Обновляет поля фиктивной сессии."""
        self.calls.append("update_fields")
        if self._session is None:
            return Err(PreAuthExpired())
        return _ok(self._session)

    async def update_fields_enc(
        self,
        pre_auth_id: str,
        encrypted: dict[str, str],
        plain: dict[str, str | None],
    ) -> Result[PreAuthSession, PreAuthError]:
        """Обновляет поля с ПДн фиктивной сессии."""
        self.calls.append("update_fields_enc")
        if self._session is None:
            return Err(PreAuthExpired())
        return _ok(self._session)

    async def complete(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
        """Помечает фиктивную сессию completed."""
        self.calls.append("complete")
        if self._session is None:
            return Err(PreAuthExpired())
        return _ok(self._session)

    async def fail(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
        """Помечает фиктивную сессию failed."""
        self.calls.append("fail")
        return Err(PreAuthExpired())

    async def close(self) -> None:
        """No-op."""


def _ok(value: PreAuthSession) -> Result[PreAuthSession, PreAuthError]:
    """Ok без прямого импорта (компилируется в unit-тестах)."""
    from app.core.result import Ok

    return Ok(value)


def _session(step: str = "email", status: PreAuthStatus = "active") -> PreAuthSession:
    """Фиктивная сессия для тестов."""
    return PreAuthSession(
        pre_auth_id="fixed-id",
        type="registration",
        step=step,
        status=status,
        ip="1.2.3.4",
        user_agent="UA",
        created_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
        email="user@example.com",
    )


def test_factory_returns_protocol_conformant() -> None:
    """create_pre_auth_public_api() возвращает экземпляр, соответствующий Protocol."""
    api = create_pre_auth_public_api(FakePort())
    assert isinstance(api, PreAuthPublicApiProtocol)
    assert isinstance(api, PreAuthPublicApi)


def test_registry_resolve_pre_auth() -> None:
    """Контракт регистрируется и разрешается через ModuleRegistry."""
    registry = ModuleRegistry()
    registry.register_contract(PreAuthPublicApiProtocol, create_pre_auth_public_api(FakePort()))
    resolved = registry.resolve(PreAuthPublicApiProtocol)
    assert isinstance(resolved, PreAuthPublicApiProtocol)


def test_create_session_returns_public_dto() -> None:
    """create_session: публичный DTO с pre_auth_id (для cookie)."""
    port = FakePort(session=_session())
    api = create_pre_auth_public_api(port)

    async def scenario() -> None:
        result = await api.create_session(
            CreateSessionInput(type="registration", ip="1.2.3.4", user_agent="UA")
        )
        assert result.is_ok
        assert result.value.pre_auth_id == "fixed-id"
        assert result.value.type == "registration"
        assert "create" in port.calls

    asyncio.run(scenario())


def test_get_session_expired() -> None:
    """get_session: истёкшая сессия → Err(PreAuthExpired)."""
    api = create_pre_auth_public_api(FakePort())

    async def scenario() -> None:
        result = await api.get_session("expired-id")
        assert result.is_err
        assert isinstance(result.error, PreAuthExpired)

    asyncio.run(scenario())


def test_step_session_invalid_step() -> None:
    """step_session: недопустимый переход → Err(InvalidStep)."""
    port = FakePort(session=_session(step="email"))
    api = create_pre_auth_public_api(port)

    async def scenario() -> None:
        result = await api.step_session(StepInput(pre_auth_id="fixed-id", step="phone"))
        assert result.is_err
        assert isinstance(result.error, InvalidStep)

    asyncio.run(scenario())


def test_step_session_valid() -> None:
    """step_session: валидный переход email→email_verified → Ok(None)."""
    port = FakePort(session=_session(step="email"))
    api = create_pre_auth_public_api(port)

    async def scenario() -> None:
        result = await api.step_session(
            StepInput(pre_auth_id="fixed-id", step="email_verified", email="user@example.com")
        )
        assert result.is_ok, result
        assert result.value is None

    asyncio.run(scenario())


def test_complete_session() -> None:
    """complete_session: валидное состояние → Ok(DTO, status=completed)."""
    port = FakePort(session=_session(step="phone_verified"))
    api = create_pre_auth_public_api(port)

    async def scenario() -> None:
        result = await api.complete_session("fixed-id")
        assert result.is_ok
        assert "complete" in port.calls

    asyncio.run(scenario())
