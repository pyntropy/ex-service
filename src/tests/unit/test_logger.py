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


def test_service_env_fields_in_every_event(tmp_path, monkeypatch, capsys) -> None:
    """Каждое событие содержит service="ex-service" и env из APP_ENV (D-3).

    Проверяются три типа событий: обычный вызов логгера, событие без
    request_id (фоновая задача), lifespan-событие.
    """
    monkeypatch.chdir(tmp_path)
    configure_logging(_settings("dev"))
    structlog.contextvars.clear_contextvars()
    logger = structlog.get_logger()

    # 1. Обычный вызов с request_id.
    structlog.contextvars.bind_contextvars(request_id="rid-1")
    logger.info("normal_event", key="v1")
    # 2. Событие без request_id (фоновая задача).
    structlog.contextvars.clear_contextvars()
    logger.info("background_event", key="v2")
    # 3. Lifespan-событие (тоже без request_id).
    logger.info("app_startup", env="dev")

    captured = capsys.readouterr()
    events = [
        json.loads(line)
        for line in captured.out.splitlines()
        if "normal_event" in line or "background_event" in line or "app_startup" in line
    ]
    assert len(events) == 3

    for event in events:
        assert event["service"] == "ex-service", f"событие {event['event']} без service"
        assert event["env"] == "dev", f"событие {event['event']} с неверным env"


def test_service_env_prod_env_value(tmp_path, monkeypatch, capsys) -> None:
    """APP_ENV=prod: поле env содержит "prod"."""
    monkeypatch.chdir(tmp_path)
    configure_logging(_settings("prod"))
    structlog.contextvars.clear_contextvars()
    structlog.get_logger().info("prod_check")

    captured = capsys.readouterr()
    event = next(json.loads(line) for line in captured.out.splitlines() if "prod_check" in line)
    assert event["service"] == "ex-service"
    assert event["env"] == "prod"


def test_dev_log_file_truncated_on_start(tmp_path, monkeypatch) -> None:
    """Dev-файл пересоздаётся при старте: старый контент не накапливается."""
    monkeypatch.chdir(tmp_path)
    log_file = tmp_path / "logs" / "app.log"

    # Первый запуск: пишем событие.
    configure_logging(_settings("dev"))
    structlog.contextvars.clear_contextvars()
    structlog.get_logger().info("first_run_event")
    assert log_file.exists()
    assert "first_run_event" in log_file.read_text()

    # Второй запуск (пересоздание конфигуратора): файл должен быть очищен.
    configure_logging(_settings("dev"))
    structlog.contextvars.clear_contextvars()
    structlog.get_logger().info("second_run_event")

    content = log_file.read_text()
    assert "second_run_event" in content
    assert "first_run_event" not in content, "старый контент должен быть очищен при старте"
