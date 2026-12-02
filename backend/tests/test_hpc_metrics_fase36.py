"""Pruebas Fase 36: cálculo automático, comparabilidad y procedencia HPC."""

import math
import os
import sys
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.repository import SimulationRepository
from app.models import Rendimiento, Resultado, Simulacion
from app.services.motor_service import MotorService

PREFIJO_BASE_TEMPORAL = "agrochaco_tests_"

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError(
        "Las pruebas de la fase 36 exigen DATABASE_URL apuntando a una base temporal."
    )

_nombre_base_pruebas = make_url(DATABASE_URL).database or ""
if not _nombre_base_pruebas.startswith(PREFIJO_BASE_TEMPORAL):
    raise RuntimeError(
        "DATABASE_URL debe apuntar a una base temporal con prefijo "
        f"'{PREFIJO_BASE_TEMPORAL}'; se rechazó '{_nombre_base_pruebas}'."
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
    session = Session(bind=conn, join_transaction_mode="create_savepoint")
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
            "usuario_id": 1,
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
            "config": {**config, "modelVersion": config.get("modelVersion", "test-1.0.0")},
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
    cfg_t1 = _config(engine="secuencial", soilType="franco")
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


def _identidad_local(hostname="host-a", machine_id="machine-a"):
    return {
        "mode": "local",
        "localEnvironment": {
            "hostname": hostname,
            "machineId": machine_id,
            "system": "linux",
            "machine": "x86_64",
            "nodeKind": "local-process",
            "source": "worker-local",
        },
        "observed": {"hosts": [], "nodeKind": "local-process"},
    }


def _entorno_local(hostname="host-a", machine_id="machine-a", **recursos):
    entorno = _identidad_local(hostname, machine_id)
    effective = {
        "processes": int(recursos.get("processes", 1)),
        "threads": int(recursos.get("threads", 1)),
        "nodes": [],
        "nodeCount": 1,
    }
    entorno["requested"] = dict(effective)
    entorno["effective"] = effective
    return entorno


def _entorno_distribuido(
    *,
    hosts=None,
    coordinator=True,
    node_kind="virtual-container",
    processes=2,
    threads=1,
):
    nodos = list(hosts or ["host-a", "host-b"])
    if coordinator is False:
        identidad = None
    elif coordinator is True:
        identidad = {
            "hostname": "host-a",
            "machineId": "machine-a",
            "system": "linux",
            "machine": "x86_64",
            "nodeKind": "local-process",
            "source": "worker-local",
        }
    else:
        identidad = coordinator
    effective = {
        "processes": int(processes),
        "threads": int(threads),
        "nodes": nodos,
        "nodeCount": len(nodos),
    }
    entorno = {
        "mode": "distributed",
        "requested": dict(effective),
        "planned": {**effective, "nodeCount": len(nodos)},
        "effective": effective,
        "observed": {
            "hosts": nodos,
            "ranks": [nodo for nodo in nodos for _ in range(max(1, processes // len(nodos)))],
            "nodeKind": node_kind,
            "source": "motor",
        },
        "placementObserved": True,
        "observedHosts": nodos,
    }
    if identidad is not None:
        entorno["localEnvironment"] = identidad
        entorno["observed"]["localEnvironment"] = identidad
    return entorno


def _persistir_par_con_referencia(
    session,
    *,
    cfg_t1,
    cfg_p,
    env_t1,
    env_p,
    tiempo_t1=10.0,
    tiempo_p=2.5,
):
    t1 = f"SIM-T1-{uuid4().hex[:6].upper()}"
    tp = f"SIM-TP-{uuid4().hex[:6].upper()}"
    _crear_sim(session, t1, config=cfg_t1)
    referencia = _persistir(
        session, t1, cfg_t1, tiempo=tiempo_t1, engine=cfg_t1["engine"], env=env_t1
    )
    _crear_sim(session, tp, config=cfg_p)
    resultado = _persistir(
        session, tp, cfg_p, tiempo=tiempo_p, engine=cfg_p["engine"], env=env_p
    )
    return t1, tp, referencia, resultado


def test_secuencial_y_openmp_comparten_identidad_local(db_session):
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine="openmp", openmpThreads=4)
    t1, _tp, _ref, r = _persistir_par_con_referencia(
        db_session,
        cfg_t1=cfg_t1,
        cfg_p=cfg_p,
        env_t1=_entorno_local(processes=1, threads=1),
        env_p=_entorno_local(processes=1, threads=4),
    )
    assert r.speedup == Decimal("4.0000")
    assert r.eficiencia == Decimal("1.0000")
    assert r.referencia_simulacion_id == t1
    assert r.referencia_tiempo_segundos == Decimal("10.000000000")


@pytest.mark.parametrize(
    ("engine", "extra", "procesos", "hilos", "recursos"),
    [
        ("mpi", {"mpiProcesses": 2}, 2, 1, 2),
        ("hibrido", {"mpiProcesses": 2, "openmpThreads": 2}, 2, 2, 4),
    ],
)
def test_mpi_e_hibrido_con_referencia_local_comparable(
    db_session, engine, extra, procesos, hilos, recursos
):
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine=engine, **extra)
    t1, _tp, _ref, r = _persistir_par_con_referencia(
        db_session,
        cfg_t1=cfg_t1,
        cfg_p=cfg_p,
        env_t1=_entorno_local(processes=1, threads=1),
        env_p=_entorno_local(processes=procesos, threads=hilos),
        tiempo_t1=10.0,
        tiempo_p=10.0 / recursos,
    )
    assert r.speedup == Decimal(str(recursos)).quantize(Decimal("0.0001"))
    assert r.eficiencia == Decimal("1.0000")
    assert r.referencia_simulacion_id == t1
    assert r.hilos == hilos
    assert r.procesos == procesos


def test_local_y_distribuido_no_son_comparables(db_session):
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine="mpi", mpiProcesses=2)
    env_distribuido = {
        "mode": "distributed",
        "requested": {"processes": 2, "threads": 1, "nodes": 1},
        "planned": {"processes": 2, "threads": 1, "nodes": ["host-a"], "nodeCount": 1},
        "effective": {"processes": 2, "threads": 1, "nodes": ["host-a"], "nodeCount": 1},
        "observed": {
            "hosts": ["host-a"],
            "ranks": ["host-a", "host-a"],
            "nodeKind": "virtual-container",
            "source": "motor",
        },
        "placementObserved": True,
        "observedHosts": ["host-a"],
    }
    _t1, _tp, _ref, r = _persistir_par_con_referencia(
        db_session,
        cfg_t1=cfg_t1,
        cfg_p=cfg_p,
        env_t1=_entorno_local(processes=1, threads=1),
        env_p=env_distribuido,
    )
    assert r.speedup is None
    assert r.eficiencia is None
    assert r.referencia_simulacion_id is None


@pytest.mark.parametrize(
    ("engine", "extra", "procesos", "hilos", "recursos"),
    [
        ("mpi", {"mpiProcesses": 2}, 2, 1, 2),
        ("hibrido", {"mpiProcesses": 2, "openmpThreads": 2}, 2, 2, 4),
    ],
)
def test_distribuido_comparable_con_secuencial_local_del_mismo_coordinador(
    db_session, engine, extra, procesos, hilos, recursos
):
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine=engine, **extra)
    t1, _tp, _ref, r = _persistir_par_con_referencia(
        db_session,
        cfg_t1=cfg_t1,
        cfg_p=cfg_p,
        env_t1=_entorno_local(processes=1, threads=1),
        env_p=_entorno_distribuido(processes=procesos, threads=hilos),
        tiempo_t1=10.0,
        tiempo_p=10.0 / recursos,
    )
    assert r.speedup == Decimal(str(recursos)).quantize(Decimal("0.0001"))
    assert r.eficiencia == Decimal("1.0000")
    assert r.referencia_simulacion_id == t1
    assert r.referencia_tiempo_segundos == Decimal("10.000000000")


def test_distribuido_sin_identidad_de_coordinador_da_null(db_session):
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine="mpi", mpiProcesses=2)
    _t1, _tp, _ref, r = _persistir_par_con_referencia(
        db_session,
        cfg_t1=cfg_t1,
        cfg_p=cfg_p,
        env_t1=_entorno_local(processes=1, threads=1),
        env_p=_entorno_distribuido(coordinator=False, processes=2, threads=1),
    )
    assert r.speedup is None
    assert r.eficiencia is None
    assert r.referencia_simulacion_id is None


def test_referencia_distribuida_en_subconjunto_de_nodos_es_comparable(db_session):
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine="mpi", mpiProcesses=2)
    t1, _tp, _ref, r = _persistir_par_con_referencia(
        db_session,
        cfg_t1=cfg_t1,
        cfg_p=cfg_p,
        env_t1=_entorno_distribuido(hosts=["host-a"], processes=1, threads=1),
        env_p=_entorno_distribuido(
            hosts=["host-a", "host-b"], processes=2, threads=1
        ),
        tiempo_t1=10.0,
        tiempo_p=5.0,
    )
    assert r.speedup == Decimal("2.0000")
    assert r.eficiencia == Decimal("1.0000")
    assert r.referencia_simulacion_id == t1


def test_distribuido_no_usa_referencia_de_otro_coordinador(db_session):
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine="mpi", mpiProcesses=2)
    otro_coordinador = {
        "hostname": "host-b",
        "machineId": "machine-b",
        "system": "linux",
        "machine": "x86_64",
        "nodeKind": "local-process",
        "source": "worker-local",
    }
    _t1, _tp, _ref, r = _persistir_par_con_referencia(
        db_session,
        cfg_t1=cfg_t1,
        cfg_p=cfg_p,
        env_t1=_entorno_distribuido(
            hosts=["host-a"], coordinator=otro_coordinador, processes=1, threads=1
        ),
        env_p=_entorno_distribuido(hosts=["host-a", "host-b"]),
    )
    assert r.speedup is None
    assert r.eficiencia is None
    assert r.referencia_simulacion_id is None


def test_entornos_locales_con_identidad_distinta_no_son_comparables(db_session):
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine="openmp", openmpThreads=4)
    _t1, _tp, _ref, r = _persistir_par_con_referencia(
        db_session,
        cfg_t1=cfg_t1,
        cfg_p=cfg_p,
        env_t1=_entorno_local(hostname="host-a", machine_id="machine-a"),
        env_p=_entorno_local(hostname="host-a", machine_id="machine-b"),
    )
    assert r.speedup is None
    assert r.eficiencia is None


def test_versiones_de_compilacion_distintas_no_son_comparables(db_session):
    cfg_t1 = _config(engine="secuencial", modelVersion="build-a")
    cfg_p = _config(engine="openmp", openmpThreads=4, modelVersion="build-b")
    _t1, _tp, _ref, r = _persistir_par_con_referencia(
        db_session,
        cfg_t1=cfg_t1,
        cfg_p=cfg_p,
        env_t1=_entorno_local(),
        env_p=_entorno_local(processes=1, threads=4),
    )
    assert r.speedup is None
    assert r.eficiencia is None


def test_configuracion_incompleta_no_es_comparable(db_session):
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine="openmp", openmpThreads=4)
    cfg_p.pop("cornVariety")
    cfg_p["gridConfig"] = {"rows": 10, "cols": 10, "cellSizeMeters": 0}
    _t1, _tp, _ref, r = _persistir_par_con_referencia(
        db_session,
        cfg_t1=cfg_t1,
        cfg_p=cfg_p,
        env_t1=_entorno_local(),
        env_p=_entorno_local(processes=1, threads=4),
    )
    assert r.speedup is None
    assert r.eficiencia is None


def test_recursos_efectivos_no_verificados_dan_null(db_session):
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine="openmp", openmpThreads=4)
    env_sin_hilos = _entorno_local(processes=1, threads=0)
    _t1, _tp, _ref, r = _persistir_par_con_referencia(
        db_session,
        cfg_t1=cfg_t1,
        cfg_p=cfg_p,
        env_t1=_entorno_local(),
        env_p=env_sin_hilos,
    )
    assert r.speedup is None
    assert r.eficiencia is None


@pytest.mark.parametrize("tiempo_invalido", [-1.0, float("nan"), float("inf")])
def test_tiempos_no_finitos_o_no_positivos_dan_null(db_session, tiempo_invalido):
    sim_id = f"SIM-T1-{uuid4().hex[:6].upper()}"
    cfg = _config(engine="secuencial")
    _crear_sim(db_session, sim_id, config=cfg)
    r = _persistir(db_session, sim_id, cfg, tiempo=tiempo_invalido, engine="secuencial")
    assert r.speedup is None
    assert r.eficiencia is None
    assert r.tiempo_segundos == Decimal("0.000000000")


def test_referencia_secuencial_debe_coincidir_con_su_detalle(db_session):
    cfg_t1 = _config(engine="secuencial")
    cfg_p = _config(engine="openmp", openmpThreads=4)
    t1, _tp, referencia, _r = _persistir_par_con_referencia(
        db_session,
        cfg_t1=cfg_t1,
        cfg_p=cfg_p,
        env_t1=_entorno_local(),
        env_p=_entorno_local(processes=1, threads=4),
    )
    referencia.tiempo_segundos = Decimal("999.000000000")
    db_session.flush()

    tp = f"SIM-TP-{uuid4().hex[:6].upper()}"
    _crear_sim(db_session, tp, config=cfg_p)
    r = _persistir(
        db_session,
        tp,
        cfg_p,
        tiempo=2.5,
        engine="openmp",
        env=_entorno_local(processes=1, threads=4),
    )
    assert r.speedup is None
    assert r.eficiencia is None
    assert r.referencia_simulacion_id is None

    # La fila con tiempo inconsistente pertenece a T1 y no debe usarse como evidencia.
    assert referencia.referencia_simulacion_id == t1
