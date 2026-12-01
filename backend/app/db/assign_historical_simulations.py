"""Procedimiento explícito y verificable para asignar simulaciones históricas.

Asigna las filas de ``simulaciones`` con ``usuario_id IS NULL`` al usuario
inicial autorizado (leído desde ``AUTH_SEED_EMAIL`` o indicado explícitamente),
sin eliminar datos, sin crear usuarios ficticios y sin contraseñas en código.
"""

import argparse
import os
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.models.simulacion import Simulacion
from app.models.usuario import Usuario
from app.services.auth_service import get_user_by_email, normalize_email


def assign_historical_simulations(
    db: Session,
    *,
    owner_email: str | None = None,
) -> tuple[Usuario, int, int]:
    """Asigna simulaciones sin propietario al usuario inicial autorizado.

    Retorna ``(usuario_propietario, simulaciones_asignadas, pendientes_null)``.
    Detiene el procedimiento con ``RuntimeError`` si no existe un usuario
    activo válido en la tabla ``usuarios``.
    """
    raw_email = owner_email if owner_email is not None else os.getenv("AUTH_SEED_EMAIL", "")
    normalized = normalize_email(raw_email)
    if not normalized or "@" not in normalized or "." not in normalized.split("@")[-1]:
        raise RuntimeError(
            "No se indicó un correo válido de propietario para registros históricos. "
            "Defina AUTH_SEED_EMAIL o utilice --email."
        )

    usuario = get_user_by_email(db, normalized)
    if usuario is None or not usuario.is_active:
        raise RuntimeError(
            f"No existe un usuario activo autorizado con correo '{normalized}' en la tabla "
            "usuarios. Ejecute 'python -m app.db.seed_auth' antes de asignar "
            "simulaciones históricas."
        )

    pendientes_antes = db.execute(
        select(func.count()).select_from(Simulacion).where(Simulacion.usuario_id.is_(None))
    ).scalar_one()

    asignadas = 0
    if pendientes_antes > 0:
        resultado = db.execute(
            update(Simulacion)
            .where(Simulacion.usuario_id.is_(None))
            .values(usuario_id=usuario.id),
            execution_options={"synchronize_session": False},
        )
        db.commit()
        asignadas = int(resultado.rowcount or 0)

    pendientes_despues = db.execute(
        select(func.count()).select_from(Simulacion).where(Simulacion.usuario_id.is_(None))
    ).scalar_one()
    return usuario, asignadas, int(pendientes_despues)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Asigna simulaciones históricas sin propietario al usuario semilla autorizado."
    )
    parser.add_argument(
        "--email",
        default=None,
        help="Correo del usuario propietario autorizado (por defecto AUTH_SEED_EMAIL).",
    )
    args = parser.parse_args(argv)

    db = SessionLocal()
    try:
        usuario, asignadas, pendientes = assign_historical_simulations(
            db, owner_email=args.email
        )
        print(
            f"[OK] Simulaciones históricas asignadas a '{usuario.email}' (id={usuario.id}): "
            f"{asignadas}. Registros pendientes sin propietario: {pendientes}."
        )
        return 0
    except Exception as exc:
        db.rollback()
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
