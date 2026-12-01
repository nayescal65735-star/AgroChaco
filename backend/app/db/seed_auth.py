"""Script idempotente de aprovisionamiento del usuario semilla en PostgreSQL.

Lee correo, contraseña inicial y nombre exclusivamente desde variables de entorno:
- AUTH_SEED_EMAIL
- AUTH_SEED_PASSWORD
- AUTH_SEED_NAME (opcional, por defecto 'Investigador AgroChaco')

No almacena contraseñas ni secretos en código fuente y no sobrescribe
contraseñas existentes cuando el usuario ya se encuentra registrado.
"""

import os
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.models.usuario import Usuario
from app.services.auth_service import get_user_by_email, hash_password, normalize_email


MIN_SEED_PASSWORD_LENGTH = 8
DEFAULT_SEED_NAME = "Investigador AgroChaco"


def provision_seed_user(
    db: Session,
    *,
    email: str,
    password: str,
    nombre: str = DEFAULT_SEED_NAME,
) -> tuple[Usuario, bool]:
    """Crea el usuario semilla solo si no existe; nunca sobrescribe contraseñas existentes."""
    normalized_email = normalize_email(email)
    if not normalized_email or "@" not in normalized_email or "." not in normalized_email.split("@")[-1]:
        raise ValueError("AUTH_SEED_EMAIL debe ser un correo electrónico válido.")
    if not password or len(password) < MIN_SEED_PASSWORD_LENGTH:
        raise ValueError(
            f"AUTH_SEED_PASSWORD debe tener al menos {MIN_SEED_PASSWORD_LENGTH} caracteres."
        )

    existente = get_user_by_email(db, normalized_email)
    if existente is not None:
        return existente, False

    usuario = Usuario(
        email=normalized_email,
        nombre=(nombre or DEFAULT_SEED_NAME).strip() or DEFAULT_SEED_NAME,
        password_hash=hash_password(password),
        is_active=True,
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    return usuario, True


def provision_seed_user_from_env(db: Session | None = None) -> tuple[Usuario, bool]:
    email = (os.getenv("AUTH_SEED_EMAIL") or "").strip()
    password = os.getenv("AUTH_SEED_PASSWORD") or ""
    nombre = (os.getenv("AUTH_SEED_NAME") or DEFAULT_SEED_NAME).strip()

    if not email or not password:
        raise RuntimeError(
            "Faltan AUTH_SEED_EMAIL y/o AUTH_SEED_PASSWORD en las variables de entorno."
        )

    cierre_propio = False
    if db is None:
        db = SessionLocal()
        cierre_propio = True

    try:
        return provision_seed_user(db, email=email, password=password, nombre=nombre)
    except Exception:
        db.rollback()
        raise
    finally:
        if cierre_propio:
            db.close()


if __name__ == "__main__":
    usuario, creado = provision_seed_user_from_env()
    estado = "creado" if creado else "ya existente (contraseña preservada)"
    print(f"[OK] Usuario semilla '{usuario.email}' {estado}.")
