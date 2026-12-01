"""Pruebas de catálogos PostgreSQL, endpoints autenticados y validación (Fases 38G-38H)."""

from decimal import Decimal
import os
from pathlib import Path
import subprocess
from uuid import uuid4

from dotenv import dotenv_values
from fastapi.testclient import TestClient
import psycopg
import pytest
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from app.api.catalogs import (
    MOTOR_SCENARIO_IDS,
    MOTOR_SOIL_IDS,
    MOTOR_VARIETY_IDS,
    MOTOR_ZONE_IDS,
)
from app.db.database import SessionLocal, engine
from app.db.seed_catalogs import seed_catalogs
from app.main import app
from app.models import (
    Base,
    EscenarioSequia,
    Simulacion,
    TipoSuelo,
    Usuario,
    VariedadMaiz,
    ZonaGeografica,
)


BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
TEST_JWT_SECRET = "agrochaco-catalogs-test-secret-32chars-minimum-2026"


@pytest.fixture()
def auth_client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", TEST_JWT_SECRET)
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "60")
    assert (engine.url.database or "").startswith("agrochaco_tests_")
    app.dependency_overrides.clear()

    created_emails: list[str] = []
    try:
        with TestClient(app) as client:
            yield client, created_emails
    finally:
        app.dependency_overrides.clear()
        with SessionLocal() as db:
            for email in created_emails:
                user = db.query(Usuario).filter(Usuario.email == email).one_or_none()
                if user is not None:
                    for sim in db.query(Simulacion).filter(Simulacion.usuario_id == user.id).all():
                        db.delete(sim)
                    db.flush()
                    db.delete(user)
            db.commit()


def _crear_y_autenticar(
    client: TestClient, created_emails: list[str], prefix: str
) -> tuple[dict, dict[str, str]]:
    email = f"{prefix}_{uuid4().hex[:8]}@agrochaco.edu.bo"
    created_emails.append(email)
    reg = client.post(
        "/api/auth/register",
        json={"name": f"Investigador {prefix}", "email": email, "password": "ClaveSegura2026!"},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "ClaveSegura2026!"},
    )
    assert login.status_code == 200
    return reg.json()["user"], {"Authorization": f"Bearer {login.json()['access_token']}"}


def _payload(
    *,
    zone: str = "yacuiba",
    zone_name: str = "Yacuiba",
    department: str = "Tarija",
    soil: str = "franco_arenoso",
    variety: str = "chaco_01_criollo",
    scenario: str = "sequia_recente_2023",
    moisture: float = 16.0,
    engine_name: str = "secuencial",
) -> dict:
    return {
        "name": f"Simulación Catálogo {engine_name}",
        "zone": zone,
        "zoneName": zone_name,
        "department": department,
        "soilType": soil,
        "cornVariety": variety,
        "plantingDate": "2026-11-20",
        "simulationDays": 120,
        "gridConfig": {"rows": 50, "cols": 50, "cellSizeMeters": 50},
        "initialMoisturePercent": moisture,
        "droughtScenario": scenario,
        "engine": engine_name,
        "openmpThreads": 4 if engine_name in ("openmp", "hibrido") else None,
        "mpiProcesses": 2 if engine_name in ("mpi", "hibrido") else None,
        "nodesCount": 1 if engine_name in ("mpi", "hibrido") else None,
    }


def test_seed_catalogs_is_idempotent_and_matches_motor_identifiers():
    sqlite_engine = create_engine("sqlite:///:memory:")

    @event.listens_for(sqlite_engine, "connect")
    def _fk(dbapi_conn, _rec):
        c = dbapi_conn.cursor()
        c.execute("PRAGMA foreign_keys=ON")
        c.close()

    Base.metadata.create_all(sqlite_engine)
    fabrica = sessionmaker(bind=sqlite_engine)
    with fabrica() as db:
        primera = seed_catalogs(db)
        assert primera == {"zonas": 6, "suelos": 4, "variedades": 4, "escenarios": 4}
        assert sum(primera.values()) == 18

        segunda = seed_catalogs(db)
        assert segunda == {"zonas": 0, "suelos": 0, "variedades": 0, "escenarios": 0}

        zonas_ids = {z.id for z in db.query(ZonaGeografica).all()}
        suelos_ids = {s.id for s in db.query(TipoSuelo).all()}
        variedades_ids = {v.id for v in db.query(VariedadMaiz).all()}
        escenarios_ids = {e.id for e in db.query(EscenarioSequia).all()}

        assert zonas_ids == MOTOR_ZONE_IDS
        assert suelos_ids == MOTOR_SOIL_IDS
        assert variedades_ids == MOTOR_VARIETY_IDS
        assert escenarios_ids == MOTOR_SCENARIO_IDS
        assert "sequia_recente_2023" in escenarios_ids
    sqlite_engine.dispose()


def test_catalog_endpoints_require_auth_filter_geography_and_share_across_users(auth_client):
    client, created_emails = auth_client

    for path in (
        "/api/catalogs/zones",
        "/api/catalogs/soils",
        "/api/catalogs/varieties",
        "/api/catalogs/scenarios",
    ):
        assert client.get(path).status_code == 401
        assert client.post(path, json={}).status_code in (401, 404, 405)

    _, headers_a = _crear_y_autenticar(client, created_emails, "cat_a")
    _, headers_b = _crear_y_autenticar(client, created_emails, "cat_b")

    # Usuarios A y B comparten los mismos catálogos
    zones_a = client.get("/api/catalogs/zones", headers=headers_a).json()
    zones_b = client.get("/api/catalogs/zones", headers=headers_b).json()
    assert zones_a["total"] == 6
    assert zones_a == zones_b
    assert zones_a["departments"] == ["Chuquisaca", "Santa Cruz", "Tarija"]

    # Filtrado geográfico por departamento
    tarija = client.get("/api/catalogs/zones?department=Tarija", headers=headers_a).json()
    assert tarija["total"] == 3
    assert {z["id"] for z in tarija["zones"]} == {"yacuiba", "villamontes", "carapari"}

    scz = client.get("/api/catalogs/zones?department=Santa Cruz", headers=headers_b).json()
    assert scz["total"] == 2
    assert {z["id"] for z in scz["zones"]} == {"charagua", "boyuibe"}

    chq = client.get("/api/catalogs/zones?department=Chuquisaca", headers=headers_b).json()
    assert chq["total"] == 1
    assert chq["zones"][0]["id"] == "machareti"

    # Suelos, variedades y escenarios
    soils = client.get("/api/catalogs/soils", headers=headers_a).json()
    assert soils["total"] == 4
    varieties = client.get("/api/catalogs/varieties", headers=headers_a).json()
    assert varieties["total"] == 4
    scenarios = client.get("/api/catalogs/scenarios", headers=headers_a).json()
    assert scenarios["total"] == 4
    assert any(s["id"] == "sequia_recente_2023" for s in scenarios["scenarios"])

    # No existen endpoints administrativos CRUD
    assert client.post("/api/catalogs/zones", headers=headers_a, json={}).status_code == 405
    assert client.delete("/api/catalogs/zones/yacuiba", headers=headers_a).status_code == 404


def test_simulation_validation_rejects_invalid_or_inactive_catalogs_and_keeps_isolation(auth_client):
    client, created_emails = auth_client
    _, headers_a = _crear_y_autenticar(client, created_emails, "sim_a")
    _, headers_b = _crear_y_autenticar(client, created_emails, "sim_b")

    # Identificador inexistente -> 422
    assert (
        client.post(
            "/api/simulations",
            headers=headers_a,
            json=_payload(zone="zona_inexistente"),
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/simulations",
            headers=headers_a,
            json=_payload(scenario="sequia_reciente_2023"),
        ).status_code
        == 422
    )

    # Discrepancia departamento vs zona -> 422
    mismatch = client.post(
        "/api/simulations",
        headers=headers_a,
        json=_payload(zone="yacuiba", zone_name="Yacuiba", department="Santa Cruz"),
    )
    assert mismatch.status_code == 422

    # Registro inactivo en PostgreSQL -> 422 (luego se restaura a activo=True)
    with SessionLocal() as db:
        variedad = db.get(VariedadMaiz, "pioneer_30f35")
        assert variedad is not None
        variedad.activo = False
        db.commit()
    try:
        inactive_resp = client.post(
            "/api/simulations",
            headers=headers_a,
            json=_payload(variety="pioneer_30f35"),
        )
        assert inactive_resp.status_code == 422
    finally:
        with SessionLocal() as db:
            variedad = db.get(VariedadMaiz, "pioneer_30f35")
            variedad.activo = True
            db.commit()

    # Creación válida en las 4 modalidades HPC y preservación de aislamiento entre A y B
    created_ids: list[str] = []
    for modo in ("secuencial", "openmp", "mpi", "hibrido"):
        res = client.post(
            "/api/simulations",
            headers=headers_a,
            json=_payload(engine_name=modo),
        )
        assert res.status_code == 201
        created_ids.append(res.json()["id"])

    assert client.get("/api/simulations", headers=headers_a).json()["total"] == 4
    assert client.get("/api/simulations", headers=headers_b).json()["total"] == 0
    for sim_id in created_ids:
        assert client.get(f"/api/simulations/{sim_id}", headers=headers_b).status_code == 404


def test_migration_012_in_isolated_postgres_preserves_historical_simulations():
    cfg = dotenv_values(PROJECT_ROOT / ".env")
    host = cfg.get("POSTGRES_HOST", "localhost")
    port = int(cfg.get("POSTGRES_PORT", "5432"))
    user = cfg.get("POSTGRES_USER", "agrochaco_user")
    password = cfg["POSTGRES_PASSWORD"]

    db_tmp = f"agrochaco_mig012_{uuid4().hex[:8]}"

    def _admin():
        return psycopg.connect(
            host=host, port=port, dbname="postgres", user=user, password=password, autocommit=True
        )

    def _run_alembic(*args: str, env: dict[str, str]):
        res = subprocess.run(
            [str(BACKEND_DIR / "venv/bin/alembic"), *args],
            cwd=BACKEND_DIR,
            env=env,
            text=True,
            capture_output=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"alembic {args} falló:\n{res.stderr}\n{res.stdout}")
        return res

    with _admin() as conn:
        conn.execute(f'CREATE DATABASE "{db_tmp}"')

    try:
        db_url = URL.create(
            "postgresql+psycopg",
            username=user,
            password=password,
            host=host,
            port=port,
            database=db_tmp,
        ).render_as_string(hide_password=False)
        env = os.environ.copy()
        env["DATABASE_URL"] = db_url

        # Llegar a 011 y sembrar un usuario + simulación histórica (conservada tras 012)
        _run_alembic("upgrade", "011_usuario_id_not_null", env=env)
        with psycopg.connect(
            host=host, port=port, dbname=db_tmp, user=user, password=password
        ) as conn:
            conn.execute(
                "INSERT INTO usuarios (email, nombre, password_hash) "
                "VALUES ('hist@agrochaco.edu.bo', 'Hist', '$argon2id$v=19$m=65536,t=3,p=4$x$y')"
            )
            uid = conn.execute(
                "SELECT id FROM usuarios WHERE email = 'hist@agrochaco.edu.bo'"
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO simulaciones (id, usuario_id, nombre, fuente_datos, escenario, dias, estado) "
                "VALUES ('SIM-HIST-012', %s, 'Histórica 012', 'SENAMHI', 'historico', 30, 'completed')",
                (uid,),
            )
            conn.commit()

        # Aplicar 012 (head)
        _run_alembic("upgrade", "head", env=env)
        cur = _run_alembic("current", env=env)
        assert "012_catalogos_agricolas (head)" in cur.stdout

        eng = create_engine(db_url)
        insp = inspect(eng)
        tablas = set(insp.get_table_names())
        assert {
            "zonas_geograficas",
            "tipos_suelo",
            "variedades_maiz",
            "escenarios_sequia",
        }.issubset(tablas)
        eng.dispose()

        with psycopg.connect(
            host=host, port=port, dbname=db_tmp, user=user, password=password
        ) as conn:
            counts = [
                conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                for t in ("zonas_geograficas", "tipos_suelo", "variedades_maiz", "escenarios_sequia")
            ]
            assert counts == [6, 4, 4, 4]
            sim_count = conn.execute(
                "SELECT COUNT(*) FROM simulaciones WHERE id = 'SIM-HIST-012'"
            ).fetchone()[0]
            assert sim_count == 1

        # Verificar seed_catalogs idempotente sobre base migrada
        res_seed = subprocess.run(
            [str(BACKEND_DIR / "venv/bin/python"), "-m", "app.db.seed_catalogs"],
            cwd=BACKEND_DIR,
            env=env,
            text=True,
            capture_output=True,
        )
        assert res_seed.returncode == 0
        assert "Registros nuevos: 0" in res_seed.stdout

        # Verificar downgrade 012 -> 011 y re-upgrade 011 -> 012 conservando la simulación histórica
        _run_alembic("downgrade", "011_usuario_id_not_null", env=env)
        _run_alembic("upgrade", "012_catalogos_agricolas", env=env)
        with psycopg.connect(
            host=host, port=port, dbname=db_tmp, user=user, password=password
        ) as conn:
            assert (
                conn.execute(
                    "SELECT COUNT(*) FROM simulaciones WHERE id = 'SIM-HIST-012'"
                ).fetchone()[0]
                == 1
            )
    finally:
        with _admin() as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{db_tmp}" WITH (FORCE)')
