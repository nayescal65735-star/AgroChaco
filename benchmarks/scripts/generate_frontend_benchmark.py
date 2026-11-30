import csv
import json
import math
from pathlib import Path
from statistics import mean

root = Path(__file__).resolve().parents[2]
base = root / "benchmarks/evidence/laboratorio-final"

def read_csv(path):
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))

def key(row):
    return (
        row["engine"],
        int(row["processes"]),
        int(row["threads"]),
    )

summary = read_csv(base / "resumen.csv")
measurements = read_csv(base / "mediciones.csv")
wall = read_csv(base / "wall/resumen.csv")

assert len(summary) == 6
assert len(measurements) == 30
assert len(wall) == 6

assert len({key(r) for r in summary}) == 6
assert len({key(r) for r in wall}) == 6
assert len({r["runId"] for r in measurements}) == 30

wall_by_key = {key(r): r for r in wall}

names = {
    "secuencial": "Secuencial",
    "openmp": "OpenMP",
    "mpi": "MPI",
    "hibrido": "Híbrido",
}

order = {
    "secuencial": 0,
    "openmp": 1,
    "mpi": 2,
    "hibrido": 3,
}

def number(value):
    result = float(value)
    assert math.isfinite(result) and result > 0
    return result

records = []
raw = []

for row in sorted(
    summary,
    key=lambda r: (order[r["engine"]], key(r)[1:])
):
    engine, processes, threads = key(row)
    workers = int(row["workers"])

    assert workers == processes * threads
    assert row["equivalenceOk"] == "true"
    assert row["timeBasis"] == "compute"

    group = [
        r for r in measurements
        if key(r) == key(row)
    ]

    assert len(group) == int(row["n"]) == 5
    assert all(r["kind"] == "measured" for r in group)

    total = wall_by_key[key(row)]

    assert total["equivalenceOk"] == "true"
    assert total["timeBasis"] == "wall"

    for r in [row, total, *group]:
        assert r["workload"] == "laboratorio"
        assert r["scaling"] == "strong"
        assert int(r["days"]) == 120
        assert int(r["rows"]) == 300
        assert int(r["cols"]) == 300

    label = f"{names[engine]} {processes}P×{threads}T"
    identifier = f"{engine}-{processes}-{threads}"

    records.append({
        "id": identifier,
        "engine": engine,
        "motor": label,
        "label": label,
        "recursos": f"{workers} trabajadores",
        "promedioSegundos": mean(
            number(r["computeTimeSeconds"]) for r in group
        ),
        "medianaSegundos": number(row["median"]),
        "speedup": number(row["speedup"]),
        "eficienciaPorcentaje": number(row["efficiencyPercent"]),
        "wallMedianSeconds": number(total["median"]),
        "wallSpeedup": number(total["speedup"]),
        "wallEfficiencyPercent": number(total["efficiencyPercent"]),
        "hardware": "Clúster Docker · 1 host físico",
    })

    for r in sorted(group, key=lambda r: int(r["repetition"])):
        raw.append({
            "id": r["runId"],
            "engine": engine,
            "motor": label,
            "ejecucion": int(r["repetition"]),
            "trabajadores": workers,
            "tiempoSegundos": number(r["computeTimeSeconds"]),
            "wallTimeSeconds": number(r["wallTimeSeconds"]),
        })

target = root / "frontend/src/data/laboratoryBenchmark.ts"

content = (
    "// Generado desde benchmarks/evidence/laboratorio-final.\n"
    "// No editar manualmente.\n\n"
    "export const laboratorySummary = "
    + json.dumps(records, ensure_ascii=False, indent=2)
    + " as const;\n\n"
    "export const laboratoryMeasurements = "
    + json.dumps(raw, ensure_ascii=False, indent=2)
    + " as const;\n"
)

target.write_text(content, encoding="utf-8")

print("Archivo generado:", target)
print("Configuraciones:", len(records))
print("Mediciones:", len(raw))

for r in records:
    print(
        r["motor"],
        "Mediana:", r["medianaSegundos"],
        "Speedup:", r["speedup"],
        "Eficiencia:", r["eficienciaPorcentaje"],
        "Tiempo total:", r["wallMedianSeconds"],
    )
