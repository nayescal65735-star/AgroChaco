"""Genera resúmenes CSV/JSON a partir de un report.json de FASE 9."""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from benchmark_core import (
    BenchmarkError,
    clave_referencia as clave_referencia_core,
    derivar_rendimiento,
    resumen_muestras,
)

MEDICIONES_CAMPOS = [
    "runId", "scaling", "kind", "repetition", "workload", "days", "rows", "cols", "cells",
    "engine", "processes", "threads", "workers", "launcher", "timeBasis", "seconds",
    "computeTimeSeconds", "wallTimeSeconds", "computeTimeSource", "wallTimeSource",
    "executionEnvironment", "configPath", "outputPath",
]
RESUMEN_CAMPOS = [
    "scaling", "workload", "days", "rows", "cols", "cells", "engine", "processes", "threads",
    "workers", "n", "min", "q1", "median", "iqr", "q3", "max", "speedup",
    "efficiencyPercent", "karpFlatt", "throughputCellsPerSecond", "timeBasis",
    "baselineRunId", "equivalenceOk",
]
EQUIVALENCIA_CAMPOS = [
    "scaling", "workload", "engine", "processes", "threads", "indicador", "diferencia",
    "tolerancia", "ok", "identidadAlmacenamientoMm", "toleranciaIdentidadMm",
    "baselineId", "candidateId",
]


def cargar_reporte(ruta: Path) -> dict[str, Any]:
    if ruta.is_dir():
        ruta = ruta / "report.json"
    if not ruta.is_file():
        raise BenchmarkError(f"No existe report.json en {ruta.parent}")
    with ruta.open("r", encoding="utf-8") as handle:
        reporte = json.load(handle)
    if not isinstance(reporte, dict):
        raise BenchmarkError("report.json no contiene un objeto JSON")
    if reporte.get("dryRun"):
        raise BenchmarkError("No se puede resumir una ejecución --dry-run")
    if reporte.get("error"):
        raise BenchmarkError(f"La ejecución terminó con error: {reporte['error']}")
    return reporte


def clave_grupo(corrida: dict[str, Any]) -> tuple[str, str, str, int, int]:
    carga = corrida["workload"]
    return (
        corrida["scaling"],
        carga["name"],
        corrida["engine"],
        int(corrida["processes"]),
        int(corrida["threads"]),
    )


def clave_referencia_corrida(corrida: dict[str, Any]) -> tuple[str, str, str, int, int]:
    return clave_referencia_core(corrida["scaling"], corrida["workload"]["name"])


def _valor(valor: float | int | None) -> str:
    if valor is None:
        return ""
    if isinstance(valor, int):
        return str(valor)
    return f"{valor:.6f}"


def ejecutar(args: argparse.Namespace) -> int:
    reporte = cargar_reporte(Path(args.report))
    directorio = Path(args.report).resolve()
    if directorio.is_dir():
        directorio = directorio / "report.json"
    raiz = directorio.parent
    destino = Path(args.output_dir).resolve() if args.output_dir else raiz
    destino.mkdir(parents=True, exist_ok=True)
    base_tiempo = args.time_basis
    campo_tiempo = "computeTimeSeconds" if base_tiempo == "compute" else "wallTimeSeconds"

    corridas = [
        corrida for corrida in reporte.get("runs", [])
        if corrida.get("kind") == "measured"
    ]
    if not corridas:
        raise BenchmarkError("El informe no contiene repeticiones medidas")

    agrupadas: dict[tuple[str, str, str, int, int], list[dict[str, Any]]] = defaultdict(list)
    for corrida in corridas:
        agrupadas[clave_grupo(corrida)].append(corrida)

    medias_referencia: dict[tuple[str, str, str, int, int], float] = {}
    ids_referencia: dict[tuple[str, str, str, int, int], str] = {}
    for clave, grupo in agrupadas.items():
        valores = [float(corrida[campo_tiempo]) for corrida in grupo]
        medias_referencia[clave] = resumen_muestras(valores)["median"]
        ids_referencia[clave] = grupo[0]["runId"]

    faltantes = sorted(
        clave_referencia_corrida(corrida)
        for corrida in corridas
        if clave_referencia_corrida(corrida) not in medias_referencia
    )
    if faltantes:
        detalle = ", ".join(f"{c[0]}/{c[1]}" for c in faltantes)
        raise BenchmarkError(f"Falta baseline secuencial para: {detalle}")

    equivalencias = reporte.get("equivalence") or []
    equivalencia_por_grupo: dict[tuple[str, str, str, int, int], bool] = {}
    for comparacion in equivalencias:
        clave = (
            comparacion.get("scaling"),
            comparacion.get("workload"),
            comparacion.get("engine"),
            int(comparacion.get("processes", 0)),
            int(comparacion.get("threads", 0)),
        )
        equivalencia_por_grupo[clave] = bool(comparacion.get("ok"))
    referencias_ok = all(
        equivalencia_por_grupo.get(clave, False)
        for clave in agrupadas
        if clave[2] != "secuencial"
    )

    filas_mediciones: list[dict[str, Any]] = []
    for corrida in corridas:
        carga = corrida["workload"]
        filas_mediciones.append(
            {
                "runId": corrida["runId"],
                "scaling": corrida["scaling"],
                "kind": corrida["kind"],
                "repetition": corrida["repetition"],
                "workload": carga["name"],
                "days": carga["days"],
                "rows": carga["rows"],
                "cols": carga["cols"],
                "cells": carga["cells"],
                "engine": corrida["engine"],
                "processes": corrida["processes"],
                "threads": corrida["threads"],
                "workers": corrida["workers"],
                "launcher": corrida.get("launcher", ""),
                "timeBasis": base_tiempo,
                "seconds": _valor(corrida[campo_tiempo]),
                "computeTimeSeconds": _valor(corrida.get("computeTimeSeconds")),
                "wallTimeSeconds": _valor(corrida.get("wallTimeSeconds")),
                "computeTimeSource": corrida.get("computeTimeSource", ""),
                "wallTimeSource": corrida.get("wallTimeSource", ""),
                "executionEnvironment": json.dumps(
                    corrida.get("executionEnvironment", {}), ensure_ascii=False, sort_keys=True
                ),
                "configPath": corrida.get("configPath", ""),
                "outputPath": corrida.get("outputPath", ""),
            }
        )

    filas_resumen: list[dict[str, Any]] = []
    resumen_json: list[dict[str, Any]] = []
    for clave in sorted(agrupadas):
        grupo = agrupadas[clave]
        corrida = grupo[0]
        carga = corrida["workload"]
        valores = [float(item[campo_tiempo]) for item in grupo]
        estadisticas = resumen_muestras(valores)
        referencia = medias_referencia.get(clave_referencia_corrida(corrida))
        workers = int(corrida["workers"])
        rendimiento = derivar_rendimiento(
            float(estadisticas["median"]), referencia, workers,
            karp_flatt=corrida["scaling"] == "strong",
        )
        fila = {
            "scaling": corrida["scaling"],
            "workload": carga["name"],
            "days": carga["days"],
            "rows": carga["rows"],
            "cols": carga["cols"],
            "cells": carga["cells"],
            "engine": corrida["engine"],
            "processes": corrida["processes"],
            "threads": corrida["threads"],
            "workers": workers,
            "n": estadisticas["n"],
            "min": _valor(estadisticas["min"]),
            "q1": _valor(estadisticas["q1"]),
            "median": _valor(estadisticas["median"]),
            "iqr": _valor(estadisticas["iqr"]),
            "q3": _valor(estadisticas["q3"]),
            "max": _valor(estadisticas["max"]),
            "speedup": _valor(rendimiento["speedup"]),
            "efficiencyPercent": _valor(rendimiento["efficiencyPercent"]),
            "karpFlatt": _valor(rendimiento["karpFlatt"]),
            "throughputCellsPerSecond": _valor(
                carga["cells"] / float(estadisticas["median"])
            ),
            "timeBasis": base_tiempo,
            "baselineRunId": ids_referencia.get(clave_referencia_corrida(corrida), ""),
            "equivalenceOk": str(
                clave[2] == "secuencial" or equivalencia_por_grupo.get(clave, False)
            ).lower(),
        }
        filas_resumen.append(fila)
        resumen_json.append({**fila, "raw": {}})
        resumen_json[-1]["raw"] = estadisticas

    filas_equivalencia: list[dict[str, Any]] = []
    for comparacion in equivalencias:
        indicadores = comparacion.get("indicadores") or []
        for indicador in indicadores:
            filas_equivalencia.append(
                {
                    "scaling": comparacion.get("scaling", ""),
                    "workload": comparacion.get("workload", ""),
                    "engine": comparacion.get("engine", ""),
                    "processes": comparacion.get("processes", ""),
                    "threads": comparacion.get("threads", ""),
                    "indicador": indicador.get("indicador", ""),
                    "diferencia": _valor(indicador.get("diferencia")),
                    "tolerancia": _valor(indicador.get("tolerancia")),
                    "ok": str(indicador.get("ok", False)).lower(),
                    "identidadAlmacenamientoMm": _valor(
                        comparacion.get("identidadAlmacenamientoMm")
                    ),
                    "toleranciaIdentidadMm": _valor(
                        comparacion.get("toleranciaIdentidadMm")
                    ),
                    "baselineId": comparacion.get("baselineId", ""),
                    "candidateId": comparacion.get("candidateId", ""),
                }
            )

    def escribir_csv(nombre: str, campos: list[str], filas: list[dict[str, Any]]) -> Path:
        ruta = destino / nombre
        with ruta.open("w", encoding="utf-8", newline="") as handle:
            escritor = csv.DictWriter(handle, fieldnames=campos)
            escritor.writeheader()
            escritor.writerows(filas)
        return ruta

    escribir_csv("mediciones.csv", MEDICIONES_CAMPOS, filas_mediciones)
    escribir_csv("resumen.csv", RESUMEN_CAMPOS, filas_resumen)
    escribir_csv("equivalencia.csv", EQUIVALENCIA_CAMPOS, filas_equivalencia)

    datos_json = {
        "schema": "agrochaco-benchmark-summary-1",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "sourceReport": str(directorio),
        "timeBasis": base_tiempo,
        "mode": reporte.get("mode"),
        "profile": reporte.get("profile", {}).get("name"),
        "seed": reporte.get("seed"),
        "hardware": reporte.get("hardware"),
        "prechecks": reporte.get("prechecks", []),
        "equivalenceOk": bool(referencias_ok),
        "groups": resumen_json,
    }
    ruta_json = destino / "resumen.json"
    ruta_json.write_text(
        json.dumps(datos_json, indent=2, ensure_ascii=False),
        encoding="utf-8",
        newline="\n",
    )
    print(f"Resumen: {ruta_json}")
    print(f"Grupos: {len(filas_resumen)} | equivalencia: {'OK' if referencias_ok else 'FAIL'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True, help="report.json o directorio de ejecución")
    parser.add_argument("--output-dir")
    parser.add_argument("--time-basis", choices=("compute", "wall"), default="compute")
    args = parser.parse_args(argv)
    try:
        return ejecutar(args)
    except BenchmarkError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
