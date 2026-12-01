"""Pruebas multiusuario, registro y aislamiento estricto de datos (Fase 38F.2).

No sobrescribe `get_current_user`. Ejercita autenticación real con usuarios A y B,
aislamiento completo de simulaciones, trabajos, eventos, recalibraciones,
exportaciones, referencias HPC secuenciales, ejecución del worker y migraciones
010/011 + asignación histórica en bases PostgreSQL temporales aisladas.
"""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import json
import os
from pathlib import Path
import subprocess
from uuid import uuid4

from dotenv import dotenv_values
from fastapi.testclient import TestClient
import psycopg
import pytest
from sqlalchemy.engine import URL

from app.db.database import SessionLocal, engine
from app.main import app
from app.models import Simulacion, Usuario
from app.services.auth_service import verify_password
from app.workers.simulation_worker import SimulationWorker


BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
TEST_JWT_SECRET = "agrochaco-multiuser-test-secret-key-32chars-2026"


@pytest.fixture()
def multiuser_env(monkeypatch: pytest.MonkeyPatch):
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
                    sims = (
                        db.query(Simulacion)
                        .filter(Simulacion.usuario_id == user.id)
                        .all()
                    )
                    for sim in sims:
                        db.delete(sim)
                    db.flush()
                    db.delete(user)
            db.commit()


def _sim_payload(nombre: str = "Simulación Usuario A", engine_name: str = "secuencial") -> dict:
    payload = {
        "name": nombre,
        "zone": "yacuiba",
        "zoneName": "Yacuiba",
        "department": "Tarija",
        "soilType": "franco_arenoso",
        "cornVariety": "iniaf_h1",
        "plantingDate": "2026-11-20",
        "simulationDays": 30,
        "gridConfig": {"rows": 50, "cols": 50, "cellSizeMeters": 50},
        "initialMoisturePercent": 18.5,
        "droughtScenario": "moderado_ssp245",
        "engine": engine_name,
        "openmpThreads": 4 if engine_name in ("openmp", "hibrido") else None,
        "mpiProcesses": 2 if engine_name in ("mpi", "hibrido") else None,
        "nodesCount": 1 if engine_name in ("mpi", "hibrido") else None,
    }
    return payload


def _register_and_login(
    client: TestClient,
    created_emails: list[str],
    *,
    prefix: str,
    name: str,
    password: str = "ClaveSegura2026!",
) -> tuple[dict, dict[str, str]]:
    email = f"{prefix}_{uuid4().hex[:10]}@agrochaco.edu.bo"
    created_emails.append(email)
    reg = client.post(
        "/api/auth/register",
        json={"name": name, "email": f"  {email.upper()}  ", "password": password},
    )
    assert reg.status_code == 201
    data = reg.json()
    assert "password_hash" not in json.dumps(data)
    assert data["user"]["email"] == email
    assert data["user"]["is_active"] is True

    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    return data["user"], {"Authorization": f"Bearer {token}"}


def test_register_validations_duplicate_and_privilege_escalation(multiuser_env):
    client, created_emails = multiuser_env
    email = f"reg_{uuid4().hex[:10]}@agrochaco.edu.bo"
    created_emails.append(email)

    # Contraseña menor a 8 caracteres -> 422
    short_pwd = client.post(
        "/api/auth/register",
        json={"name": "Usuario Test", "email": email, "password": "1234567"},
    )
    assert short_pwd.status_code == 422

    # Nombre vacío / corto -> 422
    bad_name = client.post(
        "/api/auth/register",
        json={"name": " ", "email": email, "password": "ClaveSegura2026!"},
    )
    assert bad_name.status_code == 422

    # Intento de inyectar rol o identificador -> 422 (extra="forbid")
    extra_fields = client.post(
        "/api/auth/register",
        json={
            "name": "Usuario Test",
            "email": email,
            "password": "ClaveSegura2026!",
            "role": "admin",
            "id": 999,
            "is_active": False,
        },
    )
    assert extra_fields.status_code == 422

    # Registro válido -> 201 y Argon2id en BD
    ok = client.post(
        "/api/auth/register",
        json={"name": "Ana Chaco", "email": email, "password": "ClaveSegura2026!"},
    )
    assert ok.status_code == 201
    body = ok.json()
    assert "password_hash" not in json.dumps(body)
    assert body["user"]["email"] == email

    with SessionLocal() as db:
        usuario_db = db.query(Usuario).filter(Usuario.email == email).one()
        assert usuario_db.password_hash.startswith("$argon2id$")
        assert verify_password("ClaveSegura2026!", usuario_db.password_hash) is True
        assert usuario_db.is_active is True

    # Correo duplicado (incluso en mayúsculas) -> 409
    dup = client.post(
        "/api/auth/register",
        json={"name": "Ana Clon", "email": email.upper(), "password": "OtraClave2026!"},
    )
    assert dup.status_code == 409

    # Registros concurrentes del mismo correo -> exactamente 1 éxito (201) y el resto 409
    concurrent_email = f"conc_{uuid4().hex[:10]}@agrochaco.edu.bo"
    created_emails.append(concurrent_email)

    def _attempt():
        with TestClient(app) as c:
            return c.post(
                "/api/auth/register",
                json={
                    "name": "Concurrente",
                    "email": concurrent_email,
                    "password": "ClaveSegura2026!",
                },
            ).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(lambda _: _attempt(), range(4)))
    assert sorted(statuses) == [201, 409, 409, 409]


def test_isolation_between_users_a_and_b_across_all_endpoints(multiuser_env):
    client, created_emails = multiuser_env
    user_a, headers_a = _register_and_login(
        client, created_emails, prefix="user_a", name="Usuario A"
    )
    user_b, headers_b = _register_and_login(
        client, created_emails, prefix="user_b", name="Usuario B"
    )

    # Intento del cliente de enviar usuario_id en creación -> rechazado (extra="forbid")
    bad_create = client.post(
        "/api/simulations",
        headers=headers_a,
        json={**_sim_payload("Inyección Propietario"), "usuario_id": int(user_b["id"])},
    )
    assert bad_create.status_code == 422

    # Usuario A crea una simulación -> asignada automáticamente a A
    create_a = client.post(
        "/api/simulations",
        headers=headers_a,
        json=_sim_payload("Simulación Privada de A"),
    )
    assert create_a.status_code == 201
    sim_a_id = create_a.json()["id"]

    with SessionLocal() as db:
        sim_db = db.get(Simulacion, sim_a_id)
        assert sim_db is not None
        assert sim_db.usuario_id == int(user_a["id"])

    # Usuario B tiene historial vacío
    list_b = client.get("/api/simulations", headers=headers_b)
    assert list_b.status_code == 200
    assert list_b.json() == {"total": 0, "simulations": []}

    # Usuario A sí ve su simulación
    list_a = client.get("/api/simulations", headers=headers_a)
    assert list_a.status_code == 200
    assert list_a.json()["total"] == 1
    assert list_a.json()["simulations"][0]["id"] == sim_a_id

    # Usuario A encola trabajo
    exec_a = client.post(f"/api/simulations/{sim_a_id}/execute", headers=headers_a)
    assert exec_a.status_code == 202
    job_a_id = exec_a.json()["job_id"]

    # Usuario B NO puede consultar, eliminar, ejecutar, recalibrar, exportar ni ver/cancelar trabajos de A
    assert client.get(f"/api/simulations/{sim_a_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/simulations/{sim_a_id}", headers=headers_b).status_code == 404
    assert client.post(f"/api/simulations/{sim_a_id}/execute", headers=headers_b).status_code == 404
    assert (
        client.post(
            f"/api/simulations/{sim_a_id}/recalibrate",
            headers=headers_b,
            json={"initialMoisturePercent": 15.0, "soilType": "franco_arenoso", "motivo": "Intento ajeno"},
        ).status_code
        == 404
    )
    assert client.get(f"/api/simulations/{sim_a_id}/export/csv", headers=headers_b).status_code == 404
    assert client.get(f"/api/simulations/{sim_a_id}/export/json", headers=headers_b).status_code == 404
    assert client.get(f"/api/jobs/{job_a_id}", headers=headers_b).status_code == 404
    assert client.post(f"/api/jobs/{job_a_id}/cancel", headers=headers_b).status_code == 404

    # Usuario A conserva acceso a su simulación, trabajo, exportación y cancelación
    assert client.get(f"/api/simulations/{sim_a_id}", headers=headers_a).status_code == 200
    assert client.get(f"/api/jobs/{job_a_id}", headers=headers_a).status_code == 200
    assert client.get(f"/api/simulations/{sim_a_id}/export/csv", headers=headers_a).status_code == 200
    assert client.get(f"/api/simulations/{sim_a_id}/export/json", headers=headers_a).status_code == 200
    cancel_a = client.post(f"/api/jobs/{job_a_id}/cancel", headers=headers_a)
    assert cancel_a.status_code == 200
    assert cancel_a.json()["status"] == "canceled"

    # Usuario A sí puede eliminar su simulación al final
    assert client.delete(f"/api/simulations/{sim_a_id}", headers=headers_a).status_code == 200
    assert client.get(f"/api/simulations/{sim_a_id}", headers=headers_a).status_code == 404


def test_sequential_hpc_references_and_worker_execution_isolated(multiuser_env, tmp_path: Path):
    client, created_emails = multiuser_env
    _, headers_a = _register_and_login(
        client, created_emails, prefix="hpc_a", name="Investigador A"
    )
    _, headers_b = _register_and_login(
        client, created_emails, prefix="hpc_b", name="Investigador B"
    )

    # A crea referencia secuencial y la ejecuta con el worker real sin token de usuario
    sim_a_seq_id = client.post(
        "/api/simulations",
        headers=headers_a,
        json=_sim_payload("A Secuencial", "secuencial"),
    ).json()["id"]
    job_a_seq_id = client.post(
        f"/api/simulations/{sim_a_seq_id}/execute", headers=headers_a
    ).json()["job_id"]

    script_motor = tmp_path / "motor_stub.py"
    script_motor.write_text(
        (
            "import argparse, json\n"
            "p = argparse.ArgumentParser()\n"
            "p.add_argument('--config', required=True)\n"
            "p.add_argument('--output', required=True)\n"
            "args = p.parse_args()\n"
            "cfg = json.load(open(args.config))\n"
            "t = 2.0 if cfg.get('engine') == 'secuencial' else 0.5\n"
            "out = {\n"
            "  'status': 'completed', 'averageCWSI': 0.25, 'soilMoistureFinalPercent': 16.0,\n"
            "  'waterDeficitMm': 12.0, 'yieldLossPercent': 4.5, 'executionTimeSeconds': t,\n"
            "  'progressPercent': 100, 'currentDay': 30,\n"
            "  'modelVersion': 'test-1.0.0',\n"
            "  'executionEnvironment': {'mode': 'local', 'observed': {'hosts': ['host-a'], 'nodeKind': 'local-process'}},\n"
            "  'timelineData': [{'day': 1, 'cwsi': 0.25, 'soilMoisture': 16.0}]\n"
            "}\n"
            "json.dump(out, open(args.output, 'w'))\n"
        ),
        encoding="utf-8",
    )

    def _build_cmd(*, executable_path: Path, config_path: Path, output_path: Path, **_kwargs) -> list[str]:
        return [
            str(BACKEND_DIR / "venv/bin/python"),
            str(executable_path),
            "--config",
            str(config_path),
            "--output",
            str(output_path),
        ]

    (tmp_path / "tmp").mkdir(exist_ok=True)
    worker = SimulationWorker(
        SessionLocal,
        worker_id="worker-multiuser-test",
        temp_dir=tmp_path / "tmp",
        results_root=tmp_path / "results",
        command_builder=_build_cmd,
        executable_resolver=lambda _eng: script_motor,
        heartbeat_interval=0.05,
        poll_interval=0.05,
    )
    worker.run(job_a_seq_id)

    detail_a_seq = client.get(f"/api/simulations/{sim_a_seq_id}", headers=headers_a).json()
    assert detail_a_seq["status"] == "completed"

    # B crea simulación OpenMP con la MISMA configuración física que A y la ejecuta con el worker
    sim_b_omp_id = client.post(
        "/api/simulations",
        headers=headers_b,
        json=_sim_payload("B OpenMP", "openmp"),
    ).json()["id"]
    job_b_omp_id = client.post(
        f"/api/simulations/{sim_b_omp_id}/execute", headers=headers_b
    ).json()["job_id"]
    worker.run(job_b_omp_id)

    detail_b_omp = client.get(f"/api/simulations/{sim_b_omp_id}", headers=headers_b).json()
    assert detail_b_omp["status"] == "completed"
    # B NO debe usar la referencia secuencial privada de A
    assert detail_b_omp["referenceSimulationId"] is None
    assert detail_b_omp["speedup"] is None
    assert detail_b_omp["efficiency"] is None

    # A crea simulación OpenMP propia -> SÍ usa su propia referencia secuencial
    sim_a_omp_id = client.post(
        "/api/simulations",
        headers=headers_a,
        json=_sim_payload("A OpenMP", "openmp"),
    ).json()["id"]
    job_a_omp_id = client.post(
        f"/api/simulations/{sim_a_omp_id}/execute", headers=headers_a
    ).json()["job_id"]
    worker.run(job_a_omp_id)

    detail_a_omp = client.get(f"/api/simulations/{sim_a_omp_id}", headers=headers_a).json()
    assert detail_a_omp["status"] == "completed"
    assert detail_a_omp["referenceSimulationId"] == sim_a_seq_id
    assert detail_a_omp["speedup"] == pytest.approx(4.0)
    assert detail_a_omp["efficiency"] == pytest.approx(1.0)


def test_migrations_010_011_fresh_install_and_existing_historical_db():
    cfg = dotenv_values(PROJECT_ROOT / ".env")
    host = cfg.get("POSTGRES_HOST", "localhost")
    port = int(cfg.get("POSTGRES_PORT", "5432"))
    user = cfg.get("POSTGRES_USER", "agrochaco_user")
    password = cfg["POSTGRES_PASSWORD"]

    def _admin():
        return psycopg.connect(
            host=host, port=port, dbname="postgres", user=user, password=password, autocommit=True
        )

    def _run_cmd(cmd: list[str], env: dict[str, str], expect_fail: bool = False):
        res = subprocess.run(cmd, cwd=BACKEND_DIR, env=env, text=True, capture_output=True)
        if expect_fail:
            assert res.returncode != 0
        elif res.returncode != 0:
            raise RuntimeError(f"{cmd} falló:\n{res.stderr}\n{res.stdout}")
        return res

    # 1. Instalación nueva (sin simulaciones históricas) -> upgrade head directo funciona
    db_fresh = f"agrochaco_fresh_{uuid4().hex[:8]}"
    db_legacy = f"agrochaco_legacy_{uuid4().hex[:8]}"

    with _admin() as conn:
        conn.execute(f'CREATE DATABASE "{db_fresh}"')
        conn.execute(f'CREATE DATABASE "{db_legacy}"')

    try:
        fresh_url = URL.create(
            "postgresql+psycopg",
            username=user,
            password=password,
            host=host,
            port=port,
            database=db_fresh,
        ).render_as_string(hide_password=False)
        env_fresh = os.environ.copy()
        env_fresh["DATABASE_URL"] = fresh_url

        _run_cmd([str(BACKEND_DIR / "venv/bin/alembic"), "upgrade", "head"], env_fresh)
        cur = _run_cmd([str(BACKEND_DIR / "venv/bin/alembic"), "current"], env_fresh)
        assert "(head)" in cur.stdout

        # 2. Base existente con simulaciones históricas antes de existir usuario semilla
        legacy_url = URL.create(
            "postgresql+psycopg",
            username=user,
            password=password,
            host=host,
            port=port,
            database=db_legacy,
        ).render_as_string(hide_password=False)
        env_legacy = os.environ.copy()
        env_legacy["DATABASE_URL"] = legacy_url
        env_legacy["AUTH_SEED_EMAIL"] = "owner.legacy@agrochaco.edu.bo"
        env_legacy["AUTH_SEED_PASSWORD"] = "SeedLegacy2026!"
        env_legacy["AUTH_SEED_NAME"] = "Propietario Histórico"

        # Llegar a 008 (estado previo a usuarios/auth) e insertar simulación histórica con resultado y evento
        _run_cmd([str(BACKEND_DIR / "venv/bin/alembic"), "upgrade", "008_referencia_hpc"], env_legacy)
        with psycopg.connect(
            host=host, port=port, dbname=db_legacy, user=user, password=password
        ) as conn:
            conn.execute(
                "INSERT INTO simulaciones (id, nombre, fuente_datos, escenario, dias, estado) "
                "VALUES ('SIM-LEG-01', 'Histórica Pre-Auth', 'SENAMHI', 'historico', 30, 'completed')"
            )
            conn.execute(
                "INSERT INTO parametros "
                "(simulacion_id, agua_inicial, capacidad_suelo, umbral_hidrico, configuracion_json) "
                "VALUES ('SIM-LEG-01', 15.00, 103.00, 51.50, '{\"soilType\":\"franco_arenoso\"}')"
            )
            conn.execute(
                "INSERT INTO resultados "
                "(simulacion_id, deficit_medio, deficit_maximo, agua_final_media, agua_minima, escenarios_con_deficit) "
                "VALUES ('SIM-LEG-01', 0.2500, 0.5000, 42.00, 15.00, 1)"
            )
            conn.execute(
                "INSERT INTO eventos_ejecucion (simulacion_id, nivel, mensaje) "
                "VALUES ('SIM-LEG-01', 'INFO', 'Evento histórico preservado')"
            )
            conn.commit()

        # Aplicar hasta 010 -> funciona sin borrar datos
        _run_cmd(
            [str(BACKEND_DIR / "venv/bin/alembic"), "upgrade", "010_simulaciones_usuario_id"],
            env_legacy,
        )

        # Intentar asignar SIN usuario semilla -> se detiene con mensaje claro
        fail_assign = _run_cmd(
            [str(BACKEND_DIR / "venv/bin/python"), "-m", "app.db.assign_historical_simulations"],
            env_legacy,
            expect_fail=True,
        )
        assert "No existe un usuario activo autorizado" in fail_assign.stderr

        # Intentar aplicar 011 SIN asignar registros históricos -> se detiene con mensaje claro
        fail_011 = _run_cmd(
            [str(BACKEND_DIR / "venv/bin/alembic"), "upgrade", "head"],
            env_legacy,
            expect_fail=True,
        )
        assert "simulaciones históricas sin usuario_id asignado" in fail_011.stderr

        # Aprovisionar usuario semilla -> asignar registros históricos -> aplicar 011 (head)
        _run_cmd([str(BACKEND_DIR / "venv/bin/python"), "-m", "app.db.seed_auth"], env_legacy)
        ok_assign = _run_cmd(
            [str(BACKEND_DIR / "venv/bin/python"), "-m", "app.db.assign_historical_simulations"],
            env_legacy,
        )
        assert "1. Registros pendientes sin propietario: 0." in ok_assign.stdout

        _run_cmd(
            [str(BACKEND_DIR / "venv/bin/alembic"), "upgrade", "011_usuario_id_not_null"],
            env_legacy,
        )
        cur_legacy = _run_cmd([str(BACKEND_DIR / "venv/bin/alembic"), "current"], env_legacy)
        assert "011_usuario_id_not_null" in cur_legacy.stdout

        # Verificar conservación íntegra de registros y NOT NULL
        with psycopg.connect(
            host=host, port=port, dbname=db_legacy, user=user, password=password
        ) as conn:
            row = conn.execute(
                "SELECT s.usuario_id, u.email, r.deficit_medio, e.mensaje, "
                "c.is_nullable "
                "FROM simulaciones s "
                "JOIN usuarios u ON u.id = s.usuario_id "
                "JOIN resultados r ON r.simulacion_id = s.id "
                "JOIN eventos_ejecucion e ON e.simulacion_id = s.id "
                "JOIN information_schema.columns c "
                "  ON c.table_name = 'simulaciones' AND c.column_name = 'usuario_id' "
                "WHERE s.id = 'SIM-LEG-01'"
            ).fetchone()
            assert row is not None
            assert row[1] == "owner.legacy@agrochaco.edu.bo"
            assert row[2] == Decimal("0.2500")
            assert row[3] == "Evento histórico preservado"
            assert row[4] == "NO"
    finally:
        with _admin() as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{db_fresh}" WITH (FORCE)')
            conn.execute(f'DROP DATABASE IF EXISTS "{db_legacy}" WITH (FORCE)')
