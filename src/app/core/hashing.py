"""Хелперы хеширования идентификаторов (rate-limit: HMAC email/phone).

Идентификаторы для rate-limit на email/телефон не должны быть читаемыми
в Valkey (ПДн в ключах кеша) — HMAC-SHA256 от секретного ключа.
Без ключа (dev) — fail-open: открытый идентификатор (не ломает dev-режим).
"""

import hashlib
import hmac


def hmac_identifier(value: str, key: str | None) -> str:
    """Вычисляет HMAC-SHA256 идентификатора для rate-limit.

    Args:
        value: открытый идентификатор (email или телефон).
        key: секретный ключ (RATE_LIMIT_HMAC_KEY); None/пустая строка —
            fail-open (dev-режим): возвращается открытый value.

    Returns:
        Hex-строка HMAC-SHA256 (64 символа) при заданном ключе;
        открытый value при отсутствии ключа (fail-open).
    """
    if not key:
        # Fail-open: dev-режим без ключа — идентификатор остаётся открытым.
        return value
    return hmac.new(key.encode(), value.encode(), hashlib.sha256).hexdigest()
