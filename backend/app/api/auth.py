"""Endpoints y dependencias de autenticación JWT para AgroChaco."""

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.usuario import Usuario
from app.services.auth_service import (
    AuthConfigError,
    TokenInvalidError,
    authenticate_user,
    create_access_token,
    decode_access_token,
    get_user_by_email,
    hash_password,
    normalize_email,
)


router = APIRouter(prefix="/api/auth", tags=["Auth"])
bearer_scheme = HTTPBearer(auto_error=False)
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=255)


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=255)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Ingrese su nombre completo (al menos 2 caracteres).")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = normalize_email(value)
        if not EMAIL_PATTERN.match(normalized):
            raise ValueError("Ingrese un correo electrónico válido.")
        return normalized

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not value.strip() or len(value) < 8:
            raise ValueError("La contraseña debe tener al menos 8 caracteres.")
        return value


def serialize_user(usuario: Usuario) -> dict[str, Any]:
    return {
        "id": str(usuario.id),
        "name": usuario.nombre,
        "email": usuario.email,
        "role": "investigador",
        "institution": "AgroChaco - Acceso Autorizado",
        "is_active": bool(usuario.is_active),
    }


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Usuario:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise _unauthorized("Se requiere autenticación Bearer válida.")

    try:
        payload = decode_access_token(credentials.credentials)
    except AuthConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
    except TokenInvalidError as exc:
        raise _unauthorized(str(exc)) from exc

    try:
        user_id = int(str(payload["sub"]))
    except (TypeError, ValueError) as exc:
        raise _unauthorized("Token inválido.") from exc

    usuario = db.get(Usuario, user_id)
    if usuario is None or not usuario.is_active:
        raise _unauthorized("Sesión inválida o usuario inactivo.")

    return usuario


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if get_user_by_email(db, payload.email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una cuenta registrada con ese correo electrónico.",
        )

    usuario = Usuario(
        email=payload.email,
        nombre=payload.name,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(usuario)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una cuenta registrada con ese correo electrónico.",
        ) from exc

    db.refresh(usuario)
    return {
        "message": "Cuenta creada correctamente. Ya puede iniciar sesión.",
        "user": serialize_user(usuario),
    }


@router.post("/login")
def login(credentials: LoginRequest, db: Session = Depends(get_db)):
    email = normalize_email(credentials.email)
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Ingrese un correo electrónico válido.",
        )

    usuario = authenticate_user(db, email, credentials.password)
    if usuario is None:
        raise _unauthorized("Correo electrónico o contraseña incorrectos.")

    if not usuario.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La cuenta de usuario se encuentra inactiva.",
        )

    try:
        access_token, expires_in = create_access_token(usuario)
    except AuthConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": serialize_user(usuario),
    }


@router.get("/me")
def read_current_user(current_user: Usuario = Depends(get_current_user)):
    return serialize_user(current_user)
