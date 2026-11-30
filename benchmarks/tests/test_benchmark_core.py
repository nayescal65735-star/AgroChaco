"""Pruebas ligeras de FASE 9; no ejecutan motores ni Docker."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

RUTA_BENCHMARKS = Path(__file__).resolve().parents[1]
if str(RUTA_BENCHMARKS) not in sys.path:
    sys.path.insert(0, str(RUTA_BENCHMARKS))

from benchmark_core import (  # noqa: E402
    BenchmarkError,
    Configuration,
    Workload,
    clave_referencia,
    configuraciones_debiles,
    construir_comando_local,
    construir_configuracion_motor,
    construir_plan_cluster,
    derivar_rendimiento,
    extraer_tiempos,
    load_equivalence_helpers,
    load_matrix,
    resolve_profile,
    resumen_muestras,
    verificar_equivalencia,
    weak_workloads,
)
import run_benchmark  # noqa: E402
import summarize_benchmarks  # noqa: E402


def asignar(datos: dict, camino: tuple[str, ...], valor: float) -> None:
    actual = datos
    for clave in camino[:-1]:
        actual = actual.setdefault(clave, {})
    actual[camino[-1]] = valor


class PruebasMatriz(unittest.TestCase):
    def setUp(self) -> None:
        self.matriz = load_matrix()

    def test_perfil_quick_valores_y_semanas(self) -> None:
        perfil = resolve_profile(
            self.matriz, "quick", repetitions=2, warmup=1, sizes=["small"]
        )
        self.assertEqual(perfil["name"], "quick")
        self.assertEqual(perfil["repetitions"], 2)
        self.assertEqual(perfil["problemSizes"], ["small"])
        cargas = weak_workloads(self.matriz, perfil["weakProcessCounts"])
        self.assertEqual([carga.cols for carga in cargas], [12, 24])
        self.assertEqual([carga.cells for carga in cargas], [144, 288])

    def test_perfil_desconocido_falla(self) -> None:
        with self.assertRaises(BenchmarkError):
            resolve_profile(self.matriz, "no-existe")

    def test_configuraciones_debiles_incluye_secuencial_en_todas_las_cargas(self) -> None:
        perfil = resolve_profile(self.matriz, "full")
        configuraciones = configuraciones_debiles(self.matriz, perfil)
        self.assertEqual(
            [config.key for config in configuraciones[1]],
            ["secuencial_p1_t1", "openmp_p1_t2", "openmp_p1_t4", "hibrido_p1_t2"],
        )
        self.assertIn("secuencial_p1_t1", [config.key for config in configuraciones[3]])
        self.assertIn("mpi_p3_t1", [config.key for config in configuraciones[3]])
        self.assertIn("hibrido_p3_t2", [config.key for config in configuraciones[3]])

    def test_configuracion_motor_registra_seed_y_recursos(self) -> None:
        carga = Workload("small", 20, 12, 12)
        config = Configuration("hibrido", 3, 2)
        resultado = construir_configuracion_motor(
            {"gridConfig": {"cellSizeMeters": 50.0}}, carga, config, 42, "id", 3
        )
        self.assertNotIn("seed", resultado)
        self.assertEqual(resultado["benchmarkSeed"], 42)
        self.assertEqual(resultado["engine"], "hibrido")
        self.assertEqual(resultado["mpiProcesses"], 3)
        self.assertEqual(resultado["openmpThreads"], 2)
        self.assertEqual(resultado["gridConfig"]["cols"], 12)
        self.assertEqual(resultado["rows"], 12)


class PruebasComandos(unittest.TestCase):
    def test_comandos_locales_por_modalidad(self) -> None:
        carga = Workload("small", 20, 12, 12)
        config_path = Path("config.json")
        output_path = Path("out.json")
        casos = [
            Configuration("secuencial", 1, 1),
            Configuration("openmp", 1, 4),
            Configuration("mpi", 2, 1),
            Configuration("hibrido", 2, 3),
        ]
        for configuracion in casos:
            comando, env = construir_comando_local(
                configuracion, config_path, output_path, carga
            )
            self.assertTrue(comando)
            self.assertIn("--config", comando)
            self.assertIn("--output", comando)
            self.assertIn(str(config_path), comando)
            self.assertIn(str(output_path), comando)
            if configuracion.engine == "secuencial":
                self.assertNotIn("mpirun", comando[0])
            elif configuracion.engine == "openmp":
                self.assertEqual(env["OMP_NUM_THREADS"], "4")
            elif configuracion.engine == "mpi":
                self.assertEqual(comando[:3], ["mpirun", "-np", "2"])
                self.assertNotIn("--oversubscribe", comando)
            else:
                self.assertEqual(comando[:3], ["mpirun", "-np", "2"])
                self.assertNotIn("--oversubscribe", comando)
                self.assertEqual(env["OMP_NUM_THREADS"], "3")

    def test_comando_local_permite_oversubscribe_solo_diagnostico(self) -> None:
        carga = Workload("small", 20, 12, 12)
        comando, _ = construir_comando_local(
            Configuration("mpi", 2, 1),
            Path("config.json"),
            Path("out.json"),
            carga,
            oversubscribe=True,
        )
        self.assertEqual(comando[:4], ["mpirun", "--oversubscribe", "-np", "2"])

    def test_plan_cluster_usa_scripts_8a(self) -> None:
        carga = Workload("small", 20, 12, 12)
        mpi = construir_plan_cluster(
            Configuration("mpi", 3, 1), "/tmp/config.json", "/tmp/out.json", carga
        )
        hibrido = construir_plan_cluster(
            Configuration("hibrido", 3, 2), "/tmp/config.json", "/tmp/out.json", carga
        )
        self.assertEqual(mpi["launcher"], "hpc/scripts/run-mpi.sh")
        self.assertEqual(hibrido["launcher"], "hpc/scripts/run-hybrid.sh")
        self.assertEqual(mpi["environment"]["HPC_NP"], "3")
        self.assertEqual(hibrido["environment"]["HPC_THREADS"], "2")
        self.assertIn("/opt/agrochaco/config/hostfile", mpi["hostfile"])


class PruebasMetricas(unittest.TestCase):
    def test_tiempos_y_rendimiento(self) -> None:
        tiempos = extraer_tiempos({"executionTimeSeconds": 4.0}, 5.5)
        self.assertEqual(tiempos["computeTimeSeconds"], 4.0)
        self.assertEqual(tiempos["wallTimeSeconds"], 5.5)
        self.assertEqual(tiempos["wallTimeSource"], "external.perf_counter")
        resumen = resumen_muestras([1.0, 2.0, 3.0, 4.0])
        self.assertEqual(resumen["median"], 2.5)
        rendimiento = derivar_rendimiento(2.0, 8.0, 4, karp_flatt=True)
        self.assertEqual(rendimiento["speedup"], 4.0)
        self.assertEqual(rendimiento["efficiencyPercent"], 100.0)
        self.assertAlmostEqual(float(rendimiento["karpFlatt"]), 0.0)

    def test_karp_flatt_no_se_calcula_para_un_proceso(self) -> None:
        rendimiento = derivar_rendimiento(2.0, 4.0, 1, karp_flatt=True)
        self.assertIsNone(rendimiento["karpFlatt"])


class PruebasEquivalencia(unittest.TestCase):
    def test_equivalencia_acepta_carga_identica(self) -> None:
        _, indicadores = load_equivalence_helpers()
        base: dict = {}
        candidato: dict = {}
        for camino in indicadores.values():
            asignar(base, tuple(camino), 10.0)
            asignar(candidato, tuple(camino), 10.0)
        balance = {
            "storageInitialMm": 1.0,
            "storageFinalMm": 2.0,
            "storageChangeMm": 1.0,
            "rootDepthStorageRebaseTotalMm": 0.0,
        }
        base["waterBalanceSummary"] = dict(balance)
        candidato["waterBalanceSummary"] = dict(balance)
        resultado = verificar_equivalencia(base, candidato, {"averageCWSI": 1e-6, "default": 1e-3})
        self.assertTrue(resultado["ok"])
        self.assertTrue(all(todo["ok"] for todo in resultado["indicadores"]))

    def test_equivalencia_rechaza_diferencia_grande(self) -> None:
        _, indicadores = load_equivalence_helpers()
        base: dict = {}
        candidato: dict = {}
        for camino in indicadores.values():
            asignar(base, tuple(camino), 10.0)
            asignar(candidato, tuple(camino), 20.0)
        balance = {
            "storageInitialMm": 1.0,
            "storageFinalMm": 2.0,
            "storageChangeMm": 1.0,
            "rootDepthStorageRebaseTotalMm": 0.0,
        }
        base["waterBalanceSummary"] = dict(balance)
        candidato["waterBalanceSummary"] = dict(balance)
        resultado = verificar_equivalencia(base, candidato, {"averageCWSI": 1e-6, "default": 1e-3})
        self.assertFalse(resultado["ok"])


class PruebasDryRun(unittest.TestCase):
    def test_dry_run_local_escribe_plan_y_reporte(self) -> None:
        with tempfile.TemporaryDirectory() as temporal:
            salida = Path(temporal) / "fase9"
            codigo = run_benchmark.main(
                [
                    "--profile", "quick",
                    "--mode", "local",
                    "--output-dir", str(salida),
                    "--run-name", "smoke",
                    "--reps", "2",
                    "--warmup", "1",
                    "--dry-run",
                ]
            )
            self.assertEqual(codigo, 0)
            raiz = salida / "smoke"
            plan = json.loads((raiz / "plan.json").read_text(encoding="utf-8"))
            reporte = json.loads((raiz / "report.json").read_text(encoding="utf-8"))
            self.assertTrue(plan)
            self.assertEqual(len(reporte["runs"]), len(plan))
            self.assertTrue(reporte["dryRun"])
            self.assertFalse(any((raiz / "raw").glob("*.result.json")))
            self.assertTrue((raiz / "raw").glob("*.config.json"))


class PruebasResumen(unittest.TestCase):
    def test_summarizador_genera_csv_y_json(self) -> None:
        carga_small = {
            "name": "small", "days": 20, "rows": 12, "cols": 12, "cells": 144
        }
        carga_weak = {
            "name": "weak_p2", "days": 30, "rows": 12, "cols": 24, "cells": 288
        }
        corridas = []
        for scaling, carga, engine, procesos, hilos, segundos in (
            ("strong", carga_small, "secuencial", 1, 1, 8.0),
            ("strong", carga_small, "mpi", 2, 1, 4.0),
            ("weak", carga_weak, "secuencial", 1, 1, 10.0),
            ("weak", carga_weak, "mpi", 2, 1, 5.0),
        ):
            corridas.append(
                {
                    "runId": f"{scaling}_{carga['name']}_{engine}_p{procesos}",
                    "scaling": scaling,
                    "kind": "measured",
                    "repetition": 1,
                    "workload": carga,
                    "engine": engine,
                    "processes": procesos,
                    "threads": hilos,
                    "workers": procesos * hilos,
                    "computeTimeSeconds": segundos,
                    "wallTimeSeconds": segundos + 1.0,
                    "launcher": "local",
                    "executionEnvironment": {"mode": "local"},
                }
            )
        reporte = {
            "schema": "agrochaco-benchmark-1",
            "dryRun": False,
            "error": None,
            "mode": "local",
            "profile": {"name": "quick"},
            "seed": 20261130,
            "hardware": {"scope": "local"},
            "prechecks": [],
            "runs": corridas,
            "equivalence": [
                {
                    "scaling": scaling,
                    "workload": workload,
                    "engine": "mpi",
                    "processes": 2,
                    "threads": 1,
                    "ok": True,
                    "indicadores": [
                        {
                            "indicador": "CWSI promedio",
                            "diferencia": 0.0,
                            "tolerancia": 1e-6,
                            "ok": True,
                        }
                    ],
                }
                for scaling, workload in (("strong", "small"), ("weak", "weak_p2"))
            ],
        }
        with tempfile.TemporaryDirectory() as temporal:
            directorio = Path(temporal)
            ruta_reporte = directorio / "report.json"
            ruta_reporte.write_text(
                json.dumps(reporte, ensure_ascii=False), encoding="utf-8"
            )
            codigo = summarize_benchmarks.main(
                ["--report", str(ruta_reporte), "--time-basis", "compute"]
            )
            self.assertEqual(codigo, 0)
            resumen = json.loads((directorio / "resumen.json").read_text(encoding="utf-8"))
            self.assertTrue(resumen["equivalenceOk"])
            self.assertEqual(len(resumen["groups"]), 4)
            self.assertEqual(
                clave_referencia("weak", "weak_p2"),
                ("weak", "weak_p2", "secuencial", 1, 1),
            )
            self.assertTrue((directorio / "mediciones.csv").is_file())
            self.assertTrue((directorio / "equivalencia.csv").is_file())


class PruebasDryRunCluster(unittest.TestCase):
    def test_dry_run_cluster_prepara_hostfile_local(self) -> None:
        with tempfile.TemporaryDirectory() as temporal:
            salida = Path(temporal) / "fase9-cluster"
            codigo = run_benchmark.main(
                [
                    "--profile", "quick",
                    "--mode", "cluster",
                    "--output-dir", str(salida),
                    "--run-name", "smoke-cluster",
                    "--reps", "1",
                    "--warmup", "0",
                    "--dry-run",
                ]
            )
            self.assertEqual(codigo, 0)
            raiz = salida / "smoke-cluster"
            reporte = json.loads((raiz / "report.json").read_text(encoding="utf-8"))
        self.assertTrue(reporte["dryRun"])
        self.assertEqual(reporte["mode"], "cluster")
        self.assertEqual(reporte["hardware"]["scope"], "cluster")
        self.assertFalse(reporte["seedUsedByEngine"])
        self.assertFalse(any((raiz / "raw").glob("*.result.json")))



if __name__ == "__main__":
    unittest.main()
