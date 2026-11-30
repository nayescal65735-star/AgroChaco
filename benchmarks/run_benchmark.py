"""Ejecuta la matriz de benchmarks FASE 9 en modo local o clúster."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import importlib.util
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import sys
import time
from typing import Any, Iterable, Mapping

from benchmark_core import (
    BenchmarkError,
    MOTOR_BIN,
    ROOT,
    Configuration,
    RunSpec,
    Workload,
    configuraciones_debiles,
    configuraciones_fuertes,
    clave_referencia,
    construir_comando_local,
    construir_configuracion_motor,
    construir_plan_cluster,
    derivar_rendimiento,
    extraer_tiempos,
    load_matrix,
    recoger_hardware_local,
    resolve_profile,
    verificar_equivalencia,
    verificar_recursos_efectivos,
    weak_workloads,
    workload_from_size,
)

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))


@dataclass(frozen=True)
class ExecutionResult:
    command: list[str]
    returncode: int
    stdout: str
    stderr: str
    environment: dict[str, str]
    dryRun: bool


class Executor:
    def __init__(self, *, dry_run: bool = False, default_timeout: float = 300.0) -> None:
        self.dry_run = dry_run
        self.default_timeout = default_timeout

    def execute(
        self,
        command: list[str],
        *,
        env: Mapping[str, str] | None = None,
        cwd: Path | None = None,
        timeout: float | None = None,
    ) -> ExecutionResult:
        entorno = dict(os.environ)
        if env:
            entorno.update({str(clave): str(valor) for clave, valor in env.items()})
        if self.dry_run:
            return ExecutionResult(command, 0, "", "", dict(env or {}), True)
        proceso = subprocess.Popen(
            command,
            cwd=str(cwd or ROOT),
            env=entorno,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        try:
            stdout, stderr = proceso.communicate(timeout=timeout or self.default_timeout)
        except subprocess.TimeoutExpired:
            self._terminar(proceso)
            raise BenchmarkError(f"Timeout ejecutando: {shlex.join(command)}")
        if proceso.returncode != 0:
            raise BenchmarkError(
                f"Comando falló ({proceso.returncode}): {shlex.join(command)}\n"
                f"stdout:\n{stdout}\nstderr:\n{stderr}"
            )
        return ExecutionResult(command, 0, stdout, stderr, dict(env or {}), False)

    @staticmethod
    def _terminar(proceso: subprocess.Popen[str]) -> None:
        if os.name != "posix":
            proceso.kill()
            proceso.communicate()
            return
        try:
            os.killpg(os.getpgid(proceso.pid), signal.SIGTERM)
            proceso.communicate(timeout=5)
        except Exception:
            try:
                os.killpg(os.getpgid(proceso.pid), signal.SIGKILL)
            except Exception:
                pass
            proceso.communicate()

    def ensure_container_dir(self, ruta: str, contenedor: str) -> ExecutionResult:
        return self.execute(
            ["docker", "exec", "-u", "hpcuser", "-e", "HOME=/home/hpcuser", contenedor,
             "mkdir", "-p", ruta]
        )

    def copy_to_container(self, origen: Path, destino: str, contenedor: str) -> ExecutionResult:
        return self.execute(
            ["docker", "cp", str(origen), f"{contenedor}:{destino}"]
        )

    def copy_from_container(self, origen: str, destino: Path, contenedor: str) -> ExecutionResult:
        return self.execute(
            ["docker", "cp", f"{contenedor}:{origen}", str(destino)]
        )


def _hpc_service() -> Any:
    ruta_modulo = ROOT / "backend" / "app" / "services" / "hpc_service.py"
    especificacion = importlib.util.spec_from_file_location(
        "agrochaco_hpc_service_benchmark", ruta_modulo
    )
    if especificacion is None or especificacion.loader is None:
        raise BenchmarkError("No se pudo cargar backend/app/services/hpc_service.py")
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo


def entorno_local(configuracion: Mapping[str, Any]) -> dict[str, Any]:
    servicio = _hpc_service()
    datos = servicio.entorno_local(configuracion)
    datos["scope"] = "local"
    datos["engineLocation"] = "worker"
    return datos


def entorno_cluster(
    service_config: Any,
    configuracion: Mapping[str, Any],
    lanzador: str,
    observed_hosts: Iterable[str] | None = None,
) -> dict[str, Any]:
    slots = service_config.leer_slots()
    engine = str(configuracion.get("engine", "")).lower()
    procesos = int(configuracion.get("mpiProcesses", 1))
    hilos = int(configuracion.get("openmpThreads", 1))
    nodos_planificados = list(slots)[: max(1, min(len(slots), procesos))]
    hosts_preflight = list(dict.fromkeys(str(host) for host in (observed_hosts or [])))
    hosts_observados = []
    return {
        "mode": "cluster",
        "scope": "cluster",
        "engine": engine,
        "engineLocation": "agrochaco-master",
        "requested": {
            "processes": procesos,
            "threads": hilos,
            "nodes": len(nodos_planificados),
        },
        "planned": {
            "processes": procesos,
            "threads": hilos,
            "workers": procesos * hilos,
            "nodes": nodos_planificados,
            "nodeCount": len(nodos_planificados),
            "hostfileSlots": dict(slots),
        },
        "preflight": {
            "nodes": hosts_preflight,
            "source": "mpi_probe" if hosts_preflight else None,
            "isSimulationEvidence": False,
        },
        "observed": {
            "placementObserved": False,
            "consistent": False,
            "nodes": hosts_observados,
            "nodeCount": len(hosts_observados),
            "hosts": hosts_observados,
            "ranks": [],
            "source": None,
            "engine": None,
            "mpiProcesses": None,
            "openmpThreads": None,
        },
        "placementObserved": bool(hosts_observados),
        "observedHosts": hosts_observados,
        "master": service_config.master,
        "hostfile": "/opt/agrochaco/config/hostfile",
        "launcher": lanzador,
        "ssh": {"exposedPorts": False, "dockerSocket": False},
    }


def recoger_hardware_cluster(executor: Executor, contenedor: str) -> dict[str, Any]:
    local = recoger_hardware_local()
    comando = (
        "printf 'nproc='; nproc; "
        "grep -m1 'model name' /proc/cpuinfo || true; "
        "grep -m1 'MemTotal:' /proc/meminfo || true"
    )
    resultado = executor.execute(
        ["docker", "exec", "-u", "hpcuser", "-e", "HOME=/home/hpcuser",
         contenedor, "/bin/bash", "-lc", comando]
    )
    return {
        "scope": "cluster",
        "capturedAt": datetime.now(timezone.utc).isoformat(),
        "host": local,
        "masterContainer": contenedor,
        "masterProc": resultado.stdout.strip(),
        "dryRun": resultado.dryRun,
    }


def construir_especificaciones(
    matriz: Mapping[str, Any], perfil: Mapping[str, Any], scaling: str
) -> list[RunSpec]:
    especificaciones: list[RunSpec] = []
    if scaling in ("strong", "both"):
        configuraciones = configuraciones_fuertes(perfil)
        for nombre in perfil["problemSizes"]:
            carga = workload_from_size(matriz, nombre)
            for configuracion in configuraciones:
                especificaciones.extend(
                    _especificaciones_configuracion("strong", carga, configuracion, perfil)
                )
    if scaling in ("weak", "both"):
        por_procesos = configuraciones_debiles(matriz, perfil)
        cargas = weak_workloads(matriz, perfil.get("weakProcessCounts") or [])
        for carga in cargas:
            procesos = int(carga.name.removeprefix("weak_p"))
            for configuracion in por_procesos.get(procesos, []):
                especificaciones.extend(
                    _especificaciones_configuracion("weak", carga, configuracion, perfil)
                )
    return especificaciones


def _especificaciones_configuracion(
    scaling: str, carga: Workload, configuracion: Configuration, perfil: Mapping[str, Any]
) -> list[RunSpec]:
    return [
        RunSpec(scaling, carga, configuracion, "warmup", indice + 1)
        for indice in range(int(perfil["warmup"]))
    ] + [
        RunSpec(scaling, carga, configuracion, "measured", indice + 1)
        for indice in range(int(perfil["repetitions"]))
    ]


def _clave_equivalencia(spec: RunSpec) -> tuple[str, str, str, int, int]:
    return (
        spec.scaling,
        spec.workload.name,
        spec.configuration.engine,
        spec.configuration.processes,
        spec.configuration.threads,
    )


def _clave_base(spec: RunSpec) -> tuple[str, str, str, int, int]:
    return clave_referencia(spec.scaling, spec.workload.name)


def ejecutar(args: argparse.Namespace) -> int:
    matriz = load_matrix(args.matrix)
    perfil = resolve_profile(
        matriz,
        args.profile,
        repetitions=args.repetitions,
        warmup=args.warmup,
        sizes=args.sizes,
    )
    semilla = int(args.seed if args.seed is not None else matriz["seed"])
    especificaciones = construir_especificaciones(matriz, perfil, args.scaling)
    if not especificaciones:
        raise BenchmarkError("La combinación de perfil y escalabilidad no generó ejecuciones")
    claves = {_clave_equivalencia(spec) for spec in especificaciones}
    for spec in especificaciones:
        if spec.scaling == "weak" and _clave_base(spec) not in claves:
            raise BenchmarkError(
                f"Falta referencia secuencial para la carga débil {spec.workload.name}"
            )

    marca = args.run_name or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    raiz = Path(args.output_dir).resolve() / marca
    crudos = raiz / "raw"
    crudos.mkdir(parents=True, exist_ok=False)
    executor = Executor(dry_run=args.dry_run, default_timeout=float(perfil.get("timeoutSeconds", 300)))

    servicio = None
    contenedor = os.getenv("HPC_MASTER_CONTAINER", "agrochaco-master")
    if args.mode == "cluster":
        hostfile_local = ROOT / "hpc" / "config" / "hostfile"
        valores = {
            **os.environ,
            "AGROCHACO_MPI_EXECUTION": "cluster",
            "AGROCHACO_HPC_HOSTFILE_LOCAL": str(hostfile_local),
        }
        servicio = _hpc_service().HPCConfig.from_env(valores)
        servicio.leer_slots()

    hardware = (
        recoger_hardware_cluster(executor, contenedor)
        if args.mode == "cluster"
        else recoger_hardware_local()
    )
    prechecks: list[dict[str, Any]] = []
    hosts_observados: list[str] = []
    if args.mode == "cluster" and not args.dry_run:
        max_procesos = max(
            spec.configuration.processes
            for spec in especificaciones
            if spec.configuration.engine in ("mpi", "hibrido")
        )
        entorno_precheck = dict(os.environ, HPC_NP=str(max_procesos))
        for script in ("check-dns.sh", "check-ssh.sh", "check-placement.sh"):
            resultado = executor.execute(
                ["bash", f"hpc/scripts/{script}"], env=entorno_precheck
            )
            hallazgos = (
                _hpc_service().parsear_placement(f"{resultado.stdout}\n{resultado.stderr}")
                if script == "check-placement.sh"
                else []
            )
            if script == "check-placement.sh":
                if not _hpc_service().placement_consistente(
                    hallazgos, max_procesos
                ):
                    raise BenchmarkError("Placement previo inconsistente")
                hosts_observados = list(
                    dict.fromkeys(str(hallazgo["host"]) for hallazgo in hallazgos)
                )
            prechecks.append(
                {
                    "script": script,
                    "ok": True,
                    "stdout": resultado.stdout.strip(),
                    "observedNodes": hosts_observados if hallazgos else [],
                }
            )

    base_config = Path(matriz["baseConfig"])
    if not base_config.is_absolute():
        base_config = ROOT / base_config
    with base_config.open("r", encoding="utf-8") as handle:
        configuracion_base = json.load(handle)

    reporte: dict[str, Any] = {
        "schema": "agrochaco-benchmark-1",
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "profile": perfil,
        "mode": args.mode,
        "seed": semilla,
        "seedUsedByEngine": False,
        "matrix": str(args.matrix),
        "baseConfig": str(base_config),
        "hardware": hardware,
        "prechecks": prechecks,
        "equivalence": [],
        "runs": [],
        "dryRun": args.dry_run,
        "oversubscribe": args.oversubscribe,
    }
    plan: list[dict[str, Any]] = []
    salidas_equivalencia: dict[tuple[str, str, str, int, int], dict[str, Any]] = {}
    comparaciones_realizadas: set[tuple[str, str, str, int, int]] = set()
    tolerancias = matriz.get("tolerances") or {}

    try:
        for spec in especificaciones:
            id_execucion = spec.run_id
            datos_config = construir_configuracion_motor(
                configuracion_base,
                spec.workload,
                spec.configuration,
                semilla,
                id_execucion,
                len(servicio.nodes) if servicio is not None else 1,
            )
            ruta_config = crudos / f"{id_execucion}.config.json"
            ruta_salida = crudos / f"{id_execucion}.result.json"
            with ruta_config.open("w", encoding="utf-8", newline="\n") as handle:
                json.dump(datos_config, handle, indent=2, ensure_ascii=False)

            if args.mode == "local":
                comando, env_especifico = construir_comando_local(
                    spec.configuration,
                    ruta_config,
                    ruta_salida,
                    spec.workload,
                    oversubscribe=args.oversubscribe,
                )
                entorno_ejecucion = entorno_local(datos_config)
                lanzador = "local"
            else:
                ruta_config_contenedor = (
                    f"/opt/agrochaco/results/fase9/{marca}/{ruta_config.name}"
                )
                ruta_salida_contenedor = (
                    f"/opt/agrochaco/results/fase9/{marca}/{ruta_salida.name}"
                )
                plan_cluster = construir_plan_cluster(
                    spec.configuration,
                    ruta_config_contenedor,
                    ruta_salida_contenedor,
                    spec.workload,
                )
                comando = plan_cluster["command"]
                env_especifico = plan_cluster["environment"]
                lanzador = plan_cluster["launcher"]

                if lanzador == "docker_exec":
                    comando = [
                        "docker", "exec",
                        "-u", "hpcuser",
                        "-e", "HOME=/home/hpcuser",
                    ]
                    for clave, valor in env_especifico.items():
                        comando.extend(["-e", f"{clave}={valor}"])
                    comando.extend([contenedor, *plan_cluster["command"]])

                entorno_ejecucion = entorno_cluster(
                    servicio, datos_config, lanzador, hosts_observados
                )

            registro: dict[str, Any] = {
                "runId": id_execucion,
                "scaling": spec.scaling,
                "kind": spec.kind,
                "repetition": spec.index,
                "workload": {
                    "name": spec.workload.name,
                    "days": spec.workload.days,
                    "rows": spec.workload.rows,
                    "cols": spec.workload.cols,
                    "cells": spec.workload.cells,
                },
                "engine": spec.configuration.engine,
                "processes": spec.configuration.processes,
                "threads": spec.configuration.threads,
                "workers": spec.configuration.workers,
                "configPath": str(ruta_config.relative_to(raiz)),
                "outputPath": str(ruta_salida.relative_to(raiz)),
                "command": comando,
                "commandText": shlex.join(str(parte) for parte in comando),
                "environment": env_especifico,
                "executionEnvironment": entorno_ejecucion,
                "launcher": lanzador,
            }
            plan.append(
                {
                    "runId": id_execucion,
                    "command": comando,
                    "environment": env_especifico,
                    "launcher": lanzador,
                }
            )

            if args.dry_run:
                registro["dryRun"] = True
                reporte["runs"].append(registro)
                continue

            inicio = time.perf_counter()
            if args.mode == "cluster":
                executor.ensure_container_dir(
                    f"/opt/agrochaco/results/fase9/{marca}", contenedor
                )
                executor.copy_to_container(ruta_config, ruta_config_contenedor, contenedor)
            execution = executor.execute(
                comando,
                env=env_especifico,
                timeout=float(perfil.get("timeoutSeconds", 300)),
            )
            if args.mode == "cluster":
                executor.copy_from_container(ruta_salida_contenedor, ruta_salida, contenedor)
            wall_externo = time.perf_counter() - inicio
            with ruta_salida.open("r", encoding="utf-8") as handle:
                salida = json.load(handle)
            if salida.get("status") != "completed":
                raise BenchmarkError(f"El motor no completó {id_execucion}")
            registro.update(extraer_tiempos(salida, wall_externo))
            registro["stdout"] = execution.stdout[-4000:]
            registro["stderr"] = execution.stderr[-4000:]
            reporte["runs"].append(registro)

            recursos = verificar_recursos_efectivos(salida, spec.configuration)
            if not recursos["ok"]:
                raise BenchmarkError(
                    f"Recursos efectivos incorrectos en {id_execucion}: {recursos}"
                )
            observado = entorno_ejecucion["observed"]
            observado["engine"] = recursos["observado"]["engine"]
            observado["mpiProcesses"] = recursos["observado"]["mpiProcesses"]
            observado["openmpThreads"] = recursos["observado"]["openmpThreads"]

            if args.mode == "cluster" and spec.configuration.engine in ("mpi", "hibrido"):
                modulo_hpc = _hpc_service()
                evidencia = modulo_hpc.validar_observacion_motor(
                    modulo_hpc.observacion_motor(salida),
                    spec.configuration.processes,
                )

                hosts = evidencia["hosts"]
                ranks = evidencia["ranks"]
                planificados = entorno_ejecucion["planned"]["nodes"]

                if set(hosts) != set(planificados):
                    raise BenchmarkError(
                        f"Nodos observados {hosts} distintos del plan {planificados}"
                    )

                observado.update({
                    "placementObserved": True,
                    "consistent": True,
                    "nodes": hosts,
                    "nodeCount": len(hosts),
                    "hosts": hosts,
                    "ranks": ranks,
                    "source": "motor",
                    "identitySource": "MPI_Get_processor_name",
                })

                entorno_ejecucion["placementObserved"] = True
                entorno_ejecucion["observedHosts"] = hosts
                entorno_ejecucion["observedRanks"] = ranks

            elif args.mode == "cluster":
                observado["consistent"] = None

            registro["resourceValidation"] = recursos

            clave_actual = _clave_equivalencia(spec)
            salidas_equivalencia.setdefault(clave_actual, salida)
            if spec.configuration.engine != "secuencial":
                clave_base = _clave_base(spec)
                if clave_base not in salidas_equivalencia:
                    raise BenchmarkError(
                        f"No hay referencia secuencial para {spec.workload.name}"
                    )
                comparacion = verificar_equivalencia(
                    salidas_equivalencia[clave_base], salida, tolerancias
                )
                comparacion.update(
                    {
                        "scaling": spec.scaling,
                        "workload": spec.workload.name,
                        "engine": spec.configuration.engine,
                        "processes": spec.configuration.processes,
                        "threads": spec.configuration.threads,
                        "baselineKind": "sequential_same_workload",
                        "runId": id_execucion,
                        "repetition": spec.index,
                        "kind": spec.kind,
                    }
                )
                reporte["equivalence"].append(comparacion)
                comparaciones_realizadas.add(clave_actual)
                if not comparacion["ok"]:
                    raise BenchmarkError(
                        f"Equivalencia numérica fallida en {id_execucion}: {comparacion}"
                    )
    except Exception as error:
        reporte["error"] = str(error)
        (raiz / "plan.json").write_text(
            json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n"
        )
        (raiz / "report.json").write_text(
            json.dumps(reporte, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n"
        )
        raise

    (raiz / "plan.json").write_text(
        json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n"
    )
    (raiz / "report.json").write_text(
        json.dumps(reporte, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n"
    )
    print(f"Informe: {raiz / 'report.json'}")
    print(f"Ejecuciones planificadas: {len(especificaciones)}")
    print(f"Modo: {args.mode} | perfil: {args.profile} | semilla: {semilla}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", default=str(ROOT / "benchmarks/config/benchmark_matrix.json"))
    parser.add_argument("--profile", choices=("quick", "full"), default="full")
    parser.add_argument("--mode", choices=("local", "cluster"), default="local")
    parser.add_argument("--output-dir", default=str(ROOT / "results/fase9"))
    parser.add_argument("--run-name")
    parser.add_argument("--repetitions", "--reps", dest="repetitions", type=int)
    parser.add_argument("--warmup", type=int)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--sizes", nargs="+")
    parser.add_argument("--scaling", choices=("strong", "weak", "both"), default="both")
    parser.add_argument(
        "--oversubscribe",
        action="store_true",
        help="Sólo diagnóstico: permite más ranks MPI que slots; no usar en mediciones oficiales",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        return ejecutar(args)
    except BenchmarkError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
