"""Дымовой тест эндпоинта живости /api/v1/health."""

from app.main import app
from fastapi.testclient import TestClient


def test_health_returns_ok() -> None:
    """GET /api/v1/health отвечает 200 и status=ok без БД."""
    client = TestClient(app)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
