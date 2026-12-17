"""Публичный API модуля pre_auth: единственная точка входа для других модулей (правило 2).

Контракт PreAuthPublicApiProtocol регистрируется в ModuleRegistry через
create_pre_auth_public_api() в composition root (main.py): модуль не может
импортировать infrastructure с адаптерами, поэтому регистрация с инжектом
порта выполняется вне модуля (D-4).

Методы — обёртки над Use Cases: async, возвращают Result[T, DomainError],
не бросают исключений для ожидаемых ошибок (правило 5).
"""

from typing import Protocol, runtime_checkable

from app.core.result import Err, Ok, Result
from app.modules.pre_auth.errors import PreAuthError
from app.modules.pre_auth.ports import PreAuthPort
from app.modules.pre_auth.schemas import (
    CreateSessionInput,
    PreAuthSession,
    PreAuthSessionData,
    StepInput,
)
from app.modules.pre_auth.use_cases.complete_pre_auth_session import (
    CompletePreAuthSessionUseCase,
    FailPreAuthSessionUseCase,
)
from app.modules.pre_auth.use_cases.create_pre_auth_session import (
    CreatePreAuthSessionUseCase,
)
from app.modules.pre_auth.use_cases.get_pre_auth_session import GetPreAuthSessionUseCase
from app.modules.pre_auth.use_cases.step_pre_auth_session import StepPreAuthSessionUseCase


@runtime_checkable
class PreAuthPublicApiProtocol(Protocol):
    """Контракт публичного API модуля pre_auth."""

    async def create_session(
        self, input: CreateSessionInput
    ) -> Result[PreAuthSessionData, PreAuthError]:
        """Создаёт anonymous-сессию (registration/login).

        Args:
            input: тип сессии, IP, User-Agent, опционально login_hash/keycloak_sid.

        Returns:
            Ok(PreAuthSessionData) с идентификатором сессии (для cookie) либо
            Err с доменной ошибкой.
        """
        ...

    async def get_session(self, pre_auth_id: str) -> Result[PreAuthSessionData, PreAuthError]:
        """Читает сессию по идентификатору (с расшифрованными ПДн).

        Args:
            pre_auth_id: идентификатор сессии из cookie.

        Returns:
            Ok(PreAuthSessionData) либо Err(PreAuthExpired) если сессия истекла.
        """
        ...

    async def step_session(self, input: StepInput) -> Result[None, PreAuthError]:
        """Переводит сессию на следующий шаг state-машины.

        Args:
            input: pre_auth_id, новый шаг, опционально email/phone.

        Returns:
            Ok(None) при успехе; Err(InvalidStep) при недопустимом переходе;
            Err(PreAuthExpired) при истёкшей сессии.
        """
        ...

    async def complete_session(self, pre_auth_id: str) -> Result[PreAuthSessionData, PreAuthError]:
        """Завершает сессию (помечает completed).

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSessionData) с данными сессии либо Err с доменной ошибкой.
        """
        ...

    async def fail_session(self, pre_auth_id: str) -> Result[PreAuthSessionData, PreAuthError]:
        """Помечает сессию failed (компенсация сбоя внешнего процесса).

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSessionData) с данными сессии либо Err с доменной ошибкой.
        """
        ...


class PreAuthPublicApi:
    """Реализация PreAuthPublicApiProtocol: делегирует Use Cases."""

    def __init__(
        self,
        create_use_case: CreatePreAuthSessionUseCase,
        get_use_case: GetPreAuthSessionUseCase,
        step_use_case: StepPreAuthSessionUseCase,
        complete_use_case: CompletePreAuthSessionUseCase,
        fail_use_case: FailPreAuthSessionUseCase,
    ) -> None:
        """Сохраняет Use Cases (инжект через конструктор, D-4).

        Args:
            create_use_case: сценарий создания сессии.
            get_use_case: сценарий чтения сессии.
            step_use_case: сценарий обновления шага.
            complete_use_case: сценарий завершения сессии.
            fail_use_case: сценарий отказа сессии (компенсация сбоя).
        """
        self._create_use_case = create_use_case
        self._get_use_case = get_use_case
        self._step_use_case = step_use_case
        self._complete_use_case = complete_use_case
        self._fail_use_case = fail_use_case

    async def create_session(
        self, input: CreateSessionInput
    ) -> Result[PreAuthSessionData, PreAuthError]:
        """Создаёт сессию (делегирование Use Case).

        Args:
            input: тип сессии, IP, User-Agent, опционально login_hash/keycloak_sid.

        Returns:
            Ok(PreAuthSessionData) либо Err с доменной ошибкой.
        """
        result = await self._create_use_case.execute(input)
        if result.is_err:
            return Err(result.error)
        return Ok(_to_data(result.value))

    async def get_session(self, pre_auth_id: str) -> Result[PreAuthSessionData, PreAuthError]:
        """Читает сессию (делегирование Use Case).

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSessionData) либо Err(PreAuthExpired).
        """
        result = await self._get_use_case.execute(pre_auth_id)
        if result.is_err:
            return Err(result.error)
        return Ok(_to_data(result.value))

    async def step_session(self, input: StepInput) -> Result[None, PreAuthError]:
        """Обновляет шаг (делегирование Use Case).

        Args:
            input: pre_auth_id, новый шаг, опционально email/phone.

        Returns:
            Ok(None) либо Err с доменной ошибкой.
        """
        return await self._step_use_case.execute(input)

    async def complete_session(self, pre_auth_id: str) -> Result[PreAuthSessionData, PreAuthError]:
        """Завершает сессию (делегирование Use Case).

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSessionData) либо Err с доменной ошибкой.
        """
        result = await self._complete_use_case.execute(pre_auth_id)
        if result.is_err:
            return Err(result.error)
        return Ok(_to_data(result.value))

    async def fail_session(self, pre_auth_id: str) -> Result[PreAuthSessionData, PreAuthError]:
        """Помечает сессию failed (делегирование Use Case).

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSessionData) либо Err с доменной ошибкой.
        """
        result = await self._fail_use_case.execute(pre_auth_id)
        if result.is_err:
            return Err(result.error)
        return Ok(_to_data(result.value))


def _to_data(session: PreAuthSession) -> PreAuthSessionData:
    """Маппит внутреннюю сессию в публичный DTO."""
    return PreAuthSessionData(
        pre_auth_id=session.pre_auth_id,
        type=session.type,
        step=session.step,
        status=session.status,
        email=session.email,
        phone=session.phone,
        login_hash=session.login_hash,
        keycloak_sid=session.keycloak_sid,
    )


def create_pre_auth_public_api(port: PreAuthPort) -> PreAuthPublicApi:
    """Фабрика для composition root: собирает Use Cases с инжектом порта.

    Args:
        port: адаптер хранилища (ValkeyPreAuthAdapter или MockPreAuthAdapter).

    Returns:
        PreAuthPublicApi: готовый к регистрации в ModuleRegistry экземпляр.
    """
    return PreAuthPublicApi(
        CreatePreAuthSessionUseCase(port),
        GetPreAuthSessionUseCase(port),
        StepPreAuthSessionUseCase(port),
        CompletePreAuthSessionUseCase(port),
        FailPreAuthSessionUseCase(port),
    )
