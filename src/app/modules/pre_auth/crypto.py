"""Шифрование ПДн в кеше pre_auth (Fernet, Q11).

Ключ — из Settings.pre_auth_encryption_key (env PRE_AUTH_ENCRYPTION_KEY).
Модуль-утилита: шифрует/расшифровывает email/телефон перед записью в Valkey
и при чтении. В логах и БД — только HMAC-хеши (правило 12).
"""

from app.core.config import get_settings
from app.modules.pre_auth.errors import EncryptionError
from cryptography.fernet import Fernet, InvalidToken

_fernet: Fernet | None = None


def _get_fernet() -> Fernet:
    """Лениво создаёт Fernet из ключа настроек (кэш на уровне модуля).

    Returns:
        Fernet: шифр с ключом из PRE_AUTH_ENCRYPTION_KEY.

    Raises:
        EncryptionError: ключ не задан или невалиден.
    """
    global _fernet
    if _fernet is None:
        settings = get_settings()
        key = settings.pre_auth_encryption_key
        if key is None:
            raise EncryptionError()
        try:
            _fernet = Fernet(key.get_secret_value().encode())
        except (ValueError, TypeError) as exc:
            raise EncryptionError() from exc
    return _fernet


def encrypt(value: str) -> str:
    """Шифрует строку ПДн (Fernet token).

    Args:
        value: открытое значение (email/телефон).

    Returns:
        Зашифрованная строка (base64-urlsafe Fernet token).

    Raises:
        EncryptionError: ключ недоступен или невалиден.
    """
    try:
        return _get_fernet().encrypt(value.encode()).decode()
    except EncryptionError:
        raise
    except Exception as exc:
        raise EncryptionError() from exc


def decrypt(token: str) -> str:
    """Расшифровывает строку ПДн (Fernet token).

    Args:
        token: зашифрованная строка из Valkey.

    Returns:
        Открытое значение.

    Raises:
        EncryptionError: токен повреждён или ключ не подходит.
    """
    try:
        return _get_fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise EncryptionError() from exc
    except Exception as exc:
        raise EncryptionError() from exc
