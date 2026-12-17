"""Генерация и проверка 6-значных OTP-кодов (модуль-утилита, D-3).

Код: 100000–999999 (secrets). Хеш: argon2id (PasswordHasher time_cost=1,
memory_cost=65536, parallelism=1) — быстрый, но достаточный для 6-значного
кода при лимите попыток (5). открытый код НЕ хранится — только argon2id-хеш.
"""

import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError

_ph = PasswordHasher(time_cost=1, memory_cost=65536, parallelism=1)
"""Argon2id-хешер: быстрый, но достаточный для 6-значного кода (D-3)."""


def generate_code() -> str:
    """Генерирует 6-значный числовой код (100000–999999).

    Returns:
        6-значная строка цифр.
    """
    return str(secrets.randbelow(900000) + 100000)


def hash_code(code: str) -> str:
    """Хеширует код argon2id.

    Args:
        code: 6-значный код.

    Returns:
        Argon2id-хеш (строка).
    """
    return _ph.hash(code)


def verify_code(code_hash: str, code: str) -> bool:
    """Проверяет код через argon2id verify (constant-time).

    Args:
        code_hash: argon2id-хеш из Valkey.
        code: введённый пользователем код.

    Returns:
        True если код верный, False иначе.
    """
    try:
        return _ph.verify(code_hash, code)
    except (VerifyMismatchError, VerificationError):
        return False
