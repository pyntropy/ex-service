"""Unit-тесты конфигурации логгера: JSON stdout + dev-дублирование в файл (D-01).

configure_logging вызывается напрямую с Settings; проверяется, что
dev-режим создаёт файл логов с событием, а prod — только stdout.
"""

import json

import structlog
from app.core.config import Settings
from app.core.logger import configure_logging


def _settings(app_env: str) -> Settings:
    """Собирает Settings с заданным app_env (log_format=json по умолчанию).

    Аргументы:
        app_env: "dev" или "prod".

    Возвращает:
        Settings: экземпляр настроек для configure_logging.
    """
    return Settings(
        ex_db_url="postgresql+asyncpg://ex:ex@localhost:15432/ex",
        valkey_url="redis://:ex@localhost:16379/0",
        app_env=app_env,
        log_format="json",
    )


def test_dev_mode_writes_to_file(tmp_path, monkeypatch, capsys) -> None:
    """APP_ENV=dev: событие попадает в stdout И в файл логов."""
    monkeypatch.chdir(tmp_path)  # logs/ создаётся в tmp, не в src/
    configure_logging(_settings("dev"))
    logger = structlog.get_logger()
    logger.info("dev_event", key="value")

    captured = capsys.readouterr()
    stdout_event = next(
        json.loads(line) for line in captured.out.splitlines() if "dev_event" in line
    )
    assert stdout_event["key"] == "value"

    log_file = tmp_path / "logs" / "app.log"
    assert log_file.exists(), "dev-режим обязан создать файл логов"
    file_event = next(json.loads(line) for line in log_file.read_text().splitlines())
    assert file_event["event"] == "dev_event"


def test_prod_mode_no_file(tmp_path, monkeypatch, capsys) -> None:
    """APP_ENV=prod: только stdout, файл логов не создаётся."""
    monkeypatch.chdir(tmp_path)
    configure_logging(_settings("prod"))
    structlog.get_logger().info("prod_event", key="value")

    captured = capsys.readouterr()
    stdout_event = next(
        json.loads(line) for line in captured.out.splitlines() if "prod_event" in line
    )
    assert stdout_event["key"] == "value"
    assert not (tmp_path / "logs").exists(), "prod не должен создавать каталог логов"


def test_log_format_console_is_human_readable(tmp_path, monkeypatch, capsys) -> None:
    """LOG_FORMAT=console: событие выводится в человекочитаемом формате."""
    monkeypatch.chdir(tmp_path)
    settings = Settings(
        ex_db_url="postgresql+asyncpg://ex:ex@localhost:15432/ex",
        valkey_url="redis://:ex@localhost:16379/0",
        app_env="dev",
        log_format="console",
    )
    configure_logging(settings)
    structlog.get_logger().info("console_event", key="value")

    captured = capsys.readouterr()
    assert "console_event" in captured.out
    # Файл пишется (dev), в том же формате console.
    assert "console_event" in (tmp_path / "logs" / "app.log").read_text()


def test_json_renderer_in_stdout_fields(tmp_path, monkeypatch, capsys) -> None:
    """JSON-событие содержит request_id (из contextvar), level, timestamp, event."""
    monkeypatch.chdir(tmp_path)
    configure_logging(_settings("dev"))
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id="abc123")
    structlog.get_logger().info("field_check", extra="x")

    captured = capsys.readouterr()
    event = next(json.loads(line) for line in captured.out.splitlines() if "field_check" in line)
    assert event["request_id"] == "abc123"
    assert event["level"] == "info"
    assert "timestamp" in event
    assert event["event"] == "field_check"
