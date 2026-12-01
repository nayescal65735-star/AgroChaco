"""Servicio de ejecución y coordinación para los motores C++17 de AgroChaco.

Gestiona:
1. Resolución y validación estricta de rutas y ejecutables C++17.
2. Validación de seguridad en identificadores de simulación (prevención de Path Traversal).
3. Construcción del JSON de configuración a partir de PostgreSQL.
4. Creación y limpieza garantizada de archivos temporales de entrada y salida.
5. Construcción de argumentos CLI y ejecución mediante subprocess.run (sin shell=True).
6. Captura de métricas, validación de estado completed y guardado persistente en results/simulations/.
7. Persistencia transaccional atómica de métricas HPC y biofísicas en PostgreSQL mediante SimulationRepository.
"""

from decimal import Decimal, ROUND_HALF_UP
import json
import logging
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.repository import SimulationRepository
from app.services.hpc_service import observacion_motor
from app.models.parametro import (
    canonizar_humedad_inicial,
    soil_moisture_limits,
    sincronizar_humedad_json,
    validar_humedad_inicial,
    validar_soil_type,
)
from app.models.rendimiento import Rendimiento
from app.models.simulacion import Simulacion

logger = logging.getLogger("agrochaco.motor_service")

# Ruta raíz del proyecto AgroChaco (/home/.../AgroChaco)
PROJECT_ROOT = Path(__file__).resolve().parents[3]


TIEMPO_QUANTUM = Decimal("0.000000001")
SPEEDUP_QUANTUM = Decimal("0.0001")
EFICIENCIA_QUANTUM = Decimal("0.0001")
CLAVES_COMPARABILIDAD = (
    "zone",
    "soilType",
    "cornVariety",
    "plantingDate",
    "initialMoisturePercent",
    "droughtScenario",
    "simulationDays",
    "gridConfig",
)


def _decimal_hpc_metric(raw_value: Any) -> Decimal | None:
    """Convierte una métrica numérica medida a Decimal, o None si no es medible."""
    if raw_value is None:
        return None
    try:
        value = float(raw_value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value <= 0.0:
        return None
    return Decimal(str(value))


def _cuantizar_tiempo(valor: Decimal) -> Decimal:
    return valor.quantize(TIEMPO_QUANTUM, rounding=ROUND_HALF_UP)


def _cuantizar_speedup(valor: Decimal) -> Decimal:
    return valor.quantize(SPEEDUP_QUANTUM, rounding=ROUND_HALF_UP)


def _cuantizar_eficiencia(valor: Decimal) -> Decimal:
    return valor.quantize(EFICIENCIA_QUANTUM, rounding=ROUND_HALF_UP)


def _normalizar_config_comparable(config_dict: dict[str, Any]) -> dict[str, Any] | None:
    try:
        soil_type = validar_soil_type(config_dict.get("soilType"))
        humedad = canonizar_humedad_inicial(config_dict.get("initialMoisturePercent"))
        validar_humedad_inicial(humedad, soil_type)
        grid = config_dict.get("gridConfig") or {}
        rows = int(grid.get("rows", config_dict.get("rows", 0)))
        cols = int(grid.get("cols", config_dict.get("cols", 0)))
        cell_size = float(grid.get("cellSizeMeters", config_dict.get("cellSizeMeters", 0.0)))
        if rows <= 0 or cols <= 0 or not math.isfinite(cell_size) or cell_size <= 0:
            return None
        return {
            "zone": str(config_dict.get("zone", "")).strip().lower(),
            "soilType": soil_type,
            "cornVariety": str(config_dict.get("cornVariety", "")).strip().lower(),
            "plantingDate": str(config_dict.get("plantingDate", "")),
            "initialMoisturePercent": float(humedad),
            "droughtScenario": str(config_dict.get("droughtScenario", "")).strip().lower(),
            "simulationDays": int(config_dict.get("simulationDays", 0)),
            "gridConfig": {
                "rows": rows,
                "cols": cols,
                "cellSizeMeters": cell_size,
            },
        }
    except Exception:
        return None


def _alcance_medicion(entorno: Any) -> str | None:
    if not isinstance(entorno, dict):
        return None
    modo = str(entorno.get("mode", "")).strip().lower()
    if modo == "distributed":
        return "distributed_wall_clock"
    if modo == "local":
        return "local_wall_clock"
    return None


def _identidad_entorno(entorno: Any) -> dict[str, Any] | None:
    if not isinstance(entorno, dict):
        return None
    observado = entorno.get("observed") if isinstance(entorno.get("observed"), dict) else {}
    hosts = observado.get("hosts")
    if not isinstance(hosts, list):
        hosts = entorno.get("observedHosts")
    hosts_norm = sorted({str(h).strip().lower() for h in (hosts or []) if str(h).strip()})
    modo = str(entorno.get("mode", "")).strip().lower() or None
    alcance = _alcance_medicion(entorno)
    node_kind = str(observado.get("nodeKind", "")).strip().lower() or None
    return {
        "mode": modo,
        "measurementScope": alcance,
        "hosts": hosts_norm,
        "nodeKind": node_kind,
    }


def _entornos_comparables(actual: dict[str, Any] | None, referencia: dict[str, Any] | None) -> bool:
    if not actual or not referencia:
        return False
    if actual.get("measurementScope") != referencia.get("measurementScope"):
        return False
    if actual.get("mode") != referencia.get("mode"):
        return False
    hosts_a = actual.get("hosts") or []
    hosts_r = referencia.get("hosts") or []
    # Sin evidencia de identidad de host no se compara automáticamente.
    if not hosts_a or not hosts_r:
        return False
    if hosts_a != hosts_r:
        return False
    kind_a = actual.get("nodeKind")
    kind_r = referencia.get("nodeKind")
    if kind_a and kind_r and kind_a != kind_r:
        return False
    return True


def _firma_comparabilidad(config_dict: dict[str, Any], output_data: dict[str, Any]) -> dict[str, Any] | None:
    comparable = _normalizar_config_comparable(config_dict)
    if comparable is None:
        return None
    output_config = output_data.get("config") or {}
    if not isinstance(output_config, dict):
        output_config = {}
    version_modelo = output_config.get("modelVersion") or output_data.get("modelVersion")
    entorno = output_data.get("executionEnvironment")
    alcance = _alcance_medicion(entorno)
    identidad_entorno = _identidad_entorno(entorno)
    return {
        **comparable,
        # Si no hay versión de modelo reportada, no se fabrica comparabilidad.
        "modelVersion": (
            str(version_modelo).strip()
            if version_modelo is not None and str(version_modelo).strip()
            else None
        ),
        "measurementScope": alcance,
        "executionEnvironment": identidad_entorno,
    }


def _configs_comparables(actual: dict[str, Any] | None, referencia: dict[str, Any] | None) -> bool:
    if not actual or not referencia:
        return False
    for clave in CLAVES_COMPARABILIDAD:
        if actual.get(clave) != referencia.get(clave):
            return False
    if not actual.get("modelVersion") or not referencia.get("modelVersion"):
        return False
    if actual.get("modelVersion") != referencia.get("modelVersion"):
        return False
    if not _entornos_comparables(actual.get("executionEnvironment"), referencia.get("executionEnvironment")):
        return False
    return True


def _recursos_efectivos(modalidad: str, hilos: int, procesos: int) -> int | None:
    if hilos <= 0 or procesos <= 0:
        return None
    if modalidad == "secuencial":
        return 1
    if modalidad == "openmp":
        return hilos if procesos == 1 else None
    if modalidad == "mpi":
        return procesos if hilos == 1 else None
    if modalidad == "hibrido":
        return procesos * hilos
    return None


class MotorServiceError(Exception):
    """Excepción base para errores del servicio del motor."""


class MotorNotFoundError(MotorServiceError):
    """El binario ejecutable del motor no existe o no tiene permisos de ejecución."""


class MotorTimeoutError(MotorServiceError):
    """La ejecución del motor excedió el tiempo límite configurado."""


class MotorExecutionError(MotorServiceError):
    """El proceso del motor retornó un código de error o stderr adverso."""


class MotorOutputError(MotorServiceError):
    """El archivo de resultados JSON no fue generado o es inválido."""


class MotorSecurityError(MotorServiceError):
    """Intento de evasión de seguridad o manipulación de rutas (Path Traversal)."""


class MotorService:
    """Coordinador de ejecución de los motores biofísicos paralelos en C++17."""

    EXECUTABLE_NAMES = {
        "secuencial": "agrochaco_secuencial",
        "openmp": "agrochaco_openmp",
        "mpi": "agrochaco_mpi",
        "hibrido": "agrochaco_hibrido",
    }

    @classmethod
    def resolver_raiz(cls) -> Path:
        """Retorna la ruta raíz canónica del proyecto AgroChaco."""
        return PROJECT_ROOT.resolve()

    @classmethod
    def validar_simulation_id(cls, simulation_id: str) -> str:
        """Valida que el identificador de simulación sea seguro y prevenga Path Traversal.

        Reglas:
        - No nulo ni vacío.
        - Longitud máxima de 64 caracteres.
        - Solo caracteres alfanuméricos, guiones y guiones bajos (^[a-zA-Z0-9_-]+$).
        - Rechazo estricto de secuencias '.', '/', '\\' o bytes nulos.
        """
        if not simulation_id or not isinstance(simulation_id, str):
            raise MotorSecurityError("El identificador de simulación no puede ser nulo ni vacío.")

        sim_id_clean = simulation_id.strip()

        if any(char in sim_id_clean for char in ("/", "\\", "\x00")) or ".." in sim_id_clean:
            raise MotorSecurityError(
                f"Secuencia de ruta no permitida en simulation_id: '{simulation_id}'"
            )

        if not re.match(r"^[a-zA-Z0-9_\-]{1,64}$", sim_id_clean):
            raise MotorSecurityError(
                f"El identificador '{simulation_id}' contiene caracteres no permitidos. "
                "Solo se permiten caracteres alfanuméricos, guiones (-) y guiones bajos (_)."
            )

        return sim_id_clean

    @classmethod
    def resolver_ejecutable(cls, engine: str) -> Path:
        """Resuelve y valida la existencia del binario C++ correspondiente a la modalidad."""
        nombre_binario = cls.EXECUTABLE_NAMES.get(engine)
        if not nombre_binario:
            raise ValueError(
                f"Modalidad de motor no reconocida: '{engine}'. "
                f"Permitidas: {list(cls.EXECUTABLE_NAMES.keys())}"
            )

        bin_dir = cls.resolver_raiz() / "motor" / "bin"
        executable_path = (bin_dir / nombre_binario).resolve()

        if not executable_path.is_file():
            raise MotorNotFoundError(
                f"No se encontró el ejecutable del motor '{engine}' en: {executable_path}. "
                "Asegúrate de haber compilado el proyecto con CMake."
            )

        if not os.access(executable_path, os.X_OK):
            raise MotorNotFoundError(
                f"El archivo '{executable_path}' existe pero no tiene permisos de ejecución."
            )

        return executable_path

    @classmethod
    def construir_configuracion_json(
        cls,
        simulation_id: str,
        config_dict: dict[str, Any],
    ) -> dict[str, Any]:
        """Construye el diccionario de configuración compatible con JsonSerializer::parseConfig."""
        sim_id_seguro = cls.validar_simulation_id(simulation_id)
        grid_config = config_dict.get("gridConfig") or {}
        rows = int(grid_config.get("rows", config_dict.get("rows", 100)))
        cols = int(grid_config.get("cols", config_dict.get("cols", 100)))
        cell_size = float(grid_config.get("cellSizeMeters", config_dict.get("cellSizeMeters", 50.0)))
        soil_type = validar_soil_type(config_dict.get("soilType"))
        soil_low, soil_high = soil_moisture_limits(soil_type)
        default_moisture = float((soil_low + soil_high) / Decimal(2))
        humedad = canonizar_humedad_inicial(
            config_dict.get("initialMoisturePercent", default_moisture)
        )
        validar_humedad_inicial(humedad, soil_type)

        config_normalizada: dict[str, Any] = {
            "id": sim_id_seguro,
            "name": config_dict.get("name", f"Simulación {sim_id_seguro}"),
            "description": config_dict.get("description", "Ejecución generada desde AgroChaco API"),
            "zone": config_dict.get("zone", "yacuiba"),
            "zoneName": config_dict.get("zoneName", "Yacuiba"),
            "department": config_dict.get("department", "Tarija"),
            "soilType": soil_type,
            "cornVariety": config_dict.get("cornVariety", "iniaf_h1"),
            "plantingDate": str(config_dict.get("plantingDate", "2026-11-20")),
            "simulationDays": int(config_dict.get("simulationDays", 120)),
            "initialMoisturePercent": float(humedad),
            "droughtScenario": config_dict.get("droughtScenario", "moderado_ssp245"),
            "engine": config_dict.get("engine", "secuencial"),
            "rows": rows,
            "cols": cols,
            "cellSizeMeters": cell_size,
            "gridConfig": {
                "rows": rows,
                "cols": cols,
                "cellSizeMeters": cell_size,
            },
        }

        if config_dict.get("openmpThreads") is not None:
            config_normalizada["openmpThreads"] = int(config_dict["openmpThreads"])
        if config_dict.get("mpiProcesses") is not None:
            config_normalizada["mpiProcesses"] = int(config_dict["mpiProcesses"])
        if config_dict.get("nodesCount") is not None:
            config_normalizada["nodesCount"] = int(config_dict["nodesCount"])

        return config_normalizada

    @classmethod
    def construir_comando_cli(
        cls,
        engine: str,
        executable_path: Path,
        config_path: Path,
        output_path: Path,
        days: int,
        rows: int,
        cols: int,
        threads: int | None = None,
        processes: int | None = None,
    ) -> list[str]:
        """Construye la lista de argumentos CLI para invocar el motor de forma segura sin shell=True."""
        base_args = [
            "--config", str(config_path),
            "--days", str(days),
            "--rows", str(rows),
            "--cols", str(cols),
            "--output", str(output_path),
        ]

        if engine == "secuencial":
            return [str(executable_path)] + base_args

        if engine == "openmp":
            hilos = threads or 2
            return [str(executable_path)] + base_args + ["--threads", str(hilos)]

        if engine == "mpi":
            procesos = processes or 2
            return [
                "mpirun",
                "--oversubscribe",
                "-np", str(procesos),
                str(executable_path),
            ] + base_args

        if engine == "hibrido":
            procesos = processes or 2
            hilos = threads or 2
            return [
                "mpirun",
                "--oversubscribe",
                "-np", str(procesos),
                str(executable_path),
            ] + base_args + ["--threads", str(hilos)]

        raise ValueError(f"Modalidad de motor no soportada: {engine}")

    @classmethod
    def ejecutar(
        cls,
        simulation_id: str,
        config_dict: dict[str, Any],
        timeout_seconds: int = 120,
    ) -> dict[str, Any]:
        """Ejecuta el motor C++17 en un subproceso aislado, valida el resultado y persiste el JSON detallado."""
        sim_id_seguro = cls.validar_simulation_id(simulation_id)
        engine = str(config_dict.get("engine", "secuencial")).lower()
        executable_path = cls.resolver_ejecutable(engine)
        config_data = cls.construir_configuracion_json(sim_id_seguro, config_dict)

        days = int(config_data["simulationDays"])
        rows = int(config_data["gridConfig"]["rows"])
        cols = int(config_data["gridConfig"]["cols"])
        threads = config_data.get("openmpThreads")
        processes = config_data.get("mpiProcesses")

        # Directorio destino canónico y comprobación contra Path Traversal
        dest_dir = (cls.resolver_raiz() / "results" / "simulations").resolve()
        dest_dir.mkdir(parents=True, exist_ok=True)
        permanent_result_path = (dest_dir / f"{sim_id_seguro}.json").resolve()

        if not permanent_result_path.is_relative_to(dest_dir):
            raise MotorSecurityError(
                f"Violación de seguridad detectada: la ruta '{permanent_result_path}' escapa de '{dest_dir}'."
            )

        # Crear archivos temporales independientes para entrada y salida
        temp_cfg_fd, temp_cfg_path_str = tempfile.mkstemp(
            prefix=f"agrochaco_in_{sim_id_seguro}_", suffix=".json"
        )
        temp_out_fd, temp_out_path_str = tempfile.mkstemp(
            prefix=f"agrochaco_out_{sim_id_seguro}_", suffix=".json"
        )
        os.close(temp_cfg_fd)
        os.close(temp_out_fd)

        temp_cfg_path = Path(temp_cfg_path_str)
        temp_out_path = Path(temp_out_path_str)

        try:
            # 1. Escribir JSON de configuración
            with open(temp_cfg_path, "w", encoding="utf-8") as f:
                json.dump(config_data, f, indent=2)

            # 2. Construir comando CLI
            cmd = cls.construir_comando_cli(
                engine=engine,
                executable_path=executable_path,
                config_path=temp_cfg_path,
                output_path=temp_out_path,
                days=days,
                rows=rows,
                cols=cols,
                threads=threads,
                processes=processes,
            )

            logger.info("Ejecutando motor AgroChaco: %s", " ".join(cmd))

            # 3. Invocar subproceso con timeout
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise MotorTimeoutError(
                    f"La simulación '{sim_id_seguro}' excedió el límite de tiempo de {timeout_seconds}s."
                ) from exc

            # 4. Validar returncode
            if proc.returncode != 0:
                stderr_msg = proc.stderr.strip() if proc.stderr else proc.stdout.strip()
                raise MotorExecutionError(
                    f"El ejecutable '{executable_path.name}' finalizó con código {proc.returncode}. "
                    f"Detalle: {stderr_msg}"
                )

            # 5. Leer y validar archivo de salida
            if not temp_out_path.exists() or temp_out_path.stat().st_size == 0:
                raise MotorOutputError(
                    f"El ejecutable '{executable_path.name}' finalizó con código 0 pero no produjo el archivo de salida JSON."
                )

            try:
                with open(temp_out_path, "r", encoding="utf-8") as f:
                    output_data = json.load(f)
            except json.JSONDecodeError as exc:
                raise MotorOutputError(
                    f"El archivo de salida producido por el motor no es un JSON válido: {exc}"
                ) from exc

            # 6. Comprobar que el resultado tenga status completed
            status = output_data.get("status")
            if status != "completed":
                raise MotorExecutionError(
                    f"El motor finalizó pero reportó estado '{status}' en lugar de 'completed'."
                )

            # 7. Conservar resultado permanente en results/simulations/{simulation_id}.json
            with open(permanent_result_path, "w", encoding="utf-8") as f:
                json.dump(output_data, f, indent=2)

            rel_archivo_detalle = f"results/simulations/{sim_id_seguro}.json"

            return {
                "simulation_id": sim_id_seguro,
                "engine": engine,
                "status": "completed",
                "output_data": output_data,
                "archivo_detalle": rel_archivo_detalle,
                "ruta_absoluta_detalle": str(permanent_result_path),
            }

        finally:
            # Limpieza garantizada de archivos temporales
            for p in (temp_cfg_path, temp_out_path):
                try:
                    if p.exists():
                        p.unlink()
                except OSError:
                    pass

    @classmethod
    def _buscar_referencia_secuencial(
        cls,
        db: Session,
        simulation_id: str,
        firma_actual: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        if firma_actual is None:
            return None
        stmt = (
            select(Rendimiento, Simulacion)
            .join(Simulacion, Rendimiento.simulacion_id == Simulacion.id)
            .where(
                Rendimiento.simulacion_id != simulation_id,
                Rendimiento.modalidad == "secuencial",
                Rendimiento.tiempo_segundos > 0,
                Simulacion.estado == "completed",
                Simulacion.es_demo.is_(False),
            )
            .order_by(Rendimiento.id.desc())
        )
        candidatos = db.execute(stmt).all()
        for rendimiento, simulacion in candidatos:
            detalle = SimulationRepository.obtener_detalle_resultado(db, simulacion.id)
            if not isinstance(detalle, dict):
                continue
            config_ref = detalle.get("config") if isinstance(detalle.get("config"), dict) else {}
            if not config_ref and simulacion.parametro and isinstance(simulacion.parametro.configuracion_json, dict):
                config_ref = dict(simulacion.parametro.configuracion_json)
            config_ref = sincronizar_humedad_json(config_ref, simulacion.parametro.agua_inicial) if simulacion.parametro else config_ref
            firma_ref = _firma_comparabilidad(config_ref, detalle)
            if not _configs_comparables(firma_actual, firma_ref):
                continue
            tiempo_ref = _decimal_hpc_metric(rendimiento.tiempo_segundos)
            if tiempo_ref is None:
                continue
            return {
                "simulation_id": simulacion.id,
                "tiempo_segundos": _cuantizar_tiempo(tiempo_ref),
            }
        return None

    @classmethod
    def _calcular_metricas_hpc(
        cls,
        db: Session,
        simulation_id: str,
        modalidad: str,
        tiempo_segundos: Decimal,
        hilos: int,
        procesos: int,
        firma_actual: dict[str, Any] | None,
    ) -> tuple[Decimal | None, Decimal | None, str | None, Decimal | None]:
        tiempo = _decimal_hpc_metric(tiempo_segundos)
        if tiempo is None:
            return None, None, None, None
        recursos = _recursos_efectivos(modalidad, hilos, procesos)
        if recursos is None:
            return None, None, None, None

        if modalidad == "secuencial":
            if recursos != 1:
                return None, None, None, None
            return (
                _cuantizar_speedup(Decimal("1")),
                _cuantizar_eficiencia(Decimal("1")),
                simulation_id,
                _cuantizar_tiempo(tiempo),
            )

        referencia = cls._buscar_referencia_secuencial(db, simulation_id, firma_actual)
        if referencia is None:
            return None, None, None, None

        tiempo_ref = referencia["tiempo_segundos"]
        if tiempo_ref <= 0:
            return None, None, None, None
        speedup = tiempo_ref / tiempo
        eficiencia = speedup / Decimal(recursos)
        if not speedup.is_finite() or not eficiencia.is_finite() or speedup <= 0 or eficiencia <= 0:
            return None, None, None, None
        return (
            _cuantizar_speedup(speedup),
            _cuantizar_eficiencia(eficiencia),
            str(referencia["simulation_id"]),
            tiempo_ref,
        )

    @classmethod
    def persistir_resultados_en_db(
        cls,
        db: Session,
        simulation_id: str,
        config_dict: dict[str, Any],
        resultado_ejecucion: dict[str, Any],
        commit: bool = True,
    ) -> None:
        """Persiste atómicamente métricas biofísicas, HPC, nuevo estado y evento en PostgreSQL.

        ========================================================================
        DOCUMENTACIÓN DE CORRESPONDENCIA SEMÁNTICA Y RESTRICCIONES DE MODELOS:
        ========================================================================
        1. averageCWSI: En el motor (motor/src/soil_model.cpp y README.md 2.1), este
           indicador representa el promedio estacional del Índice de Déficit Relativo
           de Evapotranspiración (RED / ETDI): 1 - (ETa / ETc). Es una magnitud
           adimensional acotada estrictamente en [0.0, 1.0].
           -> Se almacena en `Resultado.deficit_medio` (restringido a [0, 1]).

        2. timelineData[].cwsi: Fracción diaria de demanda insatisfecha [0.0, 1.0].
           -> El valor máximo observado en la serie temporal se almacena en
              `Resultado.deficit_maximo` (restringido a [0, 1]).

        3. waterDeficitMm: Déficit evapotranspirativo estacional acumulado en MILÍMETROS
           de columna de agua (mm). Magnitud física dimensional (20 a 400+ mm).
           -> NOTA CRÍTICA DE INTEGRIDAD: NO se guarda en deficit_medio ni deficit_maximo
              porque violaría la restricción CHECK de PostgreSQL (valores > 1.0).
            Se preserva íntegramente en el archivo JSON detallado (archivo_detalle)
            y en la tabla resultados_detalle, y se expone directamente en la respuesta
            del backend bajo 'waterDeficitMm'.


        4. soilMoistureFinalPercent: Porcentaje de humedad volumétrica del suelo (%)
           en el último día del ciclo.
           -> Se almacena en `Resultado.agua_final_media`.

        5. timelineData[].soilMoisture: Humedad volumétrica media diaria del suelo (%).
           -> El mínimo observado se almacena en `Resultado.agua_minima`.

        6. escenarios_con_deficit: En la guía original representaba escenarios Monte Carlo
           con estrés. En el motor espacial 2D, representa si la simulación experimentó
           déficit hídrico o pérdida de rendimiento (1 si hubo déficit, 0 si fue nulo).

        7. Rendimiento.eficiencia: Si el motor reporta porcentaje (> 1.0, ej. 100.0),
           se normaliza a fracción decimal (E <= 1.0) para mantener consistencia con
           las semillas de demostración (seeds.py) y la definición teórica E = S/p.
           Speedup y eficiencia nulos o no positivos se persisten como NULL: no son
           mediciones y no deben transformarse en 0.0.
        ========================================================================
        """
        sim_id_seguro = cls.validar_simulation_id(simulation_id)
        output_data = resultado_ejecucion["output_data"]
        archivo_detalle = resultado_ejecucion["archivo_detalle"]
        engine = resultado_ejecucion["engine"]

        # --- A. CÁLCULO DE MÉTRICAS BIOFÍSICAS NORMALIZADAS ---
        avg_cwsi = float(output_data.get("averageCWSI", 0.0))
        deficit_medio = Decimal(str(round(min(1.0, max(0.0, avg_cwsi)), 4)))

        timeline_data = output_data.get("timelineData") or []
        if timeline_data:
            max_daily_cwsi = max(float(pt.get("cwsi", 0.0)) for pt in timeline_data)
            min_daily_moist = min(float(pt.get("soilMoisture", 0.0)) for pt in timeline_data)
        else:
            max_daily_cwsi = avg_cwsi
            min_daily_moist = float(output_data.get("soilMoistureFinalPercent", 0.0))

        deficit_maximo = Decimal(str(round(min(1.0, max(0.0, max_daily_cwsi)), 4)))
        final_moist = float(output_data.get("soilMoistureFinalPercent", 0.0))
        agua_final_media = Decimal(str(round(final_moist, 2)))
        agua_minima = Decimal(str(round(min_daily_moist, 2)))

        water_def_mm = float(output_data.get("waterDeficitMm", 0.0))
        yield_loss = float(output_data.get("yieldLossPercent", 0.0))
        escenarios_con_deficit = 1 if (water_def_mm > 0.0 or avg_cwsi > 0.0 or yield_loss > 0.0) else 0

        datos_resultados = {
            "deficit_medio": deficit_medio,
            "deficit_maximo": deficit_maximo,
            "agua_final_media": agua_final_media,
            "agua_minima": agua_minima,
            "escenarios_con_deficit": escenarios_con_deficit,
            "archivo_detalle": archivo_detalle,
        }

        # --- B. CÁLCULO DE MÉTRICAS HPC ---
        tiempo_raw = _decimal_hpc_metric(output_data.get("executionTimeSeconds"))
        tiempo_segundos = _cuantizar_tiempo(tiempo_raw) if tiempo_raw is not None else Decimal("0.000000000")

        effective_config = output_data.get("config") or {}

        def valor_efectivo(clave):
            valor = effective_config.get(clave)
            return valor if valor is not None else config_dict.get(clave)

        engine = str(valor_efectivo("engine") or engine).lower()

        hilos = 1
        procesos = 1
        nodos = 1
        if engine in ("openmp", "hibrido"):
            hilos = int(valor_efectivo("openmpThreads") or 1)
        if engine in ("mpi", "hibrido"):
            procesos = int(valor_efectivo("mpiProcesses") or 1)

        entorno = output_data.get("executionEnvironment") or {}
        observacion = observacion_motor(output_data)
        observado_entorno = entorno.get("observed") if isinstance(entorno, dict) else {}
        hosts_observados = []
        if observacion:
            hosts_observados = list(observacion.get("hosts") or [])
        elif isinstance(observado_entorno, dict) and observado_entorno.get("source") == "motor":
            hosts_observados = list(observado_entorno.get("hosts") or [])
        if hosts_observados:
            nodos = max(1, len({str(h).strip() for h in hosts_observados if str(h).strip()}))

        if isinstance(entorno, dict):
            efectivo = entorno.get("effective") or {}
            planificado = entorno.get("planned") or {}
            # Solo usar recursos reportados como efectivos por la ejecución/entorno.
            # "planned" no se considera evidencia de recursos efectivos verificados.
            fuente_recursos = efectivo if isinstance(efectivo, dict) and efectivo else {}
            if isinstance(fuente_recursos, dict) and fuente_recursos:
                if fuente_recursos.get("processes") is not None:
                    procesos = int(fuente_recursos["processes"])
                if fuente_recursos.get("threads") is not None:
                    hilos = int(fuente_recursos["threads"])
                if not hosts_observados and fuente_recursos.get("nodeCount") is not None:
                    nodos = int(fuente_recursos["nodeCount"])
            elif isinstance(planificado, dict):
                # Sin evidencia efectiva, conservar recursos solicitados/configurados.
                pass

        config_comparable = {
            **dict(config_dict),
            "engine": engine,
            "simulationDays": int(valor_efectivo("simulationDays") or config_dict.get("simulationDays") or 0),
            "gridConfig": {
                "rows": int((valor_efectivo("gridConfig") or config_dict.get("gridConfig") or {}).get("rows", config_dict.get("rows", 0))),
                "cols": int((valor_efectivo("gridConfig") or config_dict.get("gridConfig") or {}).get("cols", config_dict.get("cols", 0))),
                "cellSizeMeters": float((valor_efectivo("gridConfig") or config_dict.get("gridConfig") or {}).get("cellSizeMeters", config_dict.get("cellSizeMeters", 0.0))),
            },
            "initialMoisturePercent": valor_efectivo("initialMoisturePercent"),
            "soilType": valor_efectivo("soilType"),
            "cornVariety": valor_efectivo("cornVariety"),
            "plantingDate": valor_efectivo("plantingDate"),
            "zone": valor_efectivo("zone"),
            "droughtScenario": valor_efectivo("droughtScenario"),
        }
        firma_actual = _firma_comparabilidad(config_comparable, output_data)
        speedup, eficiencia, ref_sim_id, ref_tiempo = cls._calcular_metricas_hpc(
            db=db,
            simulation_id=sim_id_seguro,
            modalidad=engine,
            tiempo_segundos=tiempo_segundos,
            hilos=hilos,
            procesos=procesos,
            firma_actual=firma_actual,
        )

        datos_rendimiento = {
            "modalidad": engine,
            "hilos": hilos,
            "procesos": procesos,
            "nodos": nodos,
            "tiempo_segundos": tiempo_segundos,
            "speedup": speedup,
            "eficiencia": eficiencia,
            "referencia_simulacion_id": ref_sim_id,
            "referencia_tiempo_segundos": ref_tiempo,
            "repeticion": 1,
        }

        # --- C. PERSISTENCIA ATÓMICA EN UNA SOLA TRANSACCIÓN ---
        tiempo_str = str(tiempo_segundos)
        modo = str(entorno.get("mode", "local")) if isinstance(entorno, dict) else "local"
        mensaje_evento = (
            f"Simulación '{sim_id_seguro}' completada exitosamente "
            f"por motor '{engine}' en {tiempo_str}s "
            f"({modo}: {procesos}P/{hilos}T/{nodos}N)."
        )

        SimulationRepository.guardar_ejecucion_completa(
            db=db,
            simulacion_id=sim_id_seguro,
            datos_resultados=datos_resultados,
            datos_rendimiento=datos_rendimiento,
            nuevo_estado="completed",
            mensaje_evento=mensaje_evento,
            detalle_json=output_data,
            commit=commit,
        )
