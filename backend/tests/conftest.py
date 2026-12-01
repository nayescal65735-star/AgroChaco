"""Configuración común: todas las suites PostgreSQL usan una base temporal aislada."""

import atexit
import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env", override=False)

PREFIJO_BASE_TEMPORAL = "agrochaco_tests_"
BASES_PROTEGIDAS = {"postgres", "template0", "template1", "agrochaco"}

_usuario = os.getenv("POSTGRES_USER", "agrochaco_user")
_clave = os.getenv("POSTGRES_PASSWORD")
if not _clave:
    raise RuntimeError("Falta POSTGRES_PASSWORD en el archivo .env de AgroChaco.")

_host = os.getenv("POSTGRES_HOST", "localhost")
_puerto = int(os.getenv("POSTGRES_PORT", "5432"))
_base_principal = os.getenv("POSTGRES_DB", "agrochaco")
_base_temporal = f"{PREFIJO_BASE_TEMPORAL}{uuid4().hex[:8]}"


def _validar_base_temporal(nombre: str) -> str:
    """Impide que la suite escriba o elimine cualquier base que no sea de pruebas."""
    if not nombre.startswith(PREFIJO_BASE_TEMPORAL):
        raise RuntimeError(
            "La suite de pruebas exige una base temporal con prefijo "
            f"'{PREFIJO_BASE_TEMPORAL}'."
        )
    if nombre in BASES_PROTEGIDAS or nombre == _base_principal:
        raise RuntimeError("La suite de pruebas no puede operar sobre la base principal.")
    return nombre


_validar_base_temporal(_base_temporal)


def _url_postgres(base_de_datos: str) -> URL:
    return URL.create(
        "postgresql+psycopg",
        username=_usuario,
        password=_clave,
        host=_host,
        port=_puerto,
        database=base_de_datos,
    )


_admin = create_engine(
    _url_postgres("postgres"), isolation_level="AUTOCOMMIT", pool_pre_ping=True
)
with _admin.connect() as conexion:
    conexion.execute(text(f'CREATE DATABASE "{_base_temporal}"'))
_admin.dispose()

DATABASE_URL = _url_postgres(_base_temporal).render_as_string(hide_password=False)
os.environ["DATABASE_URL"] = DATABASE_URL

from app.db.database import Base  # noqa: E402
from app import models  # noqa: E402, F401
from app.db.seed_catalogs import seed_catalogs  # noqa: E402
from app.models.usuario import Usuario  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

_aislado = create_engine(DATABASE_URL, pool_pre_ping=True)
with _aislado.connect() as conexion:
    nombre_actual = conexion.execute(text("SELECT current_database()")).scalar_one()
    if nombre_actual != _validar_base_temporal(_base_temporal):
        raise RuntimeError("La conexión de pruebas no apunta a la base temporal esperada.")
Base.metadata.create_all(_aislado)
with Session(_aislado) as sesion_inicial:
    if sesion_inicial.get(Usuario, 1) is None:
        sesion_inicial.add(
            Usuario(
                id=1,
                email="tests.default@agrochaco.local",
                nombre="Usuario Pruebas",
                password_hash="$argon2id$v=19$m=65536,t=3,p=4$test$test",
                is_active=True,
            )
        )
        sesion_inicial.commit()
    sesion_inicial.execute(
        text(
            "SELECT setval(pg_get_serial_sequence('usuarios', 'id'), "
            "COALESCE((SELECT MAX(id) FROM usuarios), 1), true)"
        )
    )
    sesion_inicial.commit()
    seed_catalogs(sesion_inicial)
_aislado.dispose()


def _eliminar_base_temporal() -> None:
    _validar_base_temporal(_base_temporal)
    motor = create_engine(
        _url_postgres("postgres"), isolation_level="AUTOCOMMIT", pool_pre_ping=True
    )
    try:
        with motor.connect() as conexion:
            conexion.execute(
                text(f'DROP DATABASE IF EXISTS "{_base_temporal}" WITH (FORCE)')
            )
    finally:
        motor.dispose()


atexit.register(_eliminar_base_temporal)
