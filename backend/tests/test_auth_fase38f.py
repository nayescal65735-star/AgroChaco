"""Pruebas reales de autenticación JWT, Argon2id y control de acceso (Fase 38F).

Nota de seguridad: esta suite NO sustituye ni sobrescribe `get_current_user`.
Todas las verificaciones HTTP ejercitan el flujo real de tokens Bearer,
validación JWT y consultas contra la base PostgreSQL temporal aislada.
"""

from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient
import jwt
import pytest

from app.db.database import SessionLocal, engine
from app.db.repository import SimulationRepository
from app.db.seed_auth import provision_seed_user, provision_seed_user_from_env
from app.main import app
from app.models import Usuario
from app.services.auth_service import (
    create_access_token,
    hash_password,
    verify_password,
)


TEST_JWT_SECRET = "agrochaco-test-jwt-secret-key-32chars-minimum-2026"


@pytest.fixture()
def auth_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", TEST_JWT_SECRET)
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "60")
    assert (engine.url.database or "").startswith("agrochaco_tests_")
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


@pytest.fixture()
def client(auth_env):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db_session(auth_env):
    db = SessionLocal()
    created_emails: list[str] = []
    created_sim_ids: list[str] = []
    try:
        yield db, created_emails, created_sim_ids
    finally:
        for sim_id in created_sim_ids:
            SimulationRepository.eliminar_simulacion(db, sim_id)
        for email in created_emails:
            user = db.query(Usuario).filter(Usuario.email == email).one_or_none()
            if user is not None:
                db.delete(user)
        db.commit()
        db.close()


def _create_user(
    db,
    created_emails: list[str],
    *,
    email: str | None = None,
    password: str = "ClaveSegura2026!",
    nombre: str = "Investigador Prueba",
    is_active: bool = True,
) -> tuple[Usuario, str]:
    correo = email or f"auth_{uuid4().hex[:10]}@agrochaco.edu.bo"
    usuario = Usuario(
        email=correo,
        nombre=nombre,
        password_hash=hash_password(password),
        is_active=is_active,
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    created_emails.append(correo)
    return usuario, password


def test_password_hash_uses_argon2id_and_verifies():
    clave = "Clave_Secreta_Argon2id_2026!"
    digest = hash_password(clave)

    assert digest.startswith("$argon2id$")
    assert clave not in digest
    assert verify_password(clave, digest) is True
    assert verify_password("otra-clave", digest) is False
    assert verify_password("", digest) is False


def test_login_valid_credentials_and_me_endpoint(client: TestClient, db_session):
    db, created_emails, _ = db_session
    usuario, password = _create_user(db, created_emails, nombre="Dra. Elena Vargas")

    resp = client.post(
        "/api/auth/login",
        json={"email": f"  {usuario.email.upper()}  ", "password": password},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["token_type"] == "bearer"
    assert data["expires_in"] == 3600
    assert isinstance(data["access_token"], str) and len(data["access_token"]) > 20
    assert data["user"]["email"] == usuario.email
    assert data["user"]["name"] == "Dra. Elena Vargas"
    assert data["user"]["is_active"] is True

    me_resp = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {data['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == usuario.email


def test_login_rejects_wrong_password_and_nonexistent_user(client: TestClient, db_session):
    db, created_emails, _ = db_session
    usuario, _ = _create_user(db, created_emails)

    wrong_pwd = client.post(
        "/api/auth/login",
        json={"email": usuario.email, "password": "PasswordIncorrecta123"},
    )
    assert wrong_pwd.status_code == 401
    assert "access_token" not in wrong_pwd.json()

    unknown_user = client.post(
        "/api/auth/login",
        json={"email": "inexistente@agrochaco.edu.bo", "password": "PasswordIncorrecta123"},
    )
    assert unknown_user.status_code == 401
    assert "access_token" not in unknown_user.json()


def test_inactive_user_rejected_on_login_and_bearer_access(client: TestClient, db_session):
    db, created_emails, _ = db_session
    usuario, password = _create_user(db, created_emails, is_active=False)

    login_ok_pwd = client.post(
        "/api/auth/login",
        json={"email": usuario.email, "password": password},
    )
    assert login_ok_pwd.status_code == 403

    login_bad_pwd = client.post(
        "/api/auth/login",
        json={"email": usuario.email, "password": "wrong-password"},
    )
    assert login_bad_pwd.status_code == 401

    token, _ = create_access_token(usuario)
    me_resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 401


def test_invalid_and_expired_tokens_are_rejected(client: TestClient, db_session):
    db, created_emails, _ = db_session
    usuario, _ = _create_user(db, created_emails)

    # Token mal formado
    bad_fmt = client.get("/api/auth/me", headers={"Authorization": "Bearer no-es-un-jwt"})
    assert bad_fmt.status_code == 401

    # Token firmado con otra clave
    other_token = jwt.encode(
        {"sub": str(usuario.id), "type": "access", "iat": 1700000000, "exp": 2000000000},
        "otra-clave-secreta-diferente-de-32-caracteres",
        algorithm="HS256",
    )
    bad_sig = client.get("/api/simulations", headers={"Authorization": f"Bearer {other_token}"})
    assert bad_sig.status_code == 401

    # Token expirado
    expired_token, _ = create_access_token(usuario, expires_delta=timedelta(seconds=-10))
    exp_resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert exp_resp.status_code == 401


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/auth/me"),
        ("GET", "/api/simulations"),
        ("POST", "/api/simulations"),
        ("GET", "/api/simulations/SIM-NOAUTH/export/csv"),
        ("GET", "/api/simulations/SIM-NOAUTH/export/json"),
        ("GET", "/api/jobs/00000000-0000-0000-0000-000000000000"),
        ("GET", "/api/database/test"),
    ],
)
def test_private_endpoints_reject_missing_token(client: TestClient, method: str, path: str):
    response = client.request(method, path)
    assert response.status_code == 401


def test_health_endpoint_remains_public_for_docker(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["estado"] == "activo"
    assert response.json()["database"] == "ok"


def test_authorized_access_to_simulations_database_and_exports(client: TestClient, db_session):
    db, created_emails, created_sim_ids = db_session
    usuario, password = _create_user(db, created_emails)

    sim_id = f"SIM-AUTH-{uuid4().hex[:8].upper()}"
    SimulationRepository.crear_simulacion_con_parametros(
        db,
        {
            "id": sim_id,
            "usuario_id": usuario.id,
            "nombre": "Simulación Autenticada Export",
            "fuente_datos": "Estación Yacuiba",
            "escenario": "moderado_ssp245",
            "cantidad_escenarios": 1,
            "dias": 30,
            "estado": "completed",
            "semilla": 42,
        },
        {
            "agua_inicial": Decimal("15.00"),
            "capacidad_suelo": Decimal("100.00"),
            "umbral_hidrico": Decimal("50.00"),
            "configuracion_json": {"zone": "yacuiba", "soilType": "franco_arenoso"},
        },
    )
    created_sim_ids.append(sim_id)

    login_resp = client.post(
        "/api/auth/login",
        json={"email": usuario.email, "password": password},
    )
    assert login_resp.status_code == 200
    headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

    sims_resp = client.get("/api/simulations", headers=headers)
    assert sims_resp.status_code == 200
    assert any(s["id"] == sim_id for s in sims_resp.json()["simulations"])

    db_resp = client.get("/api/database/test", headers=headers)
    assert db_resp.status_code == 200
    assert db_resp.json()["estado"] == "conectado"
    assert "usuario" not in db_resp.json()

    csv_resp = client.get(f"/api/simulations/{sim_id}/export/csv", headers=headers)
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]

    json_resp = client.get(f"/api/simulations/{sim_id}/export/json", headers=headers)
    assert json_resp.status_code == 200
    assert json_resp.json()["id"] == sim_id


def test_seed_user_is_idempotent_and_preserves_existing_password(
    db_session, monkeypatch: pytest.MonkeyPatch
):
    db, created_emails, _ = db_session
    seed_email = f"seed_{uuid4().hex[:8]}@agrochaco.edu.bo"
    created_emails.append(seed_email)

    monkeypatch.setenv("AUTH_SEED_EMAIL", seed_email)
    monkeypatch.setenv("AUTH_SEED_PASSWORD", "ClaveInicial2026!")
    monkeypatch.setenv("AUTH_SEED_NAME", "Investigador Inicial")

    u1, creado1 = provision_seed_user_from_env(db)
    assert creado1 is True
    assert u1.password_hash.startswith("$argon2id$")
    hash_original = u1.password_hash

    # Segunda ejecución con otra contraseña en entorno NO debe sobrescribir la existente
    monkeypatch.setenv("AUTH_SEED_PASSWORD", "OtraClaveDistinta2026!")
    u2, creado2 = provision_seed_user_from_env(db)
    assert creado2 is False
    assert u2.id == u1.id
    assert u2.password_hash == hash_original
    assert verify_password("ClaveInicial2026!", u2.password_hash) is True
    assert verify_password("OtraClaveDistinta2026!", u2.password_hash) is False

    # Llamada directa idempotente
    u3, creado3 = provision_seed_user(
        db, email=f" {seed_email.upper()} ", password="TerceraClave2026!"
    )
    assert creado3 is False
    assert u3.password_hash == hash_original
