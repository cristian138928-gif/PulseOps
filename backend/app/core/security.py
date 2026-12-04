"""Helpers de autenticación JWT.

Los endpoints públicos (`/api/v1/hooks/{uuid}`) NO usan JWT.
Este módulo es base para endpoints autenticados (monitors, incidents, etc.).
"""

from datetime import UTC
from typing import Any

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(data: dict[str, Any], expires_delta: int | None = None) -> str:
    from datetime import datetime, timedelta

    to_encode = data.copy()
    expire = datetime.now(UTC) + timedelta(seconds=expires_delta or 3600 * 24)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    except JWTError:
        return None
