"""Núcleo stdlib de FASE 9: matriz, comandos, métricas y equivalencia."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import importlib.util
import json
import math
from pathlib import Path
import platform
import shlex
import statistics
from typing import Any, Iterable, Mapping

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MATRIX = ROOT / "benchmarks" / "config" / "benchmark_matrix.json"
MOTOR_BIN = ROOT / "motor" / "bin"
EQUIVALENCE_SCRIPT = ROOT / "motor" / "tests" / "run_equivalence_7b3.py"
ENGINES = ("secuencial", "openmp", "mpi", "hibrido")


class BenchmarkError(RuntimeError):
    pass


@dataclass(frozen=True)
class Workload:
    name: str
    days: int
    rows: int
    cols: int

    @property
    def cells(self) -> int:
        return self.rows * self.cols


@dataclass(frozen=True)
class Configuration:
    engine: str
    processes: int
    threads: int

    @property
    def workers(self) -> int:
        return self.processes * self.threads

    @property
    def key(self) -> str:
        return f"{self.engine}_p{self.processes}_t{self.threads}"


@dataclass(frozen=True)
class RunSpec:
    scaling: str
    workload: Workload
    configuration: Configuration
    kind: str
    index: int

    @property
    def run_id(self) -> str:
        return (
            f"{self.scaling}_{self.workload.name}_{self.configuration.key}_"
            f"{self.kind}{self.index:02d}"
        )


def clave_referencia(scaling: str, workload_name: str) -> tuple[str, str, str, int, int]:
    return (scaling, workload_name, "secuencial", 1, 1)


def load_matrix(path: str | Path | None = None) -> dict[str, Any]:
    ruta = Path(path) if path is not None else DEFAULT_MATRIX
    with ruta.open("r", encoding="utf-8") as handle:
        matriz = json.load(handle)
    if not isinstance(matriz, dict):
        raise BenchmarkError("La matriz de benchmarks debe ser un objeto JSON")
    for clave in ("seed", "baseConfig", "problemSizes", "weakScaling", "profiles", "tolerances"):
        if clave not in matriz:
            raise BenchmarkError(f"Falta '{clave}' en la matriz de benchmarks")
    return matriz


def resolve_profile(
    matriz: Mapping[str, Any],
    nombre: str,
    *,
    repetitions: int | None = None,
    warmup: int | None = None,
    sizes: Iterable[str] | None = None,
) -> dict[str, Any]:
    perfiles = matriz.get("profiles") or {}
    perfil = perfiles.get(nombre)
    if not isinstance(perfil, dict):
        raise BenchmarkError(f"Perfil desconocido: {nombre}")
    resultado = dict(perfil)
    resultado["name"] = nombre
    resultado["repetitions"] = int(
        repetitions if repetitions is not None else perfil.get("repetitions", 5)
    )
    resultado["warmup"] = int(warmup if warmup is not None else perfil.get("warmup", 1))
    if resultado["warmup"] < 0 or resultado["repetitions"] < 1:
        raise BenchmarkError("warmup debe ser >= 0 y repetitions >= 1")
    seleccionadas = list(sizes) if sizes is not None else list(perfil.get("problemSizes") or [])
    disponibles = matriz.get("problemSizes") or {}
    if not seleccionadas:
        raise BenchmarkError("El perfil no define tamaños de problema")
    if any(nombre not in disponibles for nombre in seleccionadas):
        raise BenchmarkError("Hay tamaños de problema solicitados que no existen en la matriz")
    resultado["problemSizes"] = seleccionadas
    return resultado


def workload_from_size(matriz: Mapping[str, Any], nombre: str) -> Workload:
    datos = (matriz.get("problemSizes") or {}).get(nombre)
    if not isinstance(datos, dict):
        raise BenchmarkError(f"Tamaño de problema desconocido: {nombre}")
    return Workload(
        name=nombre,
        days=int(datos["days"]),
        rows=int(datos["rows"]),
        cols=int(datos["cols"]),
    )


def weak_workloads(
    matriz: Mapping[str, Any], process_counts: Iterable[int]
) -> list[Workload]:
    base = (matriz.get("weakScaling") or {}).get("baseWorkPerProcess") or {}
    if not base:
        raise BenchmarkError("Falta weakScaling.baseWorkPerProcess")
    dias, filas, columnas = int(base["days"]), int(base["rows"]), int(base["cols"])
    resultados: list[Workload] = []
    for procesos in process_counts:
        if procesos < 1:
            raise BenchmarkError("Los procesos de escalabilidad débil deben ser >= 1")
        resultados.append(
            Workload(
                name=f"weak_p{procesos}",
                days=dias,
                rows=filas,
                cols=columnas * procesos,
            )
        )
    return resultados


def configuraciones_fuertes(perfil: Mapping[str, Any]) -> list[Configuration]:
    salida: list[Configuration] = []
    for dato in perfil.get("strongConfigurations") or []:
        engine = str(dato["engine"]).lower()
        if engine not in ENGINES:
            raise BenchmarkError(f"Modalidad no admitida: {engine}")
        procesos, hilos = int(dato["processes"]), int(dato["threads"])
        if procesos < 1 or hilos < 1:
            raise BenchmarkError("Procesos e hilos deben ser >= 1")
        salida.append(Configuration(engine, procesos, hilos))
    if not any(config.engine == "secuencial" for config in salida):
        raise BenchmarkError("La matriz debe incluir la configuración secuencial de referencia")
    return salida


def configuraciones_debiles(
    matriz: Mapping[str, Any], perfil: Mapping[str, Any]
) -> dict[int, list[Configuration]]:
    hilos = (matriz.get("weakScaling") or {}).get("threadsByProcess") or {}
    resultados: dict[int, list[Configuration]] = {}
    for procesos in perfil.get("weakProcessCounts") or []:
        procesos = int(procesos)
        configs = [Configuration("secuencial", 1, 1)]
        for cantidad in hilos.get("openmp") or []:
            configs.append(Configuration("openmp", 1, int(cantidad)))
        if procesos > 1:
            configs.append(Configuration("mpi", procesos, 1))
        for cantidad in hilos.get("hibrido") or [2]:
            configs.append(Configuration("hibrido", procesos, int(cantidad)))
        resultados[procesos] = configs
    return resultados


def construir_configuracion_motor(
    base: Mapping[str, Any],
    workload: Workload,
    configuration: Configuration,
    seed: int,
    run_id: str,
    nodes: int,
) -> dict[str, Any]:
    datos = json.loads(json.dumps(base))
    datos["id"] = f"BENCH-{run_id[:48]}"
    datos["name"] = f"Benchmark {workload.name} {configuration.key}"
    datos["description"] = (
        "Carga de benchmark FASE 9; benchmarkSeed etiqueta la corrida, el motor C++ no consume semillas."
    )
    datos["engine"] = configuration.engine
    datos["simulationDays"] = workload.days
    datos["gridConfig"] = {
        "rows": workload.rows,
        "cols": workload.cols,
        "cellSizeMeters": float((datos.get("gridConfig") or {}).get("cellSizeMeters", 50.0)),
    }
    datos["rows"] = workload.rows
    datos["cols"] = workload.cols
    datos.pop("seed", None)
    datos["benchmarkSeed"] = int(seed)
    datos["mpiProcesses"] = configuration.processes
    datos["nodesCount"] = max(1, min(int(nodes), int(configuration.processes)))
    if configuration.engine == "openmp":
        datos["openmpThreads"] = configuration.threads
    elif configuration.engine == "hibrido":
        datos["openmpThreads"] = configuration.threads
    else:
        datos.pop("openmpThreads", None)
    return datos


def _flags_comunes(config_path: Path, output_path: Path, workload: Workload) -> list[str]:
    return [
        "--config", str(config_path),
        "--output", str(output_path),
        "--days", str(workload.days),
        "--rows", str(workload.rows),
        "--cols", str(workload.cols),
    ]


def construir_comando_local(
    configuration: Configuration,
    config_path: Path,
    output_path: Path,
    workload: Workload,
    *,
    mpirun: str = "mpirun",
    oversubscribe: bool = False,
) -> tuple[list[str], dict[str, str]]:
    comun = _flags_comunes(config_path, output_path, workload)
    env: dict[str, str] = {}
    engine = configuration.engine
    if engine == "secuencial":
        return [str(MOTOR_BIN / "agrochaco_secuencial"), *comun], env
    if engine == "openmp":
        env["OMP_NUM_THREADS"] = str(configuration.threads)
        return [
            str(MOTOR_BIN / "agrochaco_openmp"),
            *comun,
            "--threads", str(configuration.threads),
        ], env
    prefijo = [mpirun]
    if oversubscribe:
        prefijo.append("--oversubscribe")
    prefijo += ["-np", str(configuration.processes)]
    if engine == "mpi":
        return [*prefijo, str(MOTOR_BIN / "agrochaco_mpi"), *comun], env
    if engine == "hibrido":
        env["OMP_NUM_THREADS"] = str(configuration.threads)
        return [
            *prefijo,
            str(MOTOR_BIN / "agrochaco_hibrido"),
            *comun,
            "--threads", str(configuration.threads),
        ], env
    raise BenchmarkError(f"Modalidad no admitida: {engine}")


def construir_plan_cluster(
    configuration: Configuration,
    config_container: str,
    output_container: str,
    workload: Workload,
    *,
    hostfile: str = "/opt/agrochaco/config/hostfile",
    engine_dir: str = "/opt/agrochaco/motor/bin",
) -> dict[str, Any]:
    comun = _flags_comunes(Path(config_container), Path(output_container), workload)
    env = {
        "HPC_CONFIG": config_container,
        "HPC_OUTPUT": output_container,
        "HPC_NP": str(configuration.processes),
        "HPC_THREADS": str(configuration.threads),
    }
    engine = configuration.engine
    if engine == "secuencial":
        comando = [f"{engine_dir}/agrochaco_secuencial", *comun]
        lanzador = "docker_exec"
    elif engine == "openmp":
        env["OMP_NUM_THREADS"] = str(configuration.threads)
        comando = [
            f"{engine_dir}/agrochaco_openmp",
            *comun,
            "--threads", str(configuration.threads),
        ]
        lanzador = "docker_exec"
    elif engine == "mpi":
        comando = ["bash", "hpc/scripts/run-mpi.sh", config_container]
        lanzador = "hpc/scripts/run-mpi.sh"
    elif engine == "hibrido":
        comando = ["bash", "hpc/scripts/run-hybrid.sh", config_container]
        lanzador = "hpc/scripts/run-hybrid.sh"
    else:
        raise BenchmarkError(f"Modalidad no admitida: {engine}")
    return {
        "launcher": lanzador,
        "command": comando,
        "containerCommand": shlex.join(comando),
        "environment": env,
        "hostfile": hostfile,
        "configContainerPath": config_container,
        "outputContainerPath": output_container,
    }


def load_equivalence_helpers() -> tuple[Any, dict[str, tuple[str, ...]]]:
    especificacion = importlib.util.spec_from_file_location(
        "agrochaco_equivalence_7b3", EQUIVALENCE_SCRIPT
    )
    if especificacion is None or especificacion.loader is None:
        raise BenchmarkError("No se pudo cargar run_equivalence_7b3.py")
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo.numeric_diff, modulo.INDICATOR_PATHS


def _ruta(datos: Mapping[str, Any], camino: Iterable[str]) -> Any:
    actual: Any = datos
    for clave in camino:
        actual = actual[clave]
    return actual


def verificar_equivalencia(
    base: Mapping[str, Any],
    candidato: Mapping[str, Any],
    tolerancias: Mapping[str, Any],
) -> dict[str, Any]:
    numeric_diff, indicadores = load_equivalence_helpers()
    resultados: list[dict[str, Any]] = []
    ok = True
    for etiqueta, camino in indicadores.items():
        diferencia = float(
            numeric_diff(_ruta(base, camino), _ruta(candidato, camino))
        )
        tolerancia = float(
            tolerancias.get("averageCWSI", 1e-6)
            if etiqueta == "CWSI promedio"
            else tolerancias.get("default", 1e-3)
        )
        cumple = diferencia <= tolerancia
        ok = ok and cumple
        resultados.append(
            {
                "indicador": etiqueta,
                "diferencia": diferencia,
                "tolerancia": tolerancia,
                "ok": cumple,
            }
        )
    def identidad_almacenamiento(datos: Mapping[str, Any]) -> float:
        resumen = datos.get("waterBalanceSummary")
        if not isinstance(resumen, Mapping):
            return math.inf
        return abs(
            (float(resumen.get("storageFinalMm", 0.0)) - float(resumen.get("storageInitialMm", 0.0)))
            - (
                float(resumen.get("storageChangeMm", 0.0))
                + float(resumen.get("rootDepthStorageRebaseTotalMm", 0.0))
            )
        )

    identidad = identidad_almacenamiento(candidato)
    tolerancia_balance = float(tolerancias.get("balance", 1e-8))
    cumple_balance = identidad <= tolerancia_balance
    ok = ok and cumple_balance
    return {
        "ok": bool(ok),
        "indicadores": resultados,
        "identidadAlmacenamientoMm": identidad,
        "toleranciaIdentidadMm": tolerancia_balance,
        "baselineId": base.get("id"),
        "candidateId": candidato.get("id"),
    }


def verificar_recursos_efectivos(
    datos: Mapping[str, Any], configuration: Configuration
) -> dict[str, Any]:
    config = datos.get("config") or {}
    encontrado = str(config.get("engine", "")).lower() == configuration.engine
    if configuration.engine in ("mpi", "hibrido"):
        encontrado = encontrado and int(config.get("mpiProcesses", -1)) == configuration.processes
    if configuration.engine in ("openmp", "hibrido"):
        encontrado = encontrado and int(config.get("openmpThreads", -1)) == configuration.threads
    return {
        "ok": bool(encontrado),
        "esperado": configuration.key,
        "observado": {
            "engine": config.get("engine"),
            "mpiProcesses": config.get("mpiProcesses"),
            "openmpThreads": config.get("openmpThreads"),
        },
    }


def extraer_tiempos(datos: Mapping[str, Any], wall_externo: float) -> dict[str, Any]:
    if "computeTimeSeconds" in datos:
        calculo = float(datos["computeTimeSeconds"])
        origen_calculo = "computeTimeSeconds"
    elif "executionTimeSeconds" in datos:
        calculo = float(datos["executionTimeSeconds"])
        origen_calculo = "executionTimeSeconds"
    else:
        raise BenchmarkError("El JSON del motor no incluye tiempo de cálculo")
    if "totalTimeSeconds" in datos:
        total = float(datos["totalTimeSeconds"])
        origen_total = "totalTimeSeconds"
    elif "wallTimeSeconds" in datos:
        total = float(datos["wallTimeSeconds"])
        origen_total = "wallTimeSeconds"
    else:
        total = float(wall_externo)
        origen_total = "external.perf_counter"
    if not math.isfinite(calculo) or calculo <= 0:
        raise BenchmarkError("El tiempo de cálculo no es finito y positivo")
    if not math.isfinite(total) or total <= 0:
        raise BenchmarkError("El tiempo total no es finito y positivo")
    return {
        "computeTimeSeconds": calculo,
        "computeTimeSource": origen_calculo,
        "wallTimeSeconds": total,
        "wallTimeSource": origen_total,
    }


def cuantil(valores: list[float], fraccion: float) -> float:
    ordenados = sorted(valores)
    if not ordenados:
        raise BenchmarkError("No hay muestras para calcular cuantiles")
    if len(ordenados) == 1:
        return ordenados[0]
    posicion = (len(ordenados) - 1) * fraccion
    bajo = math.floor(posicion)
    alto = math.ceil(posicion)
    if bajo == alto:
        return ordenados[bajo]
    peso = posicion - bajo
    return ordenados[bajo] * (1.0 - peso) + ordenados[alto] * peso


def resumen_muestras(valores: list[float]) -> dict[str, float | int]:
    return {
        "n": len(valores),
        "min": min(valores),
        "q1": cuantil(valores, 0.25),
        "median": statistics.median(valores),
        "q3": cuantil(valores, 0.75),
        "iqr": cuantil(valores, 0.75) - cuantil(valores, 0.25),
        "max": max(valores),
    }


def derivar_rendimiento(
    tiempo: float, baseline: float | None, workers: int, *, karp_flatt: bool
) -> dict[str, float | None]:
    if baseline is None:
        return {"speedup": None, "efficiencyPercent": None, "karpFlatt": None}
    speedup = baseline / tiempo
    efficiency = speedup / workers * 100.0
    valor_kf: float | None = None
    if karp_flatt and workers > 1 and speedup > 0:
        valor_kf = (1.0 / speedup - 1.0 / workers) / (1.0 - 1.0 / workers)
    return {
        "speedup": speedup,
        "efficiencyPercent": efficiency,
        "karpFlatt": valor_kf,
    }


def recoger_hardware_local() -> dict[str, Any]:
    memoria: dict[str, Any] = {}
    ruta = Path("/proc/meminfo")
    if ruta.is_file():
        for linea in ruta.read_text(encoding="utf-8", errors="replace").splitlines():
            if linea.startswith("MemTotal:"):
                partes = linea.split()
                memoria["totalKb"] = int(partes[1]) if len(partes) > 1 else None
                break
    return {
        "scope": "local",
        "capturedAt": datetime.now(timezone.utc).isoformat(),
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "processor": platform.processor() or None,
        "cpuCount": os_cpu_count(),
        "memory": memoria,
    }


def os_cpu_count() -> int | None:
    try:
        return __import__("os").cpu_count()
    except NotImplementedError:
        return None
