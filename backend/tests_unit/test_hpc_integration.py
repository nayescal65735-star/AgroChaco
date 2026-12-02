"""Pruebas unitarias de integración HPC sin Docker, PostgreSQL ni SSH reales."""

import io
import json
from decimal import Decimal
from pathlib import Path
import re
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

BACKEND_DIR = Path(__file__).resolve().parents[1]
BRIDGE = BACKEND_DIR.parent / "docker-compose.hpc-bridge.yml"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.workers.simulation_worker as modulo_worker
from app.api.simulations import GridConfig, SimulationCreate
from app.services.hpc_service import (
    HPCClusterLauncher,
    HPCConfig,
    HPCConfigurationError,
    entorno_local,
    identidad_entorno_local,
    observacion_motor,
    parsear_placement,
    validar_observacion_motor,
)
from app.services.motor_service import MotorService, _entornos_comparables, _identidad_entorno
from app.workers.simulation_worker import SimulationWorker

CONFIG_MPI = {
    "engine": "mpi",
    "simulationDays": 10,
    "soilType": "franco_arenoso",
    "initialMoisturePercent": 18.0,
    "mpiProcesses": 3,
    "nodesCount": 3,
    "gridConfig": {"rows": 2, "cols": 2, "cellSizeMeters": 50.0},
}

CONFIG_HIBRIDA = {
    **CONFIG_MPI,
    "engine": "hibrido",
    "openmpThreads": 2,
}

NODOS_OBSERVADOS = list(HPCConfig().nodes)

SALIDA_OK = {
    "config": {
        "engine": "mpi",
        "mpiProcesses": 3,
        "nodesCount": 3,
        "observedNodeNames": NODOS_OBSERVADOS,
        "rankNodeNames": NODOS_OBSERVADOS,
    },
    "status": "completed",
    "averageCWSI": 0.2,
    "timelineData": [{"cwsi": 0.3, "soilMoisture": 18.0}],
    "soilMoistureFinalPercent": 17.5,
    "waterDeficitMm": 12.5,
    "yieldLossPercent": 4.0,
    "executionTimeSeconds": 0.25,
    "progressPercent": 100,
    "currentDay": 10,
}


class FakeProcess:
    def __init__(self, stdout: str = "") -> None:
        self.pid = 4242
        self.returncode: int | None = None
        self.stdout = io.StringIO(stdout)
        self.stderr = io.StringIO("")

    def poll(self) -> int | None:
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        return self.poll() or 0


class TestConfiguracionHPC(unittest.TestCase):
    def setUp(self) -> None:
        self.temporal = tempfile.TemporaryDirectory()
        self.raiz = Path(self.temporal.name)
        self.hostfile = self.raiz / "hostfile"
        self.hostfile.write_text(
            "agrochaco-master slots=1\n"
            "agrochaco-worker1 slots=1\n"
            "agrochaco-worker2 slots=1\n",
            encoding="utf-8",
        )
        self.clave = self.raiz / "id_ed25519"
        self.clave.write_text("clave-de-prueba", encoding="utf-8")
        self.known_hosts = self.raiz / "known_hosts"
        self.known_hosts.write_text("agrochaco-master ssh-ed25519 AAAATEST\n", encoding="utf-8")
        self.config = HPCConfig(
            mode="cluster",
            hostfile_local=self.hostfile,
            results_dir=self.raiz / "resultados_hpc",
            private_key=self.clave,
            known_hosts=self.known_hosts,
        )

    def tearDown(self) -> None:
        self.temporal.cleanup()

    def test_modo_invalido_no_tiene_fallback(self) -> None:
        with self.assertRaises(HPCConfigurationError):
            HPCConfig.from_env({"AGROCHACO_MPI_EXECUTION": "automatico"})

    def test_valida_slots_nodos_y_presupuesto(self) -> None:
        plan = self.config.validar(CONFIG_MPI)
        self.assertEqual(plan.planned_processes, 3)
        self.assertEqual(plan.planned_nodes, self.config.nodes)
        self.assertEqual(plan.planned_threads, 1)
        self.assertEqual(plan.cpu_budget, 6.0)

        with self.assertRaises(HPCConfigurationError):
            self.config.validar({**CONFIG_MPI, "mpiProcesses": 4})

        with self.assertRaises(HPCConfigurationError):
            self.config.validar({**CONFIG_MPI, "nodesCount": 4})

        with self.assertRaises(HPCConfigurationError):
            self.config.validar({**CONFIG_HIBRIDA, "openmpThreads": 4})

    def test_presupuesto_es_por_nodo_y_no_por_slots_totales(self) -> None:
        hostfile = self.raiz / "hostfile-slots2"
        hostfile.write_text(
            "agrochaco-master slots=2\n"
            "agrochaco-worker1 slots=2\n"
            "agrochaco-worker2 slots=2\n",
            encoding="utf-8",
        )
        config = HPCConfig(
            mode="cluster",
            hostfile_local=hostfile,
            results_dir=self.raiz / "resultados_slots2",
            private_key=self.clave,
            known_hosts=self.known_hosts,
        )
        plan = config.validar(CONFIG_MPI)
        self.assertEqual(plan.cpu_budget, 4.0)
        self.assertEqual(
            plan.distribution,
            {"agrochaco-master": 2, "agrochaco-worker1": 1},
        )
        with self.assertRaises(HPCConfigurationError):
            config.validar({**CONFIG_MPI, "mpiProcesses": 7})
        preparado = config.preparar(str(uuid4()), plan, CONFIG_MPI)
        self.assertEqual(
            preparado.hostfile_path.read_text(encoding="utf-8"),
            "agrochaco-master slots=2\nagrochaco-worker1 slots=1\n",
        )

    def test_distribucion_procesos_e_hilos_por_nodo(self) -> None:
        hostfile = self.raiz / "hostfile-slots2"
        hostfile.write_text(
            "agrochaco-master slots=2\n"
            "agrochaco-worker1 slots=2\n"
            "agrochaco-worker2 slots=2\n",
            encoding="utf-8",
        )
        config = HPCConfig(
            mode="cluster",
            hostfile_local=hostfile,
            results_dir=self.raiz / "resultados_distribucion",
            private_key=self.clave,
            known_hosts=self.known_hosts,
        )
        plan = config.validar(CONFIG_HIBRIDA)
        self.assertEqual(plan.distribution, {nodo: 1 for nodo in config.nodes})
        self.assertEqual(plan.cpu_budget, 6.0)
        with self.assertRaises(HPCConfigurationError):
            config.validar({**CONFIG_HIBRIDA, "openmpThreads": 3})
        with self.assertRaises(HPCConfigurationError):
            config.validar({**CONFIG_HIBRIDA, "mpiProcesses": 4})

    def test_entorno_no_declara_nodos_sin_observacion_del_motor(self) -> None:
        plan = self.config.validar(CONFIG_MPI)
        placement = [
            {"rank": 0, "size": 3, "host": "agrochaco-master"},
            {"rank": 1, "size": 3, "host": "agrochaco-worker1"},
            {"rank": 2, "size": 3, "host": "agrochaco-worker2"},
        ]
        sin_evidencia = plan.entorno(placement)
        self.assertEqual(sin_evidencia["planned"]["nodeCount"], 3)
        self.assertEqual(sin_evidencia["effective"]["nodes"], [])
        self.assertEqual(sin_evidencia["effective"]["nodeCount"], 1)
        self.assertEqual(sin_evidencia["effective"]["nodeCountSource"], "sin-evidencia")
        self.assertFalse(sin_evidencia["observed"]["placementObserved"])
        self.assertEqual(sin_evidencia["preflight"]["source"], "mpi_probe_preflight")
        self.assertTrue(sin_evidencia["preflight"]["consistent"])
        self.assertFalse(sin_evidencia["preflight"]["isSimulationEvidence"])

        observacion = observacion_motor(SALIDA_OK)
        con_evidencia = plan.entorno([], observacion)
        self.assertEqual(con_evidencia["effective"]["nodeCount"], 3)
        self.assertEqual(con_evidencia["effective"]["nodes"], NODOS_OBSERVADOS)
        self.assertEqual(con_evidencia["observed"]["source"], "motor")
        self.assertEqual(con_evidencia["observed"]["nodeKind"], "virtual-container")
        self.assertFalse(con_evidencia["preflight"]["consistent"])

    def test_entorno_local_expone_identidad_sin_inventar_hosts(self) -> None:
        secuencial = entorno_local({"engine": "secuencial"})
        openmp = entorno_local({"engine": "openmp", "openmpThreads": 4})
        self.assertEqual(secuencial["observed"]["hosts"], [])
        self.assertEqual(openmp["observed"]["hosts"], [])
        self.assertEqual(secuencial["localEnvironment"], openmp["localEnvironment"])
        identidad = secuencial["localEnvironment"]
        self.assertTrue(identidad.get("hostname") or identidad.get("machineId"))
        self.assertEqual(identidad["source"], "worker-local")
        self.assertEqual(secuencial["effective"]["processes"], 1)
        self.assertEqual(openmp["effective"]["threads"], 4)

        observacion = observacion_motor(SALIDA_OK)
        mpi = entorno_local(CONFIG_MPI, observacion)
        self.assertEqual(mpi["localEnvironment"], identidad)
        self.assertEqual(mpi["observed"]["hosts"], NODOS_OBSERVADOS)
        self.assertEqual(mpi["observed"]["ranks"], NODOS_OBSERVADOS)

    def test_entorno_distribuido_expone_identidad_del_coordinador(self) -> None:
        plan = self.config.validar(CONFIG_MPI)
        entorno = plan.entorno([], observacion_motor(SALIDA_OK))
        identidad = identidad_entorno_local()
        self.assertEqual(entorno["localEnvironment"], identidad)
        self.assertEqual(entorno["observed"]["localEnvironment"], identidad)
        self.assertEqual(entorno["localEnvironment"]["nodeKind"], "local-process")
        self.assertEqual(entorno["observed"]["nodeKind"], "virtual-container")

    def test_observacion_del_motor_debe_ser_coherente(self) -> None:
        observacion = observacion_motor(SALIDA_OK)
        self.assertIsNotNone(observacion)
        self.assertEqual(validar_observacion_motor(observacion, 3), observacion)
        with self.assertRaises(HPCConfigurationError):
            validar_observacion_motor(observacion, 4)

        incoherente = dict(SALIDA_OK)
        incoherente["config"] = {**SALIDA_OK["config"], "nodesCount": 2}
        with self.assertRaises(HPCConfigurationError):
            validar_observacion_motor(observacion_motor(incoherente), 3)

        sin_observacion = {"config": {"engine": "mpi"}, "status": "completed"}
        self.assertIsNone(observacion_motor(sin_observacion))
        with self.assertRaises(HPCConfigurationError):
            validar_observacion_motor(None, 3)

    def test_preparar_exige_clave_privada(self) -> None:
        plan = self.config.validar(CONFIG_MPI)
        self.clave.unlink()
        with self.assertRaises(HPCConfigurationError):
            self.config.preparar(str(uuid4()), plan, CONFIG_MPI)

    def test_preparar_exige_known_hosts(self) -> None:
        plan = self.config.validar(CONFIG_MPI)
        self.known_hosts.unlink()
        with self.assertRaises(HPCConfigurationError):
            self.config.preparar(str(uuid4()), plan, CONFIG_MPI)

    def test_puente_no_expone_claves_privadas_de_workers(self) -> None:
        texto = BRIDGE.read_text(encoding="utf-8")
        self.assertIn("agrochaco_hpc_private_keys:/opt/hpc/private:ro", texto)
        self.assertIn("agrochaco_hpc_public_keys:/opt/hpc/public:ro", texto)
        self.assertNotIn("agrochaco_hpc_worker1_private", texto)
        self.assertNotIn("agrochaco_hpc_worker2_private", texto)
        self.assertIn("AGROCHACO_HPC_NODE_KIND", texto)
        self.assertIn("virtual-container", texto)

    def test_parsear_placement_no_inventa_hosts(self) -> None:
        texto = "rank=0 size=3 host=agrochaco-master\nrank=1 size=3 host=agrochaco-worker1\n"
        self.assertEqual(
            parsear_placement(texto),
            [
                {"rank": 0, "size": 3, "host": "agrochaco-master"},
                {"rank": 1, "size": 3, "host": "agrochaco-worker1"},
            ],
        )
        self.assertEqual(parsear_placement("sin datos"), [])


class TestComparabilidadEntornos(unittest.TestCase):
    identidad = {
        "hostname": "worker-a",
        "machineId": "machine-a",
        "system": "linux",
        "machine": "x86_64",
        "nodeKind": "local-process",
        "source": "worker-local",
    }

    def _distribuido(self, hosts, identidad=None, node_kind="virtual-container"):
        entorno = {
            "mode": "distributed",
            "observedHosts": list(hosts),
            "observed": {
                "hosts": list(hosts),
                "nodeKind": node_kind,
            },
        }
        if identidad is not None:
            entorno["localEnvironment"] = identidad
            entorno["observed"]["localEnvironment"] = identidad
        return _identidad_entorno(entorno)

    def _local(self, identidad=None):
        entorno = {
            "mode": "local",
            "observed": {"hosts": [], "nodeKind": "local-process"},
        }
        if identidad is not None:
            entorno["localEnvironment"] = identidad
        return _identidad_entorno(entorno)

    def test_mpi_distribuido_comparable_con_secuencial_local_del_mismo_coordinador(self) -> None:
        actual = self._distribuido(NODOS_OBSERVADOS, self.identidad)
        referencia = self._local(self.identidad)
        self.assertTrue(_entornos_comparables(actual, referencia))
        self.assertTrue(_entornos_comparables(referencia, actual))

    def test_coordinador_distinto_no_es_comparable(self) -> None:
        otra = {**self.identidad, "hostname": "worker-b", "machineId": "machine-b"}
        actual = self._distribuido(NODOS_OBSERVADOS, otra)
        referencia = self._local(self.identidad)
        self.assertFalse(_entornos_comparables(actual, referencia))

    def test_distribuido_sin_identidad_de_coordinador_no_es_comparable(self) -> None:
        actual = self._distribuido(NODOS_OBSERVADOS, identidad=None)
        referencia = self._local(self.identidad)
        self.assertFalse(_entornos_comparables(actual, referencia))

    def test_referencia_distribuida_en_subconjunto_de_nodos_es_comparable(self) -> None:
        actual = self._distribuido(NODOS_OBSERVADOS, self.identidad)
        subconjunto = self._distribuido(NODOS_OBSERVADOS[:1], self.identidad)
        self.assertTrue(_entornos_comparables(actual, subconjunto))
        superconjunto = self._distribuido(
            [*NODOS_OBSERVADOS, "agrochaco-worker3"], self.identidad
        )
        self.assertFalse(_entornos_comparables(actual, superconjunto))
        ajeno = self._distribuido(["agrochaco-ajeno"], self.identidad)
        self.assertFalse(_entornos_comparables(actual, ajeno))

    def test_node_kind_fisico_no_es_comparable_con_proceso_local(self) -> None:
        actual = self._distribuido(
            NODOS_OBSERVADOS, self.identidad, node_kind="physical"
        )
        referencia = self._local(self.identidad)
        self.assertFalse(_entornos_comparables(actual, referencia))


class TestComandos(unittest.TestCase):
    def test_local_mantiene_cuatro_modalidades(self) -> None:
        exe = Path("/motor/bin/motor")
        cfg = Path("/tmp/config.json")
        out = Path("/tmp/out.json")
        comun = dict(
            executable_path=exe,
            config_path=cfg,
            output_path=out,
            days=10,
            rows=2,
            cols=2,
        )
        sec = MotorService.construir_comando_cli("secuencial", **comun)
        omp = MotorService.construir_comando_cli("openmp", **comun, threads=4)
        mpi = MotorService.construir_comando_cli("mpi", **comun, processes=3)
        hib = MotorService.construir_comando_cli(
            "hibrido", **comun, processes=3, threads=2
        )
        self.assertEqual(sec[0], str(exe))
        self.assertIn("--threads", omp)
        self.assertIn("--oversubscribe", mpi)
        self.assertIn("--oversubscribe", hib)
        self.assertIn("--threads", hib)

    def test_cluster_construye_ssh_y_cancelacion_por_nodo(self) -> None:
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        raiz = Path(temporal.name)
        hostfile = raiz / "hostfile"
        hostfile.write_text(
            "agrochaco-master slots=1\nagrochaco-worker1 slots=1\nagrochaco-worker2 slots=1\n",
            encoding="utf-8",
        )
        clave = raiz / "id_ed25519"
        clave.write_text("clave", encoding="utf-8")
        known_hosts = raiz / "known_hosts"
        known_hosts.write_text("agrochaco-master ssh-ed25519 AAAATEST\n", encoding="utf-8")
        config = HPCConfig(
            mode="cluster",
            hostfile_local=hostfile,
            results_dir=raiz / "resultados",
            private_key=clave,
            known_hosts=known_hosts,
        )
        plan = config.preparar(str(uuid4()), config.validar(CONFIG_HIBRIDA), CONFIG_HIBRIDA)
        comando = config.construir_comando_ssh(plan)

        texto = " ".join(comando)
        self.assertEqual(comando[0], "ssh")
        self.assertIn("BatchMode=yes", comando)
        self.assertIn("StrictHostKeyChecking=yes", comando)
        self.assertIn(f"UserKnownHostsFile={known_hosts}", comando)
        self.assertNotIn("StrictHostKeyChecking=no", comando)
        self.assertNotIn("--oversubscribe", texto)
        self.assertNotIn("--config", texto)
        self.assertIn("agrochaco_hibrido", texto)
        self.assertIn("remote-launch", texto)
        self.assertTrue(texto.rstrip().endswith("2"))
        self.assertIn(str(plan.hostfile_path), texto)

        sonda = config.construir_comando_placement(plan)
        texto_sonda = " ".join(sonda)
        self.assertIn("/opt/agrochaco/bin/mpi_probe", texto_sonda)
        self.assertIn("--hostfile", texto_sonda)
        self.assertIn("StrictHostKeyChecking=yes", sonda)

        cancelaciones = config.construir_comandos_cancelacion(plan.job_id)
        self.assertEqual([nodo for nodo, _ in cancelaciones], list(config.nodes))
        for _, cmd in cancelaciones:
            self.assertIn(plan.marker or "", " ".join(cmd))
            self.assertIn("/opt/agrochaco/bin/remote-cancel", " ".join(cmd))


class TestPersistenciaEfectiva(unittest.TestCase):
    def test_persiste_recursos_efectivos_no_solicitados(self) -> None:
        salida = dict(SALIDA_OK)
        salida["executionEnvironment"] = {
            "mode": "distributed",
            "requested": {"processes": 16, "threads": 8, "nodes": 4},
            "planned": {"processes": 3, "threads": 2, "nodeCount": 3},
            "effective": {"processes": 3, "threads": 2, "nodeCount": 3},
            "observed": {
                "placementObserved": True,
                "consistent": True,
                "hosts": list(HPCConfig().nodes),
                "ranks": [],
                "source": "mpi_probe",
            },
        }
        resultado = {
            "engine": "hibrido",
            "output_data": salida,
            "archivo_detalle": "results/simulations/SIM-HPC.json",
        }
        with patch(
            "app.services.motor_service.SimulationRepository.guardar_ejecucion_completa"
        ) as guardar:
            MotorService.persistir_resultados_en_db(
                MagicMock(), "SIM-HPC", CONFIG_HIBRIDA, resultado, commit=False
            )

        datos = guardar.call_args.kwargs["datos_rendimiento"]
        self.assertEqual(datos["procesos"], 3)
        self.assertEqual(datos["hilos"], 2)
        self.assertEqual(datos["nodos"], 3)
        self.assertIn("distributed: 3P/2T/3N", guardar.call_args.kwargs["mensaje_evento"])

    def test_motor_observa_un_nodo_y_la_sonda_no_puede_inventar_tres(self) -> None:
        salida = dict(SALIDA_OK)
        salida["config"] = {
            **SALIDA_OK["config"],
            "nodesCount": 1,
            "observedNodeNames": [NODOS_OBSERVADOS[0]],
            "rankNodeNames": [NODOS_OBSERVADOS[0]] * 3,
        }
        salida["executionEnvironment"] = {
            "mode": "distributed",
            "planned": {"processes": 3, "threads": 1},
            "observed": {
                "placementObserved": True,
                "hosts": NODOS_OBSERVADOS,
                "source": "mpi_probe_preflight",
            },
        }
        resultado = {
            "engine": "mpi",
            "output_data": salida,
            "archivo_detalle": "results/simulations/SIM-HPC.json",
        }
        with patch(
            "app.services.motor_service.SimulationRepository.guardar_ejecucion_completa"
        ) as guardar:
            MotorService.persistir_resultados_en_db(
                MagicMock(), "SIM-HPC", CONFIG_MPI, resultado, commit=False
            )
        datos = guardar.call_args.kwargs["datos_rendimiento"]
        self.assertEqual(datos["nodos"], 1)
        self.assertIn("1N", guardar.call_args.kwargs["mensaje_evento"])

    def test_sin_placement_no_persiste_multiples_nodos(self) -> None:
        salida = dict(SALIDA_OK)
        salida["config"] = {"engine": "hibrido", "nodesCount": 3}
        salida["executionEnvironment"] = {
            "mode": "distributed",
            "requested": {"processes": 3, "threads": 2, "nodes": 3},
            "planned": {"processes": 3, "threads": 2, "nodeCount": 3},
            "effective": {"processes": 3, "threads": 2, "nodes": [], "nodeCount": 1},
            "observed": {"placementObserved": False, "hosts": []},
        }
        resultado = {
            "engine": "hibrido",
            "output_data": salida,
            "archivo_detalle": "results/simulations/SIM-HPC.json",
        }
        with patch(
            "app.services.motor_service.SimulationRepository.guardar_ejecucion_completa"
        ) as guardar:
            MotorService.persistir_resultados_en_db(
                MagicMock(), "SIM-HPC", CONFIG_HIBRIDA, resultado, commit=False
            )
        datos = guardar.call_args.kwargs["datos_rendimiento"]
        self.assertEqual(datos["nodos"], 1)
        self.assertEqual(datos["procesos"], 3)
        self.assertEqual(datos["hilos"], 2)


class TestCancelacionSSH(unittest.TestCase):
    def test_cancelar_todos_los_nodos_y_reportar_fallos(self) -> None:
        config = HPCConfig()
        ejecutados: list[list[str]] = []

        def runner(cmd, **_kwargs):
            ejecutados.append(cmd)
            if "worker2" in " ".join(cmd):
                return SimpleNamespace(returncode=7)
            return SimpleNamespace(returncode=0)

        launch = HPCClusterLauncher(config, runner=runner)
        fallos = launch.cancelar(str(uuid4()))
        self.assertEqual(len(ejecutados), 3)
        self.assertEqual(fallos, ["agrochaco-worker2: código 7"])


class TestWorkerDistribuido(unittest.TestCase):
    def setUp(self) -> None:
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        raiz = Path(self.temporal.name)
        hostfile = raiz / "hostfile"
        hostfile.write_text(
            "agrochaco-master slots=1\nagrochaco-worker1 slots=1\nagrochaco-worker2 slots=1\n",
            encoding="utf-8",
        )
        clave = raiz / "id_ed25519"
        clave.write_text("clave", encoding="utf-8")
        known_hosts = raiz / "known_hosts"
        known_hosts.write_text("agrochaco-master ssh-ed25519 AAAATEST\n", encoding="utf-8")
        self.config = HPCConfig(
            mode="cluster",
            hostfile_local=hostfile,
            results_dir=raiz / "hpc_resultados",
            private_key=clave,
            known_hosts=known_hosts,
            ssh_connect_timeout=1,
        )
        self.job = SimpleNamespace(
            job_id=uuid4(),
            simulacion_id="SIM-HPC00000001",
            estado="running",
            worker_id="worker-test",
            cancel_requested=False,
            progress_percent=0,
            current_day=0,
        )
        self.simulacion = SimpleNamespace(
            parametro=SimpleNamespace(
                configuracion_json=CONFIG_MPI,
                agua_inicial=Decimal("18.0"),
            )
        )
        self.db = MagicMock()
        self.persister = MagicMock()
        self.launcher = MagicMock()
        self.launcher.cancelar.return_value = []
        self.worker = SimulationWorker(
            lambda: self.db,
            worker_id="worker-test",
            heartbeat_interval=0.01,
            poll_interval=0.01,
            timeout_seconds=1.0,
            termination_grace_seconds=0.01,
            temp_dir=raiz,
            results_root=raiz / "web",
            result_persister=self.persister,
            hpc_config=self.config,
            cluster_launcher=self.launcher,
            executable_resolver=lambda _engine: Path("/motor/agrochaco_mpi"),
        )

    def _parchear_repositorio(self) -> None:
        respuestas = {
            "obtener_por_id": self.simulacion,
            "registrar_proceso_trabajo": self.job,
            "obtener_trabajo": self.job,
            "registrar_heartbeat": self.job,
            "verificar_propiedad_para_publicacion": self.job,
            "tiene_resultados": False,
            "actualizar_estado_trabajo": self.job,
            "actualizar_estado_simulacion": None,
        }
        for nombre, respuesta in respuestas.items():
            parche = patch.object(
                modulo_worker.SimulationRepository, nombre, return_value=respuesta
            )
            parche.start()
            self.addCleanup(parche.stop)

    def test_resultado_distribuido_se_publica_y_registra_entorno(self) -> None:
        self._parchear_repositorio()
        placement = (
            "rank=0 size=3 host=agrochaco-master\n"
            "rank=1 size=3 host=agrochaco-worker1\n"
            "rank=2 size=3 host=agrochaco-worker2\n"
        )

        def crear_proceso(cmd, **_kwargs):
            texto = " ".join(str(arg) for arg in cmd)
            coincidencia = re.search(r"([^\s']+\.result\.json)", texto)
            if coincidencia is None:
                raise AssertionError(f"No se encontró la ruta de salida en {cmd!r}")
            salida = Path(coincidencia.group(1).strip("\"'"))
            salida.write_text(json.dumps(SALIDA_OK), encoding="utf-8")
            return FakeProcess(placement)

        sonda = SimpleNamespace(returncode=0, stdout=placement, stderr="")
        with patch.object(
            modulo_worker.subprocess, "run", return_value=sonda
        ) as ejecutar_sonda, patch.object(
            modulo_worker.subprocess, "Popen", side_effect=crear_proceso
        ), patch.object(
            modulo_worker.os, "getpgid", return_value=999, create=True
        ), patch.object(self.worker, "_grupo_activo", return_value=False):
            finalizado = self.worker._procesar_trabajo(self.db, self.job)

        self.assertIn("mpi_probe", " ".join(ejecutar_sonda.call_args.args[0]))
        self.assertIsNotNone(finalizado)
        destino = (
            self.worker.results_root
            / "results"
            / "simulations"
            / f"{self.job.simulacion_id}.json"
        )
        publicado = json.loads(destino.read_text(encoding="utf-8"))
        entorno = publicado["executionEnvironment"]
        self.assertEqual(entorno["mode"], "distributed")
        self.assertEqual(entorno["effective"]["processes"], 3)
        self.assertEqual(entorno["effective"]["nodeCount"], 3)
        self.assertTrue(entorno["placementObserved"])
        self.assertEqual(entorno["observedHosts"], list(self.config.nodes))
        self.assertEqual(
            self.persister.call_args.kwargs["resultado_ejecucion"]["output_data"],
            publicado,
        )
        self.launcher.cancelar.assert_called_once_with(str(self.job.job_id))

    def test_placement_inconsistente_no_ejecuta_motor(self) -> None:
        self._parchear_repositorio()
        sonda = SimpleNamespace(
            returncode=0,
            stdout="rank=0 size=3 host=agrochaco-master\n",
            stderr="",
        )
        with patch.object(
            modulo_worker.subprocess, "run", return_value=sonda
        ), patch.object(
            modulo_worker.subprocess, "Popen"
        ) as ejecutar_motor, patch.object(
            self.worker, "_finalizar", return_value=self.job
        ) as finalizar:
            self.worker._procesar_trabajo(self.db, self.job)
        ejecutar_motor.assert_not_called()
        self.assertEqual(
            finalizar.call_args.kwargs["error_message"],
            "No se pudo verificar la ubicación MPI; no se intentó ejecución local.",
        )

    def test_motor_sin_nodos_observados_no_publica_resultado(self) -> None:
        self._parchear_repositorio()
        placement = (
            "rank=0 size=3 host=agrochaco-master\n"
            "rank=1 size=3 host=agrochaco-worker1\n"
            "rank=2 size=3 host=agrochaco-worker2\n"
        )
        sonda = SimpleNamespace(returncode=0, stdout=placement, stderr="")

        def crear_proceso(cmd, **_kwargs):
            coincidencia = re.search(r"([^\s']+\.result\.json)", " ".join(str(a) for a in cmd))
            salida = Path(coincidencia.group(1).strip("\"'"))
            salida.write_text(
                json.dumps({**SALIDA_OK, "config": {"engine": "mpi", "mpiProcesses": 3}}),
                encoding="utf-8",
            )
            return FakeProcess()

        with patch.object(
            modulo_worker.subprocess, "run", return_value=sonda
        ), patch.object(
            modulo_worker.subprocess, "Popen", side_effect=crear_proceso
        ), patch.object(
            modulo_worker.os, "getpgid", return_value=999, create=True
        ), patch.object(
            self.worker, "_grupo_activo", return_value=False
        ), patch.object(
            self.worker, "_finalizar", return_value=self.job
        ) as finalizar:
            self.worker._procesar_trabajo(self.db, self.job)

        destino = (
            self.worker.results_root
            / "results"
            / "simulations"
            / f"{self.job.simulacion_id}.json"
        )
        self.assertFalse(destino.exists())
        self.assertIn(
            "El motor no informó nodos observados coherentes",
            finalizar.call_args.kwargs["error_message"],
        )

    def test_timeout_y_cancelacion_terminan_remoto(self) -> None:
        self._parchear_repositorio()
        proc = FakeProcess()
        self.worker.timeout_seconds = 0.001
        with patch.object(self.worker, "_terminar_grupo") as terminar, patch.object(
            self.worker, "_grupo_activo", return_value=False
        ), patch.object(proc, "poll", return_value=None):
            motivo, _detalle = self.worker._esperar_proceso(
                proc, 999, self.db, self.job.job_id, Path("/tmp/salida.json"),
                distribuida=True,
            )
        self.assertEqual(motivo, "timeout")
        terminar.assert_called_once_with(proc, 999, self.job.job_id, True)

        with patch.object(
            modulo_worker.os, "killpg", create=True
        ), patch.object(self.worker, "_grupo_activo", return_value=False), patch.object(
            proc, "wait"
        ):
            self.worker._terminar_grupo(proc, 999, self.job.job_id, True)
        self.launcher.cancelar.assert_called_with(str(self.job.job_id))

    def test_modo_cluster_no_degrada_a_local_si_falta_clave(self) -> None:
        self.config.private_key.unlink()
        self._parchear_repositorio()
        with patch.object(
            self.worker, "_finalizar", return_value=self.job
        ) as finalizar:
            self.worker._procesar_trabajo(self.db, self.job)
        self.assertEqual(
            finalizar.call_args.kwargs["error_message"],
            "No se pudo preparar la ejecución distribuida; no se intentó ejecución local.",
        )


class TestFormularioDistribuido(unittest.TestCase):
    def test_pydantic_exige_parametros_mpi(self) -> None:
        base = {
            "name": "Simulación HPC",
            "zone": "yacuiba",
            "zoneName": "Yacuiba",
            "department": "Tarija",
            "soilType": "franco_arenoso",
            "cornVariety": "iniaf_h1",
            "plantingDate": "2026-11-20",
            "simulationDays": 30,
            "gridConfig": GridConfig(rows=50, cols=50, cellSizeMeters=50),
            "initialMoisturePercent": 18.0,
            "droughtScenario": "historico",
            "engine": "hibrido",
            "openmpThreads": 2,
            "mpiProcesses": 5,
            "nodesCount": 3,
        }
        with self.assertRaises(ValueError):
            SimulationCreate(**base)

    def test_api_acepta_tres_procesos_y_tres_nodos_del_cluster(self) -> None:
        base = {
            "name": "Simulación HPC",
            "zone": "yacuiba",
            "zoneName": "Yacuiba",
            "department": "Tarija",
            "soilType": "franco_arenoso",
            "cornVariety": "iniaf_h1",
            "plantingDate": "2026-11-20",
            "simulationDays": 30,
            "gridConfig": GridConfig(rows=50, cols=50, cellSizeMeters=50),
            "initialMoisturePercent": 18.0,
            "droughtScenario": "historico",
            "engine": "hibrido",
            "openmpThreads": 2,
            "mpiProcesses": 3,
            "nodesCount": 3,
        }
        creada = SimulationCreate(**base)
        self.assertEqual(creada.mpiProcesses, 3)
        self.assertEqual(creada.nodesCount, 3)


if __name__ == "__main__":
    unittest.main()
