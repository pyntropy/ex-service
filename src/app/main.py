"""Точка входа FastAPI-сервиса Ex-bank.

Сборка приложения: discover_modules()/discover_routers() (правило 11), wiring
контрактов модулей в composition root (D-4), глобальные exception handlers
(правило 5). Логирование: configure_logging в lifespan + RequestIdMiddleware
(LOG-01/02/03). Локальный запуск: `uv run uvicorn app.main:app` (из каталога src/).
"""

import importlib
import importlib.util
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import app.modules as modules_package
import structlog
import valkey.asyncio as valkey
from app.core.config import Settings, get_settings
from app.core.event_bus import EventBus
from app.core.logger import configure_logging
from app.core.middleware import IpBlockMiddleware, RequestIdMiddleware
from app.core.registry import module_registry
from app.infrastructure.keycloak.keycloak_adapter import KeycloakAdapter
from app.infrastructure.keycloak.mock_adapter import MockKeycloakAdapter
from app.infrastructure.keycloak.mock_admin_adapter import MockKeycloakAdminAdapter
from app.infrastructure.otp.mock_adapter import MockOtpAdapter
from app.infrastructure.otp.mock_email_adapter import MockEmailAdapter
from app.infrastructure.otp.mock_sms_adapter import MockSmsAdapter
from app.infrastructure.otp.smtp_email_adapter import SmtpEmailAdapter
from app.infrastructure.otp.valkey_adapter import ValkeyOtpAdapter
from app.infrastructure.pre_auth.mock_adapter import MockPreAuthAdapter
from app.infrastructure.pre_auth.valkey_adapter import ValkeyPreAuthAdapter
from app.infrastructure.rate_limit.mock_adapter import MockRateLimitAdapter
from app.infrastructure.rate_limit.valkey_adapter import ValkeyRateLimitAdapter
from app.modules.authz.ports import KeycloakPort
from app.modules.authz.public_api import AuthzPublicApiProtocol, create_authz_public_api
from app.modules.otp.ports import EmailPort, OtpPort
from app.modules.otp.public_api import OtpPublicApiProtocol, create_otp_public_api
from app.modules.pre_auth.public_api import PreAuthPublicApiProtocol, create_pre_auth_public_api
from app.modules.rate_limit.public_api import (
    RateLimitPublicApiProtocol,
    create_rate_limit_public_api,
)
from app.modules.registration.public_api import (
    RegistrationPublicApiProtocol,
    create_registration_public_api,
)
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

logger = structlog.get_logger()

MODULES_PACKAGE = "app.modules"
# Файлы модуля, импортируемые при обнаружении, если присутствуют (правило 11).
OPTIONAL_MODULE_FILES = ("public_api", "event_handlers")


def _create_session_factory(settings: Settings) -> async_sessionmaker[AsyncSession]:
    """Создаёт фабрику AsyncSession для UnitOfWork (registration profile).

    Args:
        settings: настройки приложения (ex_db_url).

    Returns:
        async_sessionmaker[AsyncSession]: фабрика сессий.
    """
    engine = create_async_engine(
        settings.ex_db_url.get_secret_value(),
        echo=False,
        pool_pre_ping=True,
    )
    return async_sessionmaker(engine, expire_on_commit=False)


def discover_modules() -> list[str]:
    """Сканирует app/modules/*: импортирует public_api.py/event_handlers.py модулей.

    Добавление модуля не требует правки main.py (правило 11). Контракты с
    зависимостями регистрируются отдельно в wire_contracts() (D-4): модуль не
    может импортировать infrastructure с адаптерами. app.modules — namespace-
    пакет, поэтому каталоги перебираются вручную (pkgutil его пути не перечисляет).

    Returns:
        list[str]: имена модулей-каталогов (для discover_routers).
    """
    names: list[str] = []
    seen: set[str] = set()
    for root in modules_package.__path__:
        root_path = Path(root)
        if not root_path.is_dir():
            continue
        for entry in sorted(root_path.iterdir()):
            name = entry.name
            if not entry.is_dir() or name.startswith((".", "_")) or name in seen:
                # Не каталог, служебный каталог (__pycache__ и т.п.) или уже обработан.
                continue
            seen.add(name)
            for suffix in OPTIONAL_MODULE_FILES:
                module_name = f"{MODULES_PACKAGE}.{name}.{suffix}"
                try:
                    if importlib.util.find_spec(module_name) is not None:
                        importlib.import_module(module_name)
                except ModuleNotFoundError:
                    # У модуля нет опционального файла — пропускаем (правило 11).
                    continue
            names.append(name)
    return names


def discover_routers(app: FastAPI, module_names: list[str]) -> None:
    """Подключает router.py каждого модуля (правило 11).

    Args:
        app: FastAPI-приложение.
        module_names: имена модулей из discover_modules().
    """
    for name in module_names:
        try:
            module = importlib.import_module(f"{MODULES_PACKAGE}.{name}.router")
            app.include_router(module.router)
        except ModuleNotFoundError:
            # У модуля нет router.py — пропускаем (правило 11).
            continue


def wire_contracts(
    settings: Settings,
) -> tuple[
    KeycloakAdapter | None,
    ValkeyPreAuthAdapter | None,
    ValkeyOtpAdapter | None,
    ValkeyRateLimitAdapter | None,
]:
    """Composition root: адаптеры по AUTH_PROVIDER и регистрация контрактов (D-4).

    Развилка по типу адаптера выполняется только здесь (правило 7).

    Args:
        settings: настройки приложения (auth_provider, KC_*, VALKEY_URL).

    Returns:
        tuple[KeycloakAdapter | None, ValkeyPreAuthAdapter | None,
        ValkeyOtpAdapter | None, ValkeyRateLimitAdapter | None]: (боевой
        Keycloak, боевой Valkey pre_auth, боевой Valkey OTP, боевой Valkey
        rate-limit) — ресурсы, подлежащие закрытию при остановке; mock-адаптеры
        возвращают None (без ресурсов).
    """
    http_closer: KeycloakAdapter | None = None
    keycloak: KeycloakPort
    if settings.auth_provider == "keycloak":
        http_closer = KeycloakAdapter(settings)
        keycloak = http_closer
    else:
        keycloak = MockKeycloakAdapter()
    module_registry.register_contract(AuthzPublicApiProtocol, create_authz_public_api(keycloak))

    # pre_auth: Valkey — единственный хранилище anonymous-сессий, mock только
    # в тестах (AUTH_PROVIDER=mock); Valkey-клиент закрывается при остановке.
    valkey_closer: ValkeyPreAuthAdapter | None = None
    if settings.auth_provider == "keycloak":
        pre_auth = ValkeyPreAuthAdapter(settings)
        valkey_closer = pre_auth
    else:
        pre_auth = MockPreAuthAdapter()
    module_registry.register_contract(
        PreAuthPublicApiProtocol, create_pre_auth_public_api(pre_auth)
    )

    # otp: хранилище и SMS-шлюз. Valkey-адаптер закрывается при остановке;
    # mock-адаптеры (AUTH_PROVIDER=mock) ресурсов не имеют.
    otp_valkey_closer: ValkeyOtpAdapter | None = None
    if settings.auth_provider == "keycloak":
        otp_client = valkey.Valkey.from_url(
            settings.valkey_url.get_secret_value(),
            decode_responses=True,
        )
        otp_port: OtpPort = ValkeyOtpAdapter(otp_client)
        otp_valkey_closer = otp_port
    else:
        otp_port = MockOtpAdapter()
    # Email-порт: выбор по EMAIL_PROVIDER (правило 7: развилка только здесь).
    # mock — лог кода в Loki (дефолт); smtp — боевая отправка через SMTP.
    email_port: EmailPort
    if settings.email_provider == "smtp":
        email_port = SmtpEmailAdapter(settings)
    else:
        email_port = MockEmailAdapter()
    module_registry.register_contract(
        OtpPublicApiProtocol, create_otp_public_api(otp_port, MockSmsAdapter(), email_port)
    )

    # rate_limit: Valkey — единственное хранилище счётчиков (A8); mock только
    # в тестах. Valkey-клиент закрывается при остановке.
    rate_limit_valkey_closer: ValkeyRateLimitAdapter | None = None
    if settings.auth_provider == "keycloak":
        rate_limit_client = valkey.Valkey.from_url(
            settings.valkey_url.get_secret_value(),
            decode_responses=True,
        )
        rate_limit_port = ValkeyRateLimitAdapter(rate_limit_client)
        rate_limit_valkey_closer = rate_limit_port
    else:
        rate_limit_port = MockRateLimitAdapter()
    module_registry.register_contract(
        RateLimitPublicApiProtocol, create_rate_limit_public_api(rate_limit_port)
    )

    # registration: использует rate_limit, pre_auth, otp и Keycloak Admin API.
    # KeycloakAdminPort — mock (email всегда свободен) для MVP; боевой адаптер —
    # отдельный change при деплое.
    keycloak_admin = MockKeycloakAdminAdapter()
    session_factory = _create_session_factory(settings)
    module_registry.register_contract(
        RegistrationPublicApiProtocol,
        create_registration_public_api(
            module_registry.resolve(RateLimitPublicApiProtocol),
            keycloak_admin,
            module_registry.resolve(PreAuthPublicApiProtocol),
            module_registry.resolve(OtpPublicApiProtocol),
            keycloak,
            session_factory,
            settings.rate_limit_hmac_key.get_secret_value()
            if settings.rate_limit_hmac_key
            else None,
        ),
    )

    logger.info("contracts_wired", auth_provider=settings.auth_provider)
    return http_closer, valkey_closer, otp_valkey_closer, rate_limit_valkey_closer


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Жизненный цикл: конфиг (fail-fast), логирование, discovery и wiring модулей.

    Аргументы:
        app: экземпляр FastAPI.

    Yields:
        AsyncIterator[None]: управление после инициализации; при остановке
        закрывает ресурсы адаптеров.
    """
    settings = get_settings()
    configure_logging(settings)
    logger.info("app_startup", env=settings.app_env, log_format=settings.log_format)

    discover_routers(app, discover_modules())
    (
        http_closer,
        valkey_closer,
        otp_valkey_closer,
        rate_limit_valkey_closer,
    ) = wire_contracts(settings)
    try:
        yield
    finally:
        if http_closer is not None:
            await http_closer.aclose()
        if valkey_closer is not None:
            await valkey_closer.close()
        if otp_valkey_closer is not None:
            await otp_valkey_closer.close()
        if rate_limit_valkey_closer is not None:
            await rate_limit_valkey_closer.close()

    logger.info("app_shutdown")


app = FastAPI(
    title="Ex-bank service",
    description="Backend личного кабинета Ex-bank (документооборот по продуктам банка).",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(RequestIdMiddleware)
app.add_middleware(IpBlockMiddleware)

# Единая шина доменных событий приложения (для подписчиков, в т.ч. outbox-воркера).
app.state.event_bus = EventBus()


@app.get("/api/v1/health", tags=["system"])
async def health(request: Request) -> dict[str, str]:
    """Пробный эндпоинт живости сервиса.

    Логируется только при HEALTH_CHECK=true (по умолчанию false — опросы
    живости не засоряют логи).

    Аргументы:
        request: входящий запрос (для логирования request_id).

    Возвращает:
        dict: {"status": "ok"} — сервис жив.
    """
    if get_settings().health_check:
        logger.info("health_check", path=str(request.url.path))
    return {"status": "ok"}


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Непредвиденные ошибки → 500 без утечки внутренностей (правило 5).

    Детали уходят в серверный лог (с request_id); клиент получает только код
    и общий message.

    Аргументы:
        request: входящий запрос.
        exc: непредвиденное исключение.

    Возвращает:
        JSONResponse: 500 {"error": {"code", "message"}}.
    """
    logger.error("unhandled_exception", path=request.url.path, exc_info=exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error": {"code": "internal_error", "message": "Внутренняя ошибка сервиса"}},
    )
