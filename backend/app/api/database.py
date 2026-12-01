import logging

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.db.database import get_db

logger = logging.getLogger("agrochaco.api.database")

router = APIRouter(
    prefix="/api/database",
    tags=["Database"],
    dependencies=[Depends(get_current_user)],
)


@router.get("/test")
def test_database(db: Session = Depends(get_db)):
    try:
        result = db.execute(
            text("SELECT current_database(), version()")
        ).fetchone()

        return {
            "estado": "conectado",
            "base_datos": result[0],
            "version": result[1],
        }

    except Exception:
        logger.exception("Error al verificar la conexión con PostgreSQL")
        return {
            "estado": "error",
            "mensaje": "No se pudo verificar la conexión con PostgreSQL.",
        }
