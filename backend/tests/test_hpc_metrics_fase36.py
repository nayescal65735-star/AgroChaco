"""Pruebas Fase 36: cálculo automático, comparabilidad y procedencia HPC."""

from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.repository import SimulationRepository
from app.models import Rendimiento, Resultado, Simulacion
from app.services.motor_service import MotorService

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://agrochaco_user:agrochaco_dev_2026@localhost:5432/agrochaco",
)


@pytest.fixture(scope="module")
def db_engine():
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture(scope="function")
def db_session(db_engine):
    conn = db_engine.connect()
    tx = conn.begin()
    session = Session(bind=conn)
    yield session
    session.close()
    tx.rollback()
    conn.close()


def _config(**overrides):
    base = {
        "zone": "yacuiba",
        "soilType": "franco_arenoso",
        "cornVariety": "chaco_01_criollo",
        "plantingDate": "2026-10-15",
        "initialMoisturePercent": 18.5,
        "droughtScenario": "historico",
        "simulationDays": 120,
        "gridConfig": {"rows": 10, "cols": 10, "cellSizeMeters": 50},
        "engine": "secuencial",
        "modelVersion": "test-1.0.0",
    }
    base.update(overrides)
    return base


def _crear_sim(session, sim_id, *, config, estado="completed", es_demo=False):
    sim = SimulationRepository.crear_simulacion_con_parametros(
        session,
        {
            "id": sim_id,
            "nombre": f"Sim {sim_id}",
            "fuente_datos": "test",
            "escenario": config["droughtScenario"],
            "cantidad_escenarios": 1,
            "dias": config["simulationDays"],
            "estado": estado,
            "es_demo": es_demo,
        },
        {
            "agua_inicial": Decimal(str(config["initialMoisturePercent"])),
            "capacidad_suelo": Decimal("103.00"),
            "umbral_hidrico": Decimal("51.50"),
            "configuracion_json": config,
        },
    )
    return sim


def _resultado_motor(sim_id, config, *, tiempo, engine, speedup=None, efficiency=None, env=None):
    return {
        "simulation_id": sim_id,
        "engine": engine,
        "status": "completed",
        "archivo_detalle": f"results/simulations/{sim_id}.json",
        "output_data": {
            "averageCWSI": 0.2,
            "soilMoistureFinalPercent": 15.0,
            "waterDeficitMm": 10.0,
            "yieldLossPercent": 5.0,
            "executionTimeSeconds": tiempo,
            "speedup": speedup,
            "efficiency": efficiency,
            "config": {"modelVersion": config.get("modelVersion", "test-1.0.0")},
            "executionEnvironment": env or {"mode": "local", "observed": {"hosts": ["host-a"], "nodeKind": "local-process"}},
            "timelineData": [{"day": 1, "cwsi": 0.2, "soilMoisture": 15.0}],
        },
    }


def _persistir(session, sim_id, config, **kwargs):
    MotorService.persistir_resultados_en_db(
        db=session,
        simulation_id=sim_id,
        config_dict=config,
        resultado_ejecucion=_resultado_motor(sim_id, config, **kwargs),
        commit=False,
    )
    session.flush()
    return session.execute(select(Rendimiento).where(Rendimiento.simulacion_id == sim_id)).scalar_one()


def test_secuencial_autorreferencia(db_session):
    sim_id = f"SIM-T1-{uuid4().hex[:6].upper()}"
    cfg = _config(engine="secuencial")
    _crear_sim(db_session, sim_id, config=cfg)
    r = _persistir(db_session, sim_id, cfg, tiempo=10.0, engine="secuencial", speedup=99, efficiency=99)
    assert r.speedup == Decimal("1.0000")
    assert r.eficiencia == Decimal("1.0000")
    assert r.referencia_simulacion_id == sim_id
    assert r.referencia_tiempo_segundos == Decimal("10.000000000")


def test_paralelo_con_referencia_comparable(db_session):
    t1 = f"SIM-T1-{uuid4().hex[:6].upper()}"
    tp = f"SIM-TP-{uuid4().hex[:6].upper()}"
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine="openmp", openmpThreads=4)
    _crear_sim(db_session, t1, config=cfg_t1)
    _persistir(db_session, t1, cfg_t1, tiempo=10.0, engine="secuencial")
    _crear_sim(db_session, tp, config=cfg_p)
    r = _persistir(db_session, tp, cfg_p, tiempo=2.5, engine="openmp")
    assert r.speedup == Decimal("4.0000")
    assert r.eficiencia == Decimal("1.0000")
    assert r.referencia_simulacion_id == t1


def test_speedup_menor_1_y_eficiencia_baja(db_session):
    t1 = f"SIM-T1-{uuid4().hex[:6].upper()}"
    tp = f"SIM-TP-{uuid4().hex[:6].upper()}"
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine="openmp", openmpThreads=4)
    _crear_sim(db_session, t1, config=cfg_t1)
    _persistir(db_session, t1, cfg_t1, tiempo=2.0, engine="secuencial")
    _crear_sim(db_session, tp, config=cfg_p)
    r = _persistir(db_session, tp, cfg_p, tiempo=4.0, engine="openmp")
    assert r.speedup == Decimal("0.5000")
    assert r.eficiencia == Decimal("0.1250")


def test_eficiencia_mayor_100(db_session):
    t1 = f"SIM-T1-{uuid4().hex[:6].upper()}"
    tp = f"SIM-TP-{uuid4().hex[:6].upper()}"
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine="openmp", openmpThreads=2)
    _crear_sim(db_session, t1, config=cfg_t1)
    _persistir(db_session, t1, cfg_t1, tiempo=10.0, engine="secuencial")
    _crear_sim(db_session, tp, config=cfg_p)
    r = _persistir(db_session, tp, cfg_p, tiempo=4.0, engine="openmp")
    assert r.speedup == Decimal("2.5000")
    assert r.eficiencia == Decimal("1.2500")


def test_referencia_incompatible_da_null(db_session):
    t1 = f"SIM-T1-{uuid4().hex[:6].upper()}"
    tp = f"SIM-TP-{uuid4().hex[:6].upper()}"
    cfg_t1 = _config(engine="secuencial", soilType="arcilloso")
    cfg_p = _config(engine="openmp", openmpThreads=4, soilType="franco_arenoso")
    _crear_sim(db_session, t1, config=cfg_t1)
    _persistir(db_session, t1, cfg_t1, tiempo=10.0, engine="secuencial")
    _crear_sim(db_session, tp, config=cfg_p)
    r = _persistir(db_session, tp, cfg_p, tiempo=2.5, engine="openmp")
    assert r.speedup is None
    assert r.eficiencia is None
    assert r.referencia_simulacion_id is None


def test_entorno_distinto_da_null(db_session):
    t1 = f"SIM-T1-{uuid4().hex[:6].upper()}"
    tp = f"SIM-TP-{uuid4().hex[:6].upper()}"
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine="openmp", openmpThreads=4)
    _crear_sim(db_session, t1, config=cfg_t1)
    _persistir(db_session, t1, cfg_t1, tiempo=10.0, engine="secuencial", env={"mode": "local", "observed": {"hosts": ["host-a"]}})
    _crear_sim(db_session, tp, config=cfg_p)
    r = _persistir(db_session, tp, cfg_p, tiempo=2.5, engine="openmp", env={"mode": "local", "observed": {"hosts": ["host-b"]}})
    assert r.speedup is None
    assert r.eficiencia is None


def test_demo_excluido_como_referencia(db_session):
    t1 = f"SIM-T1-{uuid4().hex[:6].upper()}"
    tp = f"SIM-TP-{uuid4().hex[:6].upper()}"
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine="openmp", openmpThreads=4)
    _crear_sim(db_session, t1, config=cfg_t1, es_demo=True)
    _persistir(db_session, t1, cfg_t1, tiempo=10.0, engine="secuencial")
    _crear_sim(db_session, tp, config=cfg_p)
    r = _persistir(db_session, tp, cfg_p, tiempo=2.5, engine="openmp")
    assert r.speedup is None
    assert r.referencia_simulacion_id is None


def test_tiempo_invalido_da_null(db_session):
    sim_id = f"SIM-T1-{uuid4().hex[:6].upper()}"
    cfg = _config(engine="secuencial")
    _crear_sim(db_session, sim_id, config=cfg)
    r = _persistir(db_session, sim_id, cfg, tiempo=0.0, engine="secuencial")
    assert r.speedup is None
    assert r.eficiencia is None
    assert r.tiempo_segundos == Decimal("0.000000000")


def test_recursos_invalidos_da_null(db_session):
    sim_id = f"SIM-T1-{uuid4().hex[:6].upper()}"
    cfg = _config(engine="openmp", openmpThreads=0)
    _crear_sim(db_session, sim_id, config=cfg)
    r = _persistir(db_session, sim_id, cfg, tiempo=1.0, engine="openmp")
    assert r.speedup is None
    assert r.eficiencia is None
