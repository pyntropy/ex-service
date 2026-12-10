"""Логирование ex-service: structlog, request-id, маскирование ПДн (LOG-01/02/03).

Цепочка processors — явный список в одном месте (configure_logging):
merge_contextvars → add_log_level → TimeStamper → mask_sensitive →
format_exc_info → рендерер. Процессор маскирования стоит до рендерера,
чтобы рендер видел только замаскированные значения (AGENTS.md §12).

RequestIdMiddleware (pure-ASGI): заголовок X-Request-ID клиента или UUID →
contextvar → каждый лог содержит request_id; заголовок возвращается в ответ.
"""

import logging
import re
import sys
import time
import uuid
from collections.abc import Mapping, MutableMapping, Sequence
from pathlib import Path
from typing import Any

import structlog
from app.core.config import Settings
from starlette.types import ASGIApp, Receive, Scope, Send

# --- Маскирование: статические списки полей (D-03, D-04) ---

# Allowlist ПДн — поля, заменяемые на "***" (D-03).
PII_FIELDS: frozenset[str] = frozenset(
    {
        "fio",
        "full_name",
        "passport",
        "passport_serial",
        "passport_number",
        "account",
        "account_number",
        "inn",
        "ogrnip",
        "kpp",
        "phone",
        "email",
        "birth_date",
        "snils",
    }
)

# Denylist секретов — значения заменяются на "***", поле не удаляется (D-04).
SECRET_FIELDS: frozenset[str] = frozenset(
    {"password", "secret", "token", "api_key", "dsn", "authorization"}
)

# Служебные ключи не маскируются по имени (их значения — UUID/ISO/структура).
SERVICE_KEYS: frozenset[str] = frozenset(
    {"request_id", "level", "timestamp", "event", "logger", "filename", "lineno", "exc_info"}
)

# --- Regex-fallback: ПДн в свободном тексте (D-05) ---
# Порядок от длинных к коротким: 20-значный счёт не съедался 10-значным ИНН.

PII_PATTERNS: tuple[re.Pattern[str], ...] = (
    # Счета/карты: 16–20 цифр.
    re.compile(r"\b\d{16,20}\b"),
    # Паспорт: 4 цифры + 6 цифр (серия/номер).
    re.compile(r"\b\d{4}\s?\d{6}\b"),
    # СНИЛС: 3-3-3 2.
    re.compile(r"\b\d{3}-\d{3}-\d{3}\s\d{2}\b"),
    # Российский телефон: +7/8 с разделителями.
    re.compile(r"(?:\+7|8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}"),
    # ИНН: 10 или 12 цифр.
    re.compile(r"\b(?:\d{10}|\d{12})\b"),
)

# Значение маскирования (per D-03/D-04).
MASK = "***"


def _mask_value(value: Any) -> Any:
    """Маскирует значение поля по имени или regex-fallback по строке.

    Аргументы:
        value: значение поля event_dict (может быть dict/list/str/прочим).

    Возвращает:
        "***" для ПДн/секретов по имени; строка с заменёнными ПДн-паттернами;
        исходное значение для служебных и не-строковых типов.
    """
    if isinstance(value, MutableMapping):
        return {
            key: MASK if key.lower() in _MASKED_FIELDS else _mask_value(val)
            for key, val in value.items()
        }
    if isinstance(value, list):
        return [_mask_value(item) for item in value]
    if isinstance(value, str):
        return _apply_pii_patterns(value)
    return value


def _apply_pii_patterns(text: str) -> str:
    """Заменяет ПДн-паттерны в строке на "***".

    Аргументы:
        text: исходная строка (event-строка или значение поля).

    Возвращает:
        str: строка с заменёнными паттернами; без изменений, если паттернов нет.
    """
    result = text
    for pattern in PII_PATTERNS:
        result = pattern.sub(MASK, result)
    return result


def mask_sensitive(
    logger: Any, method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Процессор structlog: маскирование ПДн и секретов (LOG-02).

    Поля из PII_FIELDS/SECRET_FIELDS (регистронезависимо) заменяются на "***"
    рекурсивно по вложенным dict/list; строковые значения сканируются
    regex-паттернами PII_PATTERNS. Служебные ключи (request_id, level,
    timestamp, event, ...) не маскируются.

    Аргументы:
        logger: structlog-logger (игнорируется процессором).
        method_name: имя уровня логирования (игнорируется).
        event_dict: событие с полями для рендера.

    Возвращает:
        MutableMapping[str, Any]: событие с замаскированными значениями.
    """
    masked: MutableMapping[str, Any] = {}
    for key, value in event_dict.items():
        if key.lower() in _MASKED_FIELDS:
            # Поле ПДн/секрет — значение маскируется, ключ сохраняется (не drop).
            masked[key] = MASK
        elif key == "event":
            # event-строка — служебный ключ по имени, но её ЗНАЧЕНИЕ
            # сканируется regex-паттернами: ПДн в свободном тексте (D-05).
            masked[key] = _mask_value(value) if isinstance(value, str) else value
        elif key in SERVICE_KEYS:
            # Служебные ключи (request_id, level, timestamp, ...) — не трогаем:
            # их значения (UUID, ISO, структура) не должны ломаться
            # regex-маскированием.
            masked[key] = value
        else:
            masked[key] = _mask_value(value)
    return masked


# Множество маскируемых имён полей (PII + секреты), для быстрого lookup.
_MASKED_FIELDS: frozenset[str] = PII_FIELDS | SECRET_FIELDS


def _build_processors() -> list[Any]:
    """Собирает цепочку processors structlog (явный список в одном месте).

    Возвращает:
        list[Any]: processors для structlog.configure.
    """
    return [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        mask_sensitive,
        structlog.processors.format_exc_info,
    ]


def _renderer_for(log_format: str) -> Any:
    """Выбирает рендерер по значению LOG_FORMAT (D-01).

    Аргументы:
        log_format: "json" или "console".

    Возвращает:
        Any: рендерер structlog.
    """
    if log_format == "console":
        return structlog.dev.ConsoleRenderer()
    return structlog.processors.JSONRenderer()


class _FileLogger:
    """Логгер, дописывающий события в файл (dev-дублирование, D-01)."""

    def __init__(self, file_path: Path) -> None:
        """Сохраняет путь к файлу логов.

        Аргументы:
            file_path: путь к файлу логов (logs/app.log).
        """
        self._file_path = file_path

    def _write(self, message: str) -> None:
        """Дописывает строку события в файл, создавая каталог при необходимости.

        Аргументы:
            message: отрендеренное событие.
        """
        self._file_path.parent.mkdir(parents=True, exist_ok=True)
        with self._file_path.open("a", encoding="utf-8") as fh:
            fh.write(message + "\n")

    def msg(self, message: str) -> None:
        self._write(message)

    def debug(self, message: str) -> None:
        self._write(message)

    def info(self, message: str) -> None:
        self._write(message)

    def warning(self, message: str) -> None:
        self._write(message)

    def error(self, message: str) -> None:
        self._write(message)


class _MultiLogger:
    """Логгер, дублирующий события во несколько logger-объектов (stdout + файл)."""

    def __init__(self, loggers: Sequence[Any]) -> None:
        """Сохраняет список downstream-логгеров.

        Аргументы:
            loggers: последовательность logger-объектов (structlog-протокол).
        """
        self._loggers = list(loggers)

    def msg(self, message: str) -> None:
        for logger in self._loggers:
            logger.msg(message)

    def debug(self, message: str) -> None:
        for logger in self._loggers:
            logger.debug(message)

    def info(self, message: str) -> None:
        for logger in self._loggers:
            logger.info(message)

    def warning(self, message: str) -> None:
        for logger in self._loggers:
            logger.warning(message)

    def error(self, message: str) -> None:
        for logger in self._loggers:
            logger.error(message)


def _stdout_logger_factory() -> Any:
    """Фабрика логгера stdout (PrintLoggerFactory structlog).

    Возвращает:
        Any: logger_factory для structlog.configure.
    """
    return structlog.PrintLoggerFactory(file=sys.stdout)


def _dev_logger_factory(file_path: Path) -> Any:
    """Фабрика логгера dev-режима: stdout + дублирование в файл (D-01).

    Возвращает вызываемый объект (structlog logger_factory): при каждом
    вызове создаёт _MultiLogger со свежими экземплярами stdout- и file-логгера.

    Аргументы:
        file_path: путь к файлу логов (logs/app.log).

    Возвращает:
        Any: logger_factory для structlog.configure (dev).
    """

    def factory() -> _MultiLogger:
        return _MultiLogger(
            [structlog.PrintLoggerFactory(file=sys.stdout)(), _FileLogger(file_path)]
        )

    return factory


def configure_logging(settings: Settings) -> None:
    """Настраивает structlog: JSON в stdout + dev-дублирование в файл (D-01).

    Цепочка processors — явный список: merge_contextvars → add_log_level →
    TimeStamper → mask_sensitive → format_exc_info → рендерер. В dev-режиме
    (app_env="dev") события дублируются в logs/app.log; в prod — только stdout.

    Аргументы:
        settings: настройки приложения (log_format, app_env).
    """
    processors = _build_processors() + [_renderer_for(settings.log_format)]

    if settings.app_env == "dev":
        # Dev: два sink-а — stdout и файл (дублирование для отладки).
        structlog.configure(
            processors=processors,
            wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
            logger_factory=_dev_logger_factory(Path("logs/app.log")),
            cache_logger_on_first_use=True,
        )
    else:
        # Prod: только stdout (контейнерный рантайм, Loki).
        structlog.configure(
            processors=processors,
            wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
            logger_factory=_stdout_logger_factory(),
            cache_logger_on_first_use=True,
        )


class RequestIdMiddleware:
    """Pure-ASGI middleware: request-id трассировка запрос→лог→ответ (D-02).

    На каждый запрос: clear_contextvars → заголовок X-Request-ID клиента
    (обрезанный до 128 символов) или uuid4 → bind_contextvars(request_id=...);
    заголовок X-Request-ID добавляется в HTTP-ответ; после ответа логируется
    событие http_request с method/path/status.
    """

    MAX_HEADER_LENGTH = 128

    def __init__(self, app: ASGIApp) -> None:
        """Сохраняет downstream-приложение.

        Аргументы:
            app: ASGI-приложение, обрамляемое middleware.
        """
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Обрабатывает запрос: request-id в contextvar и в заголовке ответа.

        Аргументы:
            scope: ASGI-scope запроса.
            receive: ASGI-receive.
            send: ASGI-send (обёрнут для перехвата http.response.start).
        """
        structlog.contextvars.clear_contextvars()
        request_id = self._extract_request_id(scope)
        structlog.contextvars.bind_contextvars(request_id=request_id)

        status_code = 500

        async def send_wrapper(message: Mapping[str, Any]) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode()))
                message["headers"] = headers
            await send(message)

        start = time.monotonic()
        await self.app(scope, receive, send_wrapper)
        duration_ms = round((time.monotonic() - start) * 1000, 2)

        structlog.get_logger().info(
            "http_request",
            method=scope.get("method", ""),
            path=scope.get("path", ""),
            status=status_code,
            duration_ms=duration_ms,
        )

    def _extract_request_id(self, scope: Scope) -> str:
        """Извлекает request-id из заголовка клиента или генерирует UUID.

        Аргументы:
            scope: ASGI-scope запроса.

        Возвращает:
            str: значение заголовка X-Request-ID (до 128 символов) или uuid4().hex.
        """
        for key, value in scope.get("headers", []):
            if key == b"x-request-id":
                raw = value.decode("utf-8", errors="replace")
                return raw[: self.MAX_HEADER_LENGTH]
        return uuid.uuid4().hex
