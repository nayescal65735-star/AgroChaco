from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

from app.db.database import normalizar_database_url

BACKEND_DIR = Path(__file__).resolve().parents[2]
TIMEOUT_SECONDS = float(os.getenv("AGROCHACO_SCHEMA_WAIT_SECONDS", "180"))
INTERVALO_SEGUNDOS = 2.0


def obtener_head() -> str:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option(
        "version_locations", str(BACKEND_DIR / "alembic" / "versions")
    )
    heads = ScriptDirectory.from_config(config).get_heads()
    if len(heads) != 1:
        raise RuntimeError("Las migraciones no tienen una única cabeza.")
    return heads[0]


def main() -> int:
    url = normalizar_database_url(os.getenv("DATABASE_URL"))
    if not url:
        print("DATABASE_URL no está configurada.", file=sys.stderr)
        return 1

    head = obtener_head()
    engine = create_engine(url, pool_pre_ping=True)
    deadline = time.monotonic() + TIMEOUT_SECONDS

    try:
        while True:
            version = None
            try:
                with engine.connect() as connection:
                    version = connection.execute(
                        text("SELECT version_num FROM alembic_version")
                    ).scalar_one_or_none()
            except Exception:
                version = None

            if version == head:
                return 0

            if time.monotonic() >= deadline:
                print(
                    "La base de datos no alcanzó la revisión de esquema "
                    f"esperada antes de {TIMEOUT_SECONDS:.0f} segundos.",
                    file=sys.stderr,
                )
                return 1

            time.sleep(INTERVALO_SEGUNDOS)
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
