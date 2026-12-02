"""Хеширование паролей и проверка учётных данных."""
from __future__ import annotations

import hashlib
import hmac
import os


def hash_password(password: str) -> str:
    """Возвращает соль и PBKDF2-хеш пароля в строковом представлении."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 240_000)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Безопасно сравнивает пароль с сохранённым хешем."""
    try:
        salt_hex, digest_hex = stored_hash.split("$", maxsplit=1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, AttributeError):
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 240_000)
    return hmac.compare_digest(actual, expected)
