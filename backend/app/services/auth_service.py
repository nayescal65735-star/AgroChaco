"""Servicios de seguridad y autenticación para AgroChaco (Argon2id + JWT)."""

from datetime import datetime, timedelta, timezone
import os
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
import jwt
from jwt import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.usuario import Usuario


ALGORITMOS_PERMITIDOS = {"HS256", "HS384", "HS512"}
MIN_JWT_SECRET_LENGTH = 32
DEFAULT_JWT_ALGORITHM = "HS256"
DEFAULT_JWT_EXPIRE_MINUTES = 480

_password_hasher = PasswordHasher()


class AuthConfigError(RuntimeError):
    """Error de configuración de variables de entorno para autenticación."""


class TokenInvalidError(Exception):
    """El token JWT es inválido, está mal formado o ha expirado."""


def normalize_email(email: str) -> str:
    return email.strip().lower()


def hash_password(plain_password: str) -> str:
    if not isinstance(plain_password, str) or not plain_password:
        raise ValueError("La contraseña no puede estar vacía.")
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    if not plain_password or not password_hash:
        return False
    try:
        return bool(_password_hasher.verify(password_hash, plain_password))
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def _jwt_settings() -> tuple[str, str, int]:
    secret = (os.getenv("JWT_SECRET_KEY") or "").strip()
    if len(secret) < MIN_JWT_SECRET_LENGTH:
        raise AuthConfigError(
            "Configuración de autenticación incompleta: JWT_SECRET_KEY debe "
            f"definirse en el entorno con al menos {MIN_JWT_SECRET_LENGTH} caracteres."
        )

    algorithm = (os.getenv("JWT_ALGORITHM") or DEFAULT_JWT_ALGORITHM).strip().upper()
    if algorithm not in ALGORITMOS_PERMITIDOS:
        raise AuthConfigError(
            f"Algoritmo JWT no permitido: '{algorithm}'. "
            f"Permitidos: {sorted(ALGORITMOS_PERMITIDOS)}"
        )

    raw_expire = (os.getenv("JWT_EXPIRE_MINUTES") or str(DEFAULT_JWT_EXPIRE_MINUTES)).strip()
    try:
        expire_minutes = int(raw_expire)
    except ValueError as exc:
        raise AuthConfigError("JWT_EXPIRE_MINUTES debe ser un entero positivo.") from exc
    if expire_minutes <= 0:
        raise AuthConfigError("JWT_EXPIRE_MINUTES debe ser mayor a cero.")

    return secret, algorithm, expire_minutes


def create_access_token(
    usuario: Usuario, *, expires_delta: timedelta | None = None
) -> tuple[str, int]:
    secret, algorithm, expire_minutes = _jwt_settings()
    delta = expires_delta if expires_delta is not None else timedelta(minutes=expire_minutes)
    now = datetime.now(timezone.utc)
    exp = now + delta

    payload: dict[str, Any] = {
        "sub": str(usuario.id),
        "email": usuario.email,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, secret, algorithm=algorithm)
    return token, max(1, int(delta.total_seconds()))


def decode_access_token(token: str) -> dict[str, Any]:
    secret, algorithm, _ = _jwt_settings()
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[algorithm],
            options={"require": ["sub", "exp", "iat"]},
        )
    except InvalidTokenError as exc:
        raise TokenInvalidError("Token inválido o expirado.") from exc

    if payload.get("type") != "access" or not payload.get("sub"):
        raise TokenInvalidError("Token inválido.")
    return payload


def get_user_by_email(db: Session, email: str) -> Usuario | None:
    normalized = normalize_email(email)
    return db.execute(
        select(Usuario).where(Usuario.email == normalized)
    ).scalar_one_or_none()


def authenticate_user(db: Session, email: str, password: str) -> Usuario | None:
    usuario = get_user_by_email(db, email)
    if usuario is None:
        return None
    if not verify_password(password, usuario.password_hash):
        return None
    return usuario
