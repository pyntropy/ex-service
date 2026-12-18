"""Use Case: завершение регистрации — профиль и пароль (1 файл = 1 действие).

Сценарий: извлечение pre_auth из cookie → проверка состояния → валидация
пароля → создание пользователя Keycloak → password grant (токены + sid) →
транзакция UoW (users + auth_sessions + outbox) → complete_session.
Компенсация при сбое БД: delete_user best-effort + fail_session.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import structlog
import uuid6
from app.core.result import Err, Ok, Result
from app.core.uow import UnitOfWork
from app.modules.authz.ports import KeycloakPort
from app.modules.identity.models import AuthSession, AuthSessionStatus, User, UserStatus
from app.modules.pre_auth.public_api import PreAuthPublicApiProtocol
from app.modules.registration.errors import (
    FlowExpired,
    InternalError,
    InvalidStep,
    ProviderUnavailableError,
    RegistrationError,
    WeakPasswordError,
)
from app.modules.registration.models import Outbox
from app.modules.registration.ports import KeycloakAdminPort
from app.modules.registration.schemas import (
    ProfileRequest,
    RegistrationProfileResponse,
    UserProfile,
)
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = structlog.get_logger()

SESSION_TTL = timedelta(hours=24)
"""Абсолютный лимит жизни auth-сессии (24 часа от created_at)."""


def _check_password_complexity(password: str) -> bool:
    """Проверяет complexity пароля: цифра + заглавная + строчная + спецсимвол.

    Спецсимвол — любой не-alnum символ (шире ASCII-таблицы:unicode-символы
    считаются спецсимволами; длина ≥ 12 и остальные категории обязательны).

    Args:
        password: пароль пользователя.

    Returns:
        True, если все четыре категории присутствуют; иначе False.
    """
    return (
        any(c.isdigit() for c in password)
        and any(c.isupper() for c in password)
        and any(c.islower() for c in password)
        and any(not c.isalnum() for c in password)
    )


@dataclass(frozen=True)
class CompleteRegistrationResult:
    """Результат завершения регистрации: ответ + refresh_token для cookie."""

    response: RegistrationProfileResponse
    refresh_token: str | None


class CompleteRegistrationUseCase:
    """Сценарий завершения регистрации: профиль и пароль."""

    def __init__(
        self,
        pre_auth: PreAuthPublicApiProtocol,
        keycloak_admin: KeycloakAdminPort,
        keycloak: KeycloakPort,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Сохраняет зависимости (инжект через конструктор, D-4).

        Args:
            pre_auth: публичный API модуля pre_auth (чтение/завершение сессии).
            keycloak_admin: порт Keycloak Admin API (создание/удаление пользователя).
            keycloak: порт IdP (password grant для выдачи токенов).
            session_factory: фабрика AsyncSession для UnitOfWork.
        """
        self._pre_auth = pre_auth
        self._keycloak_admin = keycloak_admin
        self._keycloak = keycloak
        self._session_factory = session_factory

    async def execute(
        self, input: ProfileRequest, pre_auth_id: str, device_info: dict
    ) -> Result[CompleteRegistrationResult, RegistrationError]:
        """Выполняет сценарий завершения регистрации.

        Args:
            input: ФИО и пароль пользователя.
            pre_auth_id: идентификатор pre_auth-сессии (из cookie).
            device_info: информация об устройстве (user_agent, ip_address).

        Returns:
            Ok(CompleteRegistrationResult) при успехе (профиль + токены +
            refresh_token); Err с доменной ошибкой при слабом пароле,
            истёкшей сессии и т.п.
        """
        # 1. Извлечение pre_auth из cookie (передан Router'ом).
        session_result = await self._pre_auth.get_session(pre_auth_id)
        if session_result.is_err:
            logger.warning("pre_auth_get_failed", pre_auth_id=pre_auth_id)
            return Err(FlowExpired())

        session = session_result.value

        # 2. Проверка состояния pre_auth.
        if session.status != "active":
            logger.warning("pre_auth_not_active", pre_auth_id=pre_auth_id, status=session.status)
            return Err(FlowExpired())

        if session.step != "phone_verified":
            logger.warning("pre_auth_invalid_step", pre_auth_id=pre_auth_id, step=session.step)
            return Err(InvalidStep())

        # 3. Валидация пароля: complexity (цифра + заглавная + строчная + спецсимвол)
        # и совпадение password == password_confirm. Формат (min_length=12) проверен
        # Pydantic; здесь — бизнес-правила. Провал → Err(WeakPasswordError) ДО
        # создания пользователя (fail-fast: Keycloak не тратим на невалидный пароль).
        if not _check_password_complexity(input.password):
            logger.info("registration_weak_password", pre_auth_id=pre_auth_id, reason="complexity")
            return Err(WeakPasswordError())
        if input.password != input.password_confirm:
            logger.info("registration_weak_password", pre_auth_id=pre_auth_id, reason="mismatch")
            return Err(WeakPasswordError())

        # ПДн из сессии (расшифрованы модулем pre_auth при чтении).
        email = session.email
        phone = session.phone
        if email is None or phone is None:
            logger.error("pre_auth_missing_pd", pre_auth_id=pre_auth_id)
            return Err(FlowExpired())

        # 4. Создание пользователя в Keycloak (admin API).
        try:
            keycloak_user_id = await self._keycloak_admin.create_user(
                email=email,
                first_name=input.first_name,
                last_name=input.last_name,
                middle_name=input.middle_name,
                phone=phone,
            )
            await self._keycloak_admin.set_password(keycloak_user_id, input.password)
        except Exception:
            logger.error("keycloak_admin_create_failed", pre_auth_id=pre_auth_id)
            return Err(ProviderUnavailableError())

        # 5. Получение токенов (password grant) — ДО транзакции БД: keycloak_sid
        # (claim sid из access_token) нужен для записи auth_sessions.
        auth_result = await self._keycloak.authenticate(email, input.password)
        if auth_result.is_err:
            logger.error("registration_auth_failed", pre_auth_id=pre_auth_id)
            return Err(ProviderUnavailableError())

        tokens = auth_result.value
        # sid из Keycloak — связь auth_sessions с IdP-сессией; fail-closed.
        if tokens.sid is None:
            logger.error("keycloak_sid_missing", pre_auth_id=pre_auth_id)
            return Err(ProviderUnavailableError())

        try:
            keycloak_sid = uuid.UUID(tokens.sid)
        except ValueError:
            logger.error("keycloak_sid_invalid", pre_auth_id=pre_auth_id)
            return Err(ProviderUnavailableError())

        # 6. Транзакция UoW: users + auth_sessions + outbox (атомарно).
        # Событие UserRegisteredEvent — только после commit (transactional outbox).
        try:
            async with UnitOfWork(self._session_factory) as uow:
                user_id = uuid6.uuid7()
                now = datetime.now(UTC)

                user_values = {
                    "id": user_id,
                    "keycloak_user_id": uuid.UUID(keycloak_user_id),
                    "email": email,
                    "phone": phone,
                    "last_name": input.last_name,
                    "first_name": input.first_name,
                    "middle_name": input.middle_name,
                    "status": UserStatus.PENDING_VERIFICATION,
                }
                await uow.session.execute(insert(User).values(**user_values))

                auth_session_values = {
                    "id": uuid6.uuid7(),
                    "user_id": user_id,
                    "keycloak_sid": keycloak_sid,
                    "device_info": device_info,
                    "status": AuthSessionStatus.ACTIVE,
                    "last_activity_at": now,
                    "expires_at": now + SESSION_TTL,
                }
                await uow.session.execute(insert(AuthSession).values(**auth_session_values))

                outbox_values = {
                    "id": uuid6.uuid7(),
                    "created_at": now,
                    "published_at": None,
                    "event_type": "UserRegisteredEvent",
                    "payload": {
                        "user_id": str(user_id),
                        "email": email,
                        "device_info": device_info,
                    },
                }
                await uow.session.execute(insert(Outbox).values(**outbox_values))

                await uow.commit()
        except Exception:
            # Компенсация: удаление пользователя Keycloak (best-effort).
            logger.error("registration_db_failed", pre_auth_id=pre_auth_id)
            await self._compensate(keycloak_user_id, pre_auth_id)
            return Err(InternalError())

        # 7. Обновление pre_auth (completed).
        complete_result = await self._pre_auth.complete_session(pre_auth_id)
        if complete_result.is_err:
            logger.warning("pre_auth_complete_failed", pre_auth_id=pre_auth_id)
            # Сессия не критична для ответа — пользователь уже создан.

        refresh_token = tokens.refresh_token

        logger.info("registration_completed", pre_auth_id=pre_auth_id, user_id=str(user_id))
        return Ok(
            CompleteRegistrationResult(
                response=RegistrationProfileResponse(
                    user=UserProfile(
                        id=str(user_id),
                        email=email,
                        phone=phone,
                        last_name=input.last_name,
                        first_name=input.first_name,
                        middle_name=input.middle_name,
                        status=UserStatus.PENDING_VERIFICATION.value,
                    ),
                    access_token=tokens.access_token,
                    expires_in=tokens.expires_in,
                ),
                refresh_token=refresh_token,
            )
        )

    async def _compensate(self, keycloak_user_id: str, pre_auth_id: str) -> None:
        """Компенсация при сбое БД: удаление пользователя Keycloak (best-effort).

        Args:
            keycloak_user_id: ID созданного пользователя в Keycloak.
            pre_auth_id: идентификатор pre_auth-сессии.
        """
        try:
            await self._keycloak_admin.delete_user(keycloak_user_id)
        except Exception:
            # Компенсация не сработала: помечаем сессию failed для ИБ-алерта.
            logger.critical(
                "registration_compensation_failed",
                pre_auth_id=pre_auth_id,
                keycloak_user_id=keycloak_user_id,
            )
            await self._pre_auth.fail_session(pre_auth_id)
