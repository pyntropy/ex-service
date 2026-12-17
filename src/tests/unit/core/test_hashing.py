"""Unit-тесты hmac_identifier: HMAC-SHA256 идентификаторов rate-limit."""

from app.core.hashing import hmac_identifier

TEST_KEY = "test-hmac-key-32-bytes-long-00000"


def test_hmac_identifier_with_key_is_hex_64() -> None:
    """С ключом: hex-строка длиной 64 (HMAC-SHA256)."""
    result = hmac_identifier("user@company.ru", TEST_KEY)
    assert len(result) == 64
    assert all(c in "0123456789abcdef" for c in result)


def test_hmac_identifier_without_key_fail_open() -> None:
    """Без ключа (None): fail-open — открытый идентификатор (dev-режим)."""
    assert hmac_identifier("user@company.ru", None) == "user@company.ru"
    assert hmac_identifier("+79001234567", "") == "+79001234567"


def test_hmac_identifier_deterministic_and_distinct() -> None:
    """Один ключ + одно значение → один хеш; разные значения → разные хеши."""
    first = hmac_identifier("user@company.ru", TEST_KEY)
    second = hmac_identifier("user@company.ru", TEST_KEY)
    other = hmac_identifier("other@company.ru", TEST_KEY)
    assert first == second
    assert first != other


def test_hmac_identifier_different_keys_differ() -> None:
    """Разные ключи → разные хеши (ключ реально participates в HMAC)."""
    assert hmac_identifier("user@company.ru", "key-one") != hmac_identifier(
        "user@company.ru", "key-two"
    )
