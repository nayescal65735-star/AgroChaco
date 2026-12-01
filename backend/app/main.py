import logging
import os

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.auth import router as auth_router
from app.api.catalogs import router as catalogs_router
from app.api.database import router as database_router
from app.api.simulations import jobs_router, router as simulations_router
from app.db.database import get_db

logger = logging.getLogger("agrochaco.api")

app = FastAPI(
    title="AgroChaco API",
    description="API del simulador paralelo y distribuido de estrés hídrico en cultivos de maíz.",
    version="1.0.0",
)


def _origenes_cors() -> list[str]:
    configurados = os.getenv("CORS_ALLOW_ORIGINS")
    if configurados:
        return [origen.strip() for origen in configurados.split(",") if origen.strip()]
    return [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_origenes_cors(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def error_no_controlado(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Error no controlado en %s", request.url.path, exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Error interno del servidor."},
    )


@app.get("/")
def inicio():
    return {
        "proyecto": "AgroChaco",
        "mensaje": "Backend funcionando correctamente",
        "version": "1.0.0",
    }

@app.get("/api/health")
def health(response: Response, db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1")).scalar_one()
    except Exception:
        logger.exception("La verificación de salud de PostgreSQL falló")
        response.status_code = 503
        return {
            "estado": "degradado",
            "servicio": "AgroChaco API",
            "database": "unavailable",
        }
    return {
        "estado": "activo",
        "servicio": "AgroChaco API",
        "database": "ok",
    }

app.include_router(auth_router)
app.include_router(catalogs_router)
app.include_router(database_router)
app.include_router(simulations_router)
app.include_router(jobs_router)
