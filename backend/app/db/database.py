import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

# Cargar las variables del archivo .env ubicado en la raíz del proyecto.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")

def normalizar_database_url(valor: str | None) -> str | None:
    if not valor:
        return valor
    if valor.startswith("postgres://"):
        return "postgresql+psycopg://" + valor[len("postgres://") :]
    if valor.startswith("postgresql://"):
        return "postgresql+psycopg://" + valor[len("postgresql://") :]
    return valor


DATABASE_URL = normalizar_database_url(os.getenv("DATABASE_URL"))

if DATABASE_URL:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)
else:
    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB"),
    )
    engine = create_engine(database_url, pool_pre_ping=True)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
