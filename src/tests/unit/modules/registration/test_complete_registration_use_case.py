"""Unit-тесты CompleteRegistrationUseCase: Fake-порты, без БД и без HTTP (правило 13)."""

import asyncio
import uuid

from app.core.result import Err, Ok, Result
from app.modules.authz.errors import AuthzError
from app.modules.authz.ports import KeycloakTokens
from app.modules.pre_auth.errors import PreAuthError, PreAuthExpired
from app.modules.pre_auth.schemas import PreAuthSessionData
from app.modules.registration.errors import (
    FlowExpired,
    InternalError,
    InvalidStep,
    ProviderUnavailableError,
    WeakPasswordError,
)
from app.modules.registration.schemas import ProfileRequest, RegistrationProfileResponse
from app.modules.registration.use_cases.complete_registration import (
    CompleteRegistrationResult,
    CompleteRegistrationUseCase,
)


class FakePreAuthApi:
    """Fake-порт pre_auth: возвращает заданные результаты get_session/complete/fail."""

    def __init__(
        self,
        get_result: Result[PreAuthSessionData, PreAuthError],
        complete_result: Result[PreAuthSessionData, PreAuthError] | None = None,
        fail_result: Result[PreAuthSessionData, PreAuthError] | None = None,
    ) -> None:
        self._get_result = get_result
        self._complete_result = complete_result
        self._fail_result = fail_result
        self.get_calls: list[str] = []
        self.complete_calls: list[str] = []
        self.fail_calls: list[str] = []

    async def get_session(self, pre_auth_id: str) -> Result[PreAuthSessionData, PreAuthError]:
        self.get_calls.append(pre_auth_id)
        return self._get_result

    async def complete_session(self, pre_auth_id: str) -> Result[PreAuthSessionData, PreAuthError]:
        self.complete_calls.append(pre_auth_id)
        if self._complete_result is not None:
            return self._complete_result
        return Ok(
            self._get_result.value
            if self._get_result.is_ok
            else PreAuthSessionData(
                pre_auth_id=pre_auth_id,
                type="registration",
                step="completed",
                status="completed",
            )
        )

    async def fail_session(self, pre_auth_id: str) -> Result[PreAuthSessionData, PreAuthError]:
        self.fail_calls.append(pre_auth_id)
        if self._fail_result is not None:
            return self._fail_result
        return Ok(
            PreAuthSessionData(
                pre_auth_id=pre_auth_id,
                type="registration",
                step="phone_verified",
                status="failed",
            )
        )

    async def create_session(self, input: object) -> Result[PreAuthSessionData, PreAuthError]:  # type: ignore[override]
        return Err(PreAuthError())

    async def step_session(self, input: object) -> Result[None, PreAuthError]:  # type: ignore[override]
        return Err(PreAuthError())


class FakeKeycloakAdminPort:
    """Fake-порт KeycloakAdminPort: create_user/set_password/delete_user."""

    def __init__(
        self,
        create_result: str | Exception = "12345678-1234-5678-1234-567812345678",
        set_password_raises: Exception | None = None,
        delete_user_raises: Exception | None = None,
    ) -> None:
        self._create_result = create_result
        self._set_password_raises = set_password_raises
        self._delete_user_raises = delete_user_raises
        self.create_calls: list[dict] = []
        self.set_password_calls: list[tuple[str, str]] = []
        self.delete_calls: list[str] = []

    async def find_user_by_email(self, email: str) -> str | None:
        return None

    async def find_user_by_phone(self, phone: str) -> str | None:
        return None

    async def create_user(
        self,
        email: str,
        first_name: str,
        last_name: str,
        middle_name: str | None = None,
        phone: str | None = None,
    ) -> str:
        self.create_calls.append(
            {
                "email": email,
                "first_name": first_name,
                "last_name": last_name,
                "middle_name": middle_name,
                "phone": phone,
            }
        )
        if isinstance(self._create_result, Exception):
            raise self._create_result
        return self._create_result

    async def set_password(self, user_id: str, password: str) -> None:
        self.set_password_calls.append((user_id, password))
        if self._set_password_raises is not None:
            raise self._set_password_raises

    async def delete_user(self, user_id: str) -> None:
        self.delete_calls.append(user_id)
        if self._delete_user_raises is not None:
            raise self._delete_user_raises


class FakeKeycloakPort:
    """Fake-порт KeycloakPort: authenticate (password grant)."""

    def __init__(self, result: Result[KeycloakTokens, AuthzError]) -> None:
        self._result = result
        self.calls: list[tuple[str, str]] = []

    async def authenticate(self, login: str, password: str) -> Result[KeycloakTokens, AuthzError]:
        self.calls.append((login, password))
        return self._result


class FakeUnitOfWork:
    """Fake UoW: фиксирует commit/rollback и события."""

    def __init__(self, commit_raises: Exception | None = None) -> None:
        self._commit_raises = commit_raises
        self.committed = False
        self.rolled_back = False
        self.added_events: list[object] = []
        self.session = FakeSession()

    async def commit(self) -> None:
        self.committed = True
        if self._commit_raises is not None:
            raise self._commit_raises

    async def rollback(self) -> None:
        self.rolled_back = True

    def add_event(self, event: object) -> None:
        self.added_events.append(event)


class FakeSession:
    """Fake AsyncSession: записывает execute-вызовы."""

    def __init__(self) -> None:
        self.executes: list[object] = []

    async def execute(self, stmt: object) -> object:
        self.executes.append(stmt)
        return None


class FakeSessionFactory:
    """Fake session_factory: возвращает FakeUnitOfWork."""

    def __init__(self, uow: FakeUnitOfWork) -> None:
        self._uow = uow

    def __call__(self) -> FakeUnitOfWork:
        return self._uow


class _FakeUnitOfWorkContext:
    """Fake асинхронный контекст UoW: __aenter__ возвращает FakeUnitOfWork."""

    def __init__(self, uow: FakeUnitOfWork) -> None:
        self._uow = uow

    async def __aenter__(self) -> FakeUnitOfWork:
        return self._uow

    async def __aexit__(self, *args: object) -> None:
        pass


MOCK_TOKENS = KeycloakTokens(
    access_token="mock-access-token",
    token_type="Bearer",
    expires_in=300,
    refresh_token="mock-refresh-token",
    sid="11111111-1111-1111-1111-111111111111",
)


def _active_session(step: str = "phone_verified") -> PreAuthSessionData:
    """Активная сессия registration на шаге step."""
    return PreAuthSessionData(
        pre_auth_id="test-uuid",
        type="registration",
        step=step,
        status="active",
        email="user@company.ru",
        phone="+79991234567",
    )


def _request(password: str = "Str0ngP@ssw0rd!", confirm: str | None = None) -> ProfileRequest:
    """ProfileRequest с валидными данными."""
    return ProfileRequest(
        last_name="Иванов",
        first_name="Иван",
        middle_name="Иванович",
        password=password,
        password_confirm=confirm if confirm is not None else password,
    )


def _use_case(
    pre_auth: FakePreAuthApi,
    keycloak_admin: FakeKeycloakAdminPort,
    keycloak: FakeKeycloakPort,
    uow: FakeUnitOfWork,
) -> CompleteRegistrationUseCase:
    """Собирает Use Case с fake-зависимостями."""
    return CompleteRegistrationUseCase(pre_auth, keycloak_admin, keycloak, FakeSessionFactory(uow))


def test_complete_registration_success(monkeypatch) -> None:
    """Успех: все шаги пройдены → Ok(CompleteRegistrationResult) с профилем и токенами."""
    import app.modules.registration.use_cases.complete_registration as mod

    uow = FakeUnitOfWork()
    pre_auth = FakePreAuthApi(Ok(_active_session()))
    keycloak_admin = FakeKeycloakAdminPort()
    keycloak = FakeKeycloakPort(Ok(MOCK_TOKENS))

    # Мокаем UnitOfWork и insert (БД не нужна в unit-тестах).
    monkeypatch.setattr(mod, "UnitOfWork", lambda sf: _FakeUnitOfWorkContext(uow))
    monkeypatch.setattr(mod, "insert", lambda table: _FakeInsert())

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(
        use_case.execute(_request(), "test-uuid", {"user_agent": "test", "ip_address": "1.2.3.4"})
    )

    assert result.is_ok
    outcome = result.value
    assert isinstance(outcome, CompleteRegistrationResult)
    assert isinstance(outcome.response, RegistrationProfileResponse)
    assert outcome.response.user.email == "user@company.ru"
    assert outcome.response.user.phone == "+79991234567"
    assert outcome.response.user.last_name == "Иванов"
    assert outcome.response.user.first_name == "Иван"
    assert outcome.response.user.middle_name == "Иванович"
    assert outcome.response.user.status == "pending_verification"
    assert outcome.response.access_token == MOCK_TOKENS.access_token
    assert outcome.response.expires_in == 300
    assert outcome.refresh_token == MOCK_TOKENS.refresh_token
    # Вызовы портов.
    assert len(pre_auth.get_calls) == 1
    assert len(keycloak_admin.create_calls) == 1
    assert len(keycloak_admin.set_password_calls) == 1
    assert len(pre_auth.complete_calls) == 1
    assert len(keycloak.calls) == 1
    # keycloak_sid = claim sid из access_token (не генерируется приложением).
    # FakeSession.executes хранит values()-словари; auth_sessions — 2-й insert.
    auth_session_values = uow.session.executes[1]
    assert auth_session_values["keycloak_sid"] == uuid.UUID(MOCK_TOKENS.sid)
    # UoW закоммичен.
    assert uow.committed


def test_complete_registration_sid_missing(monkeypatch) -> None:
    """sid отсутствует в токенах: Err(ProviderUnavailableError) (fail-closed), БД не пишется."""
    import app.modules.registration.use_cases.complete_registration as mod

    uow = FakeUnitOfWork()
    pre_auth = FakePreAuthApi(Ok(_active_session()))
    keycloak_admin = FakeKeycloakAdminPort()
    tokens_no_sid = KeycloakTokens(
        access_token="mock-access-token",
        token_type="Bearer",
        expires_in=300,
        refresh_token="mock-refresh-token",
        sid=None,
    )
    keycloak = FakeKeycloakPort(Ok(tokens_no_sid))

    monkeypatch.setattr(mod, "UnitOfWork", lambda sf: _FakeUnitOfWorkContext(uow))
    monkeypatch.setattr(mod, "insert", lambda table: _FakeInsert())

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(use_case.execute(_request(), "test-uuid", {}))

    assert result.is_err
    assert isinstance(result.error, ProviderUnavailableError)
    # БД не записана (sid отсутствует — fail-closed до транзакции).
    assert not uow.committed


def test_complete_registration_sid_invalid(monkeypatch) -> None:
    """sid не является UUID: Err(ProviderUnavailableError) (fail-closed)."""
    import app.modules.registration.use_cases.complete_registration as mod

    uow = FakeUnitOfWork()
    pre_auth = FakePreAuthApi(Ok(_active_session()))
    keycloak_admin = FakeKeycloakAdminPort()
    tokens_bad_sid = KeycloakTokens(
        access_token="mock-access-token",
        token_type="Bearer",
        expires_in=300,
        refresh_token="mock-refresh-token",
        sid="not-a-uuid",
    )
    keycloak = FakeKeycloakPort(Ok(tokens_bad_sid))

    monkeypatch.setattr(mod, "UnitOfWork", lambda sf: _FakeUnitOfWorkContext(uow))
    monkeypatch.setattr(mod, "insert", lambda table: _FakeInsert())

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(use_case.execute(_request(), "test-uuid", {}))

    assert result.is_err
    assert isinstance(result.error, ProviderUnavailableError)
    assert not uow.committed


class _FakeInsert:
    """Fake insert(): принимает values() без БД."""

    def values(self, **kwargs: object) -> object:
        return kwargs


def test_complete_registration_pre_auth_expired() -> None:
    """Pre_auth истёк: Err(FlowExpired) до создания пользователя."""
    pre_auth = FakePreAuthApi(Err(PreAuthExpired()))
    keycloak_admin = FakeKeycloakAdminPort()
    keycloak = FakeKeycloakPort(Ok(MOCK_TOKENS))
    uow = FakeUnitOfWork()

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(use_case.execute(_request(), "test-uuid", {}))

    assert result.is_err
    assert isinstance(result.error, FlowExpired)
    assert len(keycloak_admin.create_calls) == 0
    assert len(keycloak.calls) == 0


def test_complete_registration_pre_auth_not_active() -> None:
    """Pre_auth status != active: Err(FlowExpired)."""
    session = PreAuthSessionData(
        pre_auth_id="test-uuid",
        type="registration",
        step="phone_verified",
        status="completed",
        email="user@company.ru",
        phone="+79991234567",
    )
    pre_auth = FakePreAuthApi(Ok(session))
    keycloak_admin = FakeKeycloakAdminPort()
    keycloak = FakeKeycloakPort(Ok(MOCK_TOKENS))
    uow = FakeUnitOfWork()

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(use_case.execute(_request(), "test-uuid", {}))

    assert result.is_err
    assert isinstance(result.error, FlowExpired)


def test_complete_registration_invalid_step() -> None:
    """Pre_auth step != phone_verified: Err(InvalidStep)."""
    pre_auth = FakePreAuthApi(Ok(_active_session(step="email_verified")))
    keycloak_admin = FakeKeycloakAdminPort()
    keycloak = FakeKeycloakPort(Ok(MOCK_TOKENS))
    uow = FakeUnitOfWork()

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(use_case.execute(_request(), "test-uuid", {}))

    assert result.is_err
    assert isinstance(result.error, InvalidStep)
    assert len(keycloak_admin.create_calls) == 0


def test_complete_registration_weak_password() -> None:
    """Пароли не совпадают: Err(WeakPasswordError) до создания пользователя."""
    pre_auth = FakePreAuthApi(Ok(_active_session()))
    keycloak_admin = FakeKeycloakAdminPort()
    keycloak = FakeKeycloakPort(Ok(MOCK_TOKENS))
    uow = FakeUnitOfWork()

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(
        use_case.execute(
            _request(password="Str0ngP@ssw0rd!", confirm="OtherP@ssw0rd!"), "test-uuid", {}
        )
    )

    assert result.is_err
    assert isinstance(result.error, WeakPasswordError)
    assert len(keycloak_admin.create_calls) == 0


def test_complete_registration_weak_password_no_digit() -> None:
    """Пароль без цифры: Err(WeakPasswordError) (complexity)."""
    pre_auth = FakePreAuthApi(Ok(_active_session()))
    keycloak_admin = FakeKeycloakAdminPort()
    keycloak = FakeKeycloakPort(Ok(MOCK_TOKENS))
    uow = FakeUnitOfWork()

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(
        use_case.execute(
            _request(password="Str0ngPassw0rd"),
            "test-uuid",
            {},  # нет цифры
        )
    )

    assert result.is_err
    assert isinstance(result.error, WeakPasswordError)
    assert len(keycloak_admin.create_calls) == 0  # пользователь не создан


def test_complete_registration_weak_password_no_upper() -> None:
    """Пароль без заглавной буквы: Err(WeakPasswordError) (complexity)."""
    pre_auth = FakePreAuthApi(Ok(_active_session()))
    keycloak_admin = FakeKeycloakAdminPort()
    keycloak = FakeKeycloakPort(Ok(MOCK_TOKENS))
    uow = FakeUnitOfWork()

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(
        use_case.execute(
            _request(password="str0ngp@ssw0rd"),
            "test-uuid",
            {},  # нет заглавной
        )
    )

    assert result.is_err
    assert isinstance(result.error, WeakPasswordError)
    assert len(keycloak_admin.create_calls) == 0


def test_complete_registration_weak_password_no_lower() -> None:
    """Пароль без строчной буквы: Err(WeakPasswordError) (complexity)."""
    pre_auth = FakePreAuthApi(Ok(_active_session()))
    keycloak_admin = FakeKeycloakAdminPort()
    keycloak = FakeKeycloakPort(Ok(MOCK_TOKENS))
    uow = FakeUnitOfWork()

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(
        use_case.execute(
            _request(password="STR0NGP@SSW0RD"),
            "test-uuid",
            {},  # нет строчной
        )
    )

    assert result.is_err
    assert isinstance(result.error, WeakPasswordError)
    assert len(keycloak_admin.create_calls) == 0


def test_complete_registration_weak_password_no_special() -> None:
    """Пароль без спецсимвола: Err(WeakPasswordError) (complexity)."""
    pre_auth = FakePreAuthApi(Ok(_active_session()))
    keycloak_admin = FakeKeycloakAdminPort()
    keycloak = FakeKeycloakPort(Ok(MOCK_TOKENS))
    uow = FakeUnitOfWork()

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(
        use_case.execute(
            _request(password="Str0ngPassw0rd"),
            "test-uuid",
            {},  # нет спецсимвола
        )
    )

    assert result.is_err
    assert isinstance(result.error, WeakPasswordError)
    assert len(keycloak_admin.create_calls) == 0


def test_complete_registration_keycloak_failed() -> None:
    """Keycloak admin API недоступен: Err(ProviderUnavailableError)."""
    pre_auth = FakePreAuthApi(Ok(_active_session()))
    keycloak_admin = FakeKeycloakAdminPort(create_result=RuntimeError("keycloak down"))
    keycloak = FakeKeycloakPort(Ok(MOCK_TOKENS))
    uow = FakeUnitOfWork()

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(use_case.execute(_request(), "test-uuid", {}))

    assert result.is_err
    assert isinstance(result.error, ProviderUnavailableError)
    assert uow.committed is False


def test_complete_registration_db_failed_compensation_ok(monkeypatch) -> None:
    """БД упала после Keycloak: компенсация delete_user → Err(InternalError)."""
    import app.modules.registration.use_cases.complete_registration as mod

    uow = FakeUnitOfWork(commit_raises=RuntimeError("db down"))
    pre_auth = FakePreAuthApi(Ok(_active_session()))
    keycloak_admin = FakeKeycloakAdminPort()
    keycloak = FakeKeycloakPort(Ok(MOCK_TOKENS))

    monkeypatch.setattr(mod, "UnitOfWork", lambda sf: _FakeUnitOfWorkContext(uow))
    monkeypatch.setattr(mod, "insert", lambda table: _FakeInsert())

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(use_case.execute(_request(), "test-uuid", {}))

    assert result.is_err
    assert isinstance(result.error, InternalError)
    # Компенсация: пользователь Keycloak удалён.
    assert len(keycloak_admin.delete_calls) == 1
    # fail_session НЕ вызван (компенсация сработала).
    assert len(pre_auth.fail_calls) == 0


def test_complete_registration_db_failed_compensation_failed(monkeypatch) -> None:
    """БД упала + компенсация упала: fail_session вызван → Err(InternalError)."""
    import app.modules.registration.use_cases.complete_registration as mod

    uow = FakeUnitOfWork(commit_raises=RuntimeError("db down"))
    pre_auth = FakePreAuthApi(Ok(_active_session()))
    keycloak_admin = FakeKeycloakAdminPort(delete_user_raises=RuntimeError("delete failed"))
    keycloak = FakeKeycloakPort(Ok(MOCK_TOKENS))

    monkeypatch.setattr(mod, "UnitOfWork", lambda sf: _FakeUnitOfWorkContext(uow))
    monkeypatch.setattr(mod, "insert", lambda table: _FakeInsert())

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(use_case.execute(_request(), "test-uuid", {}))

    assert result.is_err
    assert isinstance(result.error, InternalError)
    # Компенсация пыталась удалить, но упала → fail_session вызван.
    assert len(keycloak_admin.delete_calls) == 1
    assert len(pre_auth.fail_calls) == 1


def test_complete_registration_auth_failed(monkeypatch) -> None:
    """Password grant упал: Err(ProviderUnavailableError) до транзакции БД.

    Новый порядок: password grant выполняется ДО UoW (sid нужен для записи
    auth_sessions), поэтому при Err БД не пишется (uow не коммитится).
    """
    import app.modules.registration.use_cases.complete_registration as mod
    from app.modules.authz.errors import InvalidCredentials

    uow = FakeUnitOfWork()
    pre_auth = FakePreAuthApi(Ok(_active_session()))
    keycloak_admin = FakeKeycloakAdminPort()
    keycloak = FakeKeycloakPort(Err(InvalidCredentials()))

    monkeypatch.setattr(mod, "UnitOfWork", lambda sf: _FakeUnitOfWorkContext(uow))
    monkeypatch.setattr(mod, "insert", lambda table: _FakeInsert())

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(use_case.execute(_request(), "test-uuid", {}))

    assert result.is_err
    assert isinstance(result.error, ProviderUnavailableError)
    # БД не записана (password grant упал до транзакции).
    assert not uow.committed


def test_complete_registration_missing_pd() -> None:
    """ПДн отсутствуют в сессии: Err(FlowExpired) (повреждённая сессия)."""
    session = PreAuthSessionData(
        pre_auth_id="test-uuid",
        type="registration",
        step="phone_verified",
        status="active",
        email=None,
        phone=None,
    )
    pre_auth = FakePreAuthApi(Ok(session))
    keycloak_admin = FakeKeycloakAdminPort()
    keycloak = FakeKeycloakPort(Ok(MOCK_TOKENS))
    uow = FakeUnitOfWork()

    use_case = _use_case(pre_auth, keycloak_admin, keycloak, uow)
    result = asyncio.run(use_case.execute(_request(), "test-uuid", {}))

    assert result.is_err
    assert isinstance(result.error, FlowExpired)
    assert len(keycloak_admin.create_calls) == 0
