from base64 import urlsafe_b64encode
from hashlib import sha256

from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import ContextKey


def cipher(session: Session) -> Fernet:
    configured_key = get_settings().credentials_key
    if configured_key:
        raw_key = configured_key.encode("utf-8")
    else:
        context_key = session.get(ContextKey, 1)
        if context_key is None:
            raise RuntimeError("Ключ шифрования не инициализирован")
        raw_key = context_key.secret.encode("utf-8")
    return Fernet(urlsafe_b64encode(sha256(raw_key).digest()))


def encrypt_value(session: Session, value: str) -> str:
    return cipher(session).encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_value(session: Session, value: str) -> str:
    return cipher(session).decrypt(value.encode("ascii")).decode("utf-8")
