# FASE 9 — Benchmarks reproducibles

Esta fase agrega únicamente scripts de medición. No modifica el modelo agronómico, el backend, el frontend ni las migraciones.

## Alcance

- Cuatro modalidades: `secuencial`, `openmp`, `mpi`, `hibrido`.
- Escalabilidad fuerte: misma carga, variando procesos/hilos.
- Escalabilidad débil: trabajo por proceso constante, aumentando columnas con `processes`.
- `benchmarkSeed` común por informe para trazabilidad; el motor C++ actual no consume semillas, por lo que no se afirma reproducibilidad estocástica por seed.
- Equivalencia numérica obligatoria antes de resumir rendimiento.
- Tiempos separados: cómputo y pared.
- Modo local y modo clúster usando los scripts de 8A/8B.
- Sin dependencias externas: sólo biblioteca estándar de Python.

## Archivos

- `benchmarks/config/benchmark_matrix.json`: matriz de cargas, perfiles, semilla y tolerancias.
- `benchmarks/benchmark_core.py`: construcción de configuraciones, comandos, métricas y equivalencia.
- `benchmarks/run_benchmark.py`: ejecutor local/clúster con `--dry-run`.
- `benchmarks/summarize_benchmarks.py`: generador de `mediciones.csv`, `resumen.csv`, `equivalencia.csv` y `resumen.json`.
- `benchmarks/tests/test_benchmark_core.py`: pruebas ligeras sin motores, Docker ni MPI.

## Matriz

Perfil `quick`: una carga `small`, escalabilidad débil con 1-2 procesos, `warmup=1`, `repetitions=5`.
Perfil `full`: cargas `small`, `medium` y `large`, escalabilidad débil con 1-2-3 procesos, `warmup=1`, `repetitions=5`.

Cargas por defecto:

| Nombre | Días | Filas | Columnas |
| --- | ---: | ---: | ---: |
| `small` | 20 | 12 | 12 |
| `medium` | 60 | 24 | 24 |
| `large` | 120 | 50 | 50 |

Escalabilidad débil: base `30 días`, `12x12` por proceso. Para `p=2` se usa `12x24`; para `p=3`, `12x36`. Cada carga débil incluye una referencia `secuencial_p1_t1` con el mismo tamaño para calcular speedup/eficiencia sin mezclar tamaños distintos.

Semilla por defecto: `20261130`. Se registra como `seed` en `report.json` y como `benchmarkSeed` en cada JSON de configuración generado. El motor C++ actual no consume semillas ni implementa aleatoriedad controlada; la misma carga se garantiza por configuración, malla, días y datos de entrada, no por seed.

## Pruebas ligeras

En Ubuntu/WSL con Python 3:

```bash
cd /mnt/c/Users/HP/Documents/AgroChaco
python3 -m unittest discover -s benchmarks/tests -p 'test_benchmark_core.py' -v
```

No ejecutan binarios del motor, Docker, SSH ni MPI.

## Plan seco

El modo `--dry-run` escribe `plan.json` y `report.json`, además de los JSON de configuración, pero no ejecuta motores ni escribe resultados reales.

```bash
python3 benchmarks/run_benchmark.py \
  --profile quick --mode local --dry-run \
  --run-name quick-local-plan
```

Para clúster:

```bash
AGROCHACO_MPI_EXECUTION=cluster python3 benchmarks/run_benchmark.py \
  --profile full --mode cluster --dry-run \
  --run-name full-cluster-plan
```

## Ejecución local

Ejecutar desde Ubuntu/WSL, dentro del repositorio, con los cuatro motores ya compilados en `motor/bin/`:

```bash
python3 benchmarks/run_benchmark.py \
  --profile quick --mode local \
  --output-dir results/fase9 --run-name quick-local
```

Para la evaluación completa:

```bash
python3 benchmarks/run_benchmark.py \
  --profile full --mode local \
  --output-dir results/fase9 --run-name full-local
```

Las mediciones oficiales no usan `mpirun --oversubscribe`. Sólo para diagnóstico puntual en un host con pocos slots físicos puede usarse:

```bash
python3 benchmarks/run_benchmark.py --profile quick --mode local --oversubscribe
```

## Ejecución en clúster

Preparar la infraestructura 8A/8B:

```bash
docker compose -p agrochaco-hpc -f hpc/docker-compose.hpc.yml up -d --build
bash hpc/scripts/build.sh
bash hpc/scripts/up.sh
bash hpc/scripts/check-dns.sh
bash hpc/scripts/check-ssh.sh
bash hpc/scripts/smoke-test.sh
bash hpc/scripts/check-placement.sh
```

Ejecutar la matriz completa:

```bash
AGROCHACO_MPI_EXECUTION=cluster python3 benchmarks/run_benchmark.py \
  --profile full --mode cluster \
  --output-dir results/fase9 --run-name full-cluster
```

Antes de medir, el runner ejecuta `check-dns.sh`, `check-ssh.sh` y `check-placement.sh`. MPI e híbrido usan `hpc/scripts/run-mpi.sh` y `hpc/scripts/run-hybrid.sh`. Secuencial y OpenMP se ejecutan dentro de `agrochaco-master`. No se exponen puertos SSH ni el socket Docker al worker.

El hostfile se toma de `hpc/config/hostfile`. El runner registra nodos planificados (`planned.nodes`) y, cuando hay `mpi_probe` previo, nodos observados (`observed.nodes`/`observedHosts`) sin convertir la declaración de slots en colocación real.

Apagar el stack sin borrar volúmenes:

```bash
docker compose -p agrochaco-hpc -f hpc/docker-compose.hpc.yml down
```

No usar `-v`.

## Salidas

Cada ejecución crea:

```text
results/fase9/<run-name>/
├── plan.json
├── report.json
└── raw/
    ├── <runId>.config.json
    └── <runId>.result.json
```

`report.json` contiene: perfil, modo, semilla declarada, `seedUsedByEngine=false`, hardware, prechecks, entorno efectivo planificado/observado de cada ejecución, comandos, equivalencia y tiempos.

Cuando el motor expone `executionTimeSeconds`, se registra como `computeTimeSeconds`. Si expone `totalTimeSeconds` o `wallTimeSeconds`, se usa como `wallTimeSeconds`; si no, se mide con `time.perf_counter()` y se registra `wallTimeSource=external.perf_counter`.

## Resumen

```bash
python3 benchmarks/summarize_benchmarks.py \
  --report results/fase9/full-cluster \
  --time-basis compute
```

También se puede usar `--time-basis wall`. El resumen escribe en el mismo directorio:

- `mediciones.csv`: una fila por repetición medida.
- `resumen.csv`: mediana, Q1, Q3, IQR, mínimo, máximo, speedup, eficiencia y Karp-Flatt por grupo.
- `equivalencia.csv`: diferencia, tolerancia y resultado por indicador.
- `resumen.json`: metadatos y grupos con la misma información.

Fórmulas:

- `speedup = T1 / Tp`.
- `efficiency = speedup / workers * 100`.
- `workers = threads` en OpenMP, `processes` en MPI y `processes * threads` en híbrido.
- `karpFlatt = (1/S - 1/p) / (1 - 1/p)` sólo en escalabilidad fuerte con `p > 1`.
- Karp-Flatt ≈ 0 indica escalabilidad lineal; valores positivos indican fracción serial creciente.

## Equivalencia

La referencia es la ejecución secuencial de la misma carga (paraescalabilidad débil, `weak_p1`). Se comparan los ocho indicadores de `motor/tests/run_equivalence_7b3.py`:

- Tolerancia `1e-6` para `CWSI promedio`.
- Tolerancia `1e-3` para los demás indicadores.
- Identidad de almacenamiento con tolerancia `1e-8`.

Si alguna comparación falla, `run_benchmark.py` aborta y guarda el `report.json` parcial con el error. El resumen marca `equivalenceOk: false`; no se debe usar ese informe para conclusiones de rendimiento.

## Restricciones

- No ejecutar benchmarks reales en Windows; usar Ubuntu/WSL.
- No inventar resultados: si no hay `report.json` de una ejecución real, no hay CSV de resultados.
- No modificar `motor/`, backend, frontend ni migraciones para esta fase.
- No borrar volúmenes ni resultados existentes.
- No hacer commit ni push sin solicitud explícita.
