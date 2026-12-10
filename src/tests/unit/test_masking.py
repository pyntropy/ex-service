"""Unit-тесты маскирования ПДн и секретов в логах (LOG-02, D-03/D-04/D-05).

Процессор mask_sensitive вызывается напрямую (без I/O и БД):
allowlist/denylist по имени, регистронезависимость, вложенность dict/list,
служебные ключи, regex-fallback по строкам + негативные кейсы.
"""

import pytest
from app.core.logger import (
    PII_FIELDS,
    PII_PATTERNS,
    SECRET_FIELDS,
    mask_sensitive,
)


@pytest.mark.parametrize("field", sorted(PII_FIELDS))
def test_pii_field_masked(field: str) -> None:
    """Каждое из 14 allowlist-полей ПДн заменяется на '***' (D-03)."""
    event = {"event": "kyc_saved", field: "какое-то значение"}
    result = mask_sensitive(None, "info", event)
    assert result[field] == "***"
    assert field in result  # поле не удалено (маскирование, не drop)


@pytest.mark.parametrize("field", sorted(SECRET_FIELDS))
def test_secret_field_masked(field: str) -> None:
    """Каждое из 6 denylist-полей секретов заменяется на '***' (D-04)."""
    event = {"event": "auth", field: "super-secret"}
    result = mask_sensitive(None, "info", event)
    assert result[field] == "***"
    assert field in result


def test_case_insensitive_field_match() -> None:
    """Ключи матчатся регистронезависимо: FIO, Password → '***'."""
    event = {"FIO": "Иванов Иван", "Password": "secret123"}
    result = mask_sensitive(None, "info", event)
    assert result["FIO"] == "***"
    assert result["Password"] == "***"


def test_nested_structures_masked() -> None:
    """Вложенные dict и list маскируются рекурсивно на любой глубине."""
    event = {
        "event": "client",
        "client": {"passport": "1234 567890", "tags": [{"inn": "7707083893"}]},
    }
    result = mask_sensitive(None, "info", event)
    assert result["client"]["passport"] == "***"
    assert result["client"]["tags"][0]["inn"] == "***"


def test_service_keys_not_masked() -> None:
    """Служебные ключи (request_id, level, timestamp, event) не маскируются."""
    event = {
        "event": "health_check",
        "request_id": "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6",
        "level": "info",
        "timestamp": "2026-12-10T10:00:00.000000Z",
    }
    result = mask_sensitive(None, "info", event)
    assert result["request_id"] == event["request_id"]
    assert result["level"] == "info"
    assert result["timestamp"] == event["timestamp"]
    assert result["event"] == "health_check"


def test_non_string_values_masked() -> None:
    """None/число/bool в маскируемом поле тоже заменяются на '***'."""
    event = {"passport": None, "account": 12345, "inn": True}
    result = mask_sensitive(None, "info", event)
    assert result["passport"] == "***"
    assert result["account"] == "***"
    assert result["inn"] == "***"


@pytest.mark.parametrize(
    ("text", "expected_masked"),
    [
        ("клиент +7 916 123-45-67 позвонил", True),  # телефон
        ("паспорт 4510 123456 выдан", True),  # паспорт
        ("СНИЛС 112-233-445 95", True),  # СНИЛС
        ("ИНН 7707083893", True),  # ИНН 10 цифр
        ("ИНН 500100732259", True),  # ИНН 12 цифр
        ("счёт 40817810099910004312", True),  # счёт 20 цифр
        ("карта 4276160012345678", True),  # карта 16 цифр
        ("health_check", False),  # чистый текст
        ("ok", False),  # чистый текст
    ],
)
def test_regex_fallback_on_string_values(text: str, expected_masked: bool) -> None:
    """Regex-fallback: ПДн в свободном тексте заменяются на '***' (D-05)."""
    event = {"event": text}
    result = mask_sensitive(None, "info", event)
    # event — служебный ключ, не маскируется по имени; проверяем значение поля.
    # Для event-строки маскирование применяется через _mask_value на значениях.
    if expected_masked:
        assert "***" in str(result["event"]) or "***" in str(result)
    else:
        assert result["event"] == text


def test_string_field_values_scanned() -> None:
    """Строковые значения полей (не только event) сканируются паттернами."""
    event = {"note": "тел +79161234567"}
    result = mask_sensitive(None, "info", event)
    assert "***" in result["note"]


def test_uuid_request_id_not_masked() -> None:
    """request_id (32 hex) НЕ маскируется: \\b-границы не цепляют цифры внутри hex."""
    rid = "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6"
    event = {"request_id": rid, "event": "http_request"}
    result = mask_sensitive(None, "info", event)
    assert result["request_id"] == rid


def test_iso_timestamp_not_masked() -> None:
    """timestamp ISO НЕ маскируется (нет непрерывных 10+ цифр)."""
    ts = "2026-12-10T10:00:00.767000Z"
    event = {"timestamp": ts, "event": "app_startup"}
    result = mask_sensitive(None, "info", event)
    assert result["timestamp"] == ts


def test_pii_fields_count() -> None:
    """PII_FIELDS содержит ровно 14 имён, SECRET_FIELDS — ровно 6 (D-03/D-04)."""
    assert len(PII_FIELDS) == 14
    assert len(SECRET_FIELDS) == 6


def test_pii_patterns_count() -> None:
    """PII_PATTERNS определён: 5 паттернов (счета, паспорт, СНИЛС, телефон, ИНН)."""
    assert len(PII_PATTERNS) == 5
