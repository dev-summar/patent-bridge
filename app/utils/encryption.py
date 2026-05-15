"""Message content encryption using Fernet symmetric encryption.

Keys are stored as base64-encoded 32-byte secrets in the ENCRYPTION_KEY
environment variable.  If no key is configured, a fresh one is generated
at startup (suitable for development only).
"""

import base64
import logging
import os

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)

_fernet: Fernet | None = None


def _get_fernet() -> Fernet:
    global _fernet
    if _fernet is not None:
        return _fernet

    from app.config import get_settings

    key_str = get_settings().ENCRYPTION_KEY
    if key_str:
        # Accept either raw base64 or plain string
        try:
            key_bytes = key_str.encode()
            # Validate that it's a valid Fernet key (32-byte URL-safe base64)
            base64.urlsafe_b64decode(key_bytes + b"==")
            _fernet = Fernet(key_bytes)
        except Exception:
            logger.warning(
                "ENCRYPTION_KEY is not a valid Fernet key; generating a temporary one."
            )
            key = Fernet.generate_key()
            _fernet = Fernet(key)
    else:
        logger.warning(
            "ENCRYPTION_KEY not set; generating ephemeral key. "
            "Encrypted messages will not survive restarts."
        )
        key = Fernet.generate_key()
        _fernet = Fernet(key)

    return _fernet


def encrypt_message(plaintext: str) -> str:
    """Encrypt a plaintext string. Returns a base64 URL-safe token string."""
    f = _get_fernet()
    token = f.encrypt(plaintext.encode("utf-8"))
    return token.decode("utf-8")


def decrypt_message(token: str) -> str:
    """Decrypt a token previously produced by encrypt_message."""
    f = _get_fernet()
    try:
        plaintext = f.decrypt(token.encode("utf-8"))
        return plaintext.decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Cannot decrypt message: invalid or tampered token") from exc


def generate_key() -> str:
    """Generate a new valid Fernet key suitable for ENCRYPTION_KEY env var."""
    return Fernet.generate_key().decode("utf-8")
