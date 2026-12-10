"""Интеграционные тесты request-id трассировки (D-02).

TestClient + app.main: RequestIdMiddleware кладёт request_id в контекст
structlog, добавляет заголовок X-Request-ID в ответ и логирует http_request.
БД не требуется — health-эндпоинт её не проверяет.
"""

import json

from app.main import app
from fastapi.testclient import TestClient


def test_client_header_echoed() -> None:
    """Клиентский X-Request-ID возвращается в ответе без изменений."""
    with TestClient(app) as client:
        response = client.get("/api/v1/health", headers={"X-Request-ID": "test-rid-123"})
    assert response.headers["x-request-id"] == "test-rid-123"


def test_uuid_generated_when_no_header() -> None:
    """Без заголовка генерируется непустой UUID."""
    with TestClient(app) as client:
        response = client.get("/api/v1/health")
    request_id = response.headers["x-request-id"]
    assert request_id
    assert len(request_id) == 32


def test_different_requests_different_ids() -> None:
    """Два последовательных запроса без заголовка получают разные request_id."""
    with TestClient(app) as client:
        first = client.get("/api/v1/health").headers["x-request-id"]
        second = client.get("/api/v1/health").headers["x-request-id"]
    assert first != second


def test_long_header_truncated() -> None:
    """Клиентский заголовок длиннее 128 символов обрезается до 128."""
    with TestClient(app) as client:
        response = client.get("/api/v1/health", headers={"X-Request-ID": "x" * 200})
    assert response.headers["x-request-id"] == "x" * 128
    assert len(response.headers["x-request-id"]) == 128


def test_http_request_logged_with_request_id(capsys) -> None:
    """В логах есть событие http_request с request_id, равным заголовку ответа."""
    with TestClient(app) as client:
        response = client.get("/api/v1/health", headers={"X-Request-ID": "log-rid-1"})
        captured = capsys.readouterr()

    events = [json.loads(line) for line in captured.out.splitlines() if line.strip()]
    http_events = [event for event in events if event.get("event") == "http_request"]
    assert http_events, "событие http_request обязано попасть в stdout"
    event = http_events[0]
    assert event["request_id"] == "log-rid-1"
    assert event["method"] == "GET"
    assert event["path"] == "/api/v1/health"
    assert event["status"] == response.status_code
