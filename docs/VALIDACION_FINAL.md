# Validación final AgroChaco

Guía para ejecutar las pruebas finales en Ubuntu antes de la defensa. No ejecuta Docker en Windows ni elimina volúmenes/datos. Diferencia pruebas ejecutadas en este entorno de las pendientes en Ubuntu.

## Pruebas ejecutadas en este entorno Windows

- `python -m unittest discover -s benchmarks/tests -p 'test_benchmark_core.py' -v` → 14/14 OK.
- `python -m unittest discover -s hpc/tests -p 'test_hpc_config.py' -v` → 17/17 OK.
- `python -m unittest discover -s deploy/tests -p 'test_render_config.py' -v` → 8/8 OK.
- `DATABASE_URL=sqlite:// python -m unittest discover -s backend/tests_unit -p 'test_hpc_integration.py' -v` → 18/18 OK.
- `python -m py_compile ...` sobre módulos tocados por FASE 10/11 → OK.
- `git diff --check` → sin errores; hay warnings LF→CRLF preexistentes en archivos ya tocados.

## Pruebas pendientes en Ubuntu

Todas las siguientes deben ejecutarse en Ubuntu, con Docker Engine, Docker Compose v2, Python 3 y acceso al clúster HPC virtual. No usar `docker compose down -v`.

## 1. Respaldo PostgreSQL

```bash
cd ~/Documents/AgroChaco
mkdir -p backups
TS=$(date +%Y%m%d_%H%M%S)
docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > "backups/agrochaco_${TS}.dump"
docker compose exec -T db pg_dumpall -U "$POSTGRES_USER" --globals-only > "backups/globals_${TS}.sql"
ls -lh backups/agrochaco_${TS}.dump backups/globals_${TS}.sql
```

Restauración de referencia (no ejecutar durante la validación normal):

```bash
docker compose exec -T db dropdb -U "$POSTGRES_USER" --if-exists "$POSTGRES_DB"
docker compose exec -T db createdb -U "$POSTGRES_USER" "$POSTGRES_DB"
docker compose exec -T db pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists < backups/agrochaco_YYYYMMDD_HHMMSS.dump
```

## 2. Migraciones en base desechable

```bash
cd ~/Documents/AgroChaco
docker compose up -d db
docker compose exec -T db psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE IF EXISTS agrochaco_migr_test;"
docker compose exec -T db psql -U "$POSTGRES_USER" -d postgres -c "CREATE DATABASE agrochaco_migr_test;"
docker compose run --rm -e DATABASE_URL="postgresql+psycopg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@db:5432/agrochaco_migr_test" migrate \
  sh -c "cd /app/backend && alembic upgrade head && alembic current"
docker compose exec -T db psql -U "$POSTGRES_USER" -d agrochaco_migr_test -c "\dt"
docker compose exec -T db psql -U "$POSTGRES_USER" -d agrochaco_migr_test -c "SELECT version_num FROM alembic_version;"
docker compose exec -T db psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE IF EXISTS agrochaco_migr_test;"
```

Resultado esperado: la cabeza es `006_resultados_detalle`; existe `resultados_detalle`; las migraciones 004 y 005 no se modifican.

## 3. Construcción Docker local

```bash
cd ~/Documents/AgroChaco
cp .env.example .env  # sólo si falta; no sobrescribir credenciales locales válidas
docker compose build
docker compose up -d
docker compose ps
docker compose logs --tail=100 migrate
docker compose logs --tail=100 backend
docker compose logs --tail=100 worker
curl -fsS http://localhost:8001/api/health
curl -I http://localhost:5174/
```

Resultado esperado: `migrate` termina con éxito, `backend` y `worker` quedan activos, `/api/health` responde `200` con `"database":"ok"`.

## 4. Clúster HPC: DNS, SSH, placement

```bash
cd ~/Documents/AgroChaco
docker compose -p agrochaco-hpc -f hpc/docker-compose.hpc.yml up -d --build
docker compose -p agrochaco-hpc -f hpc/docker-compose.hpc.yml ps
bash hpc/scripts/check-dns.sh
bash hpc/scripts/check-ssh.sh
bash hpc/scripts/check-versions.sh
bash hpc/scripts/check-placement.sh
```

Resultado esperado: DNS resuelve los tres nodos, SSH funciona con `StrictHostKeyChecking=yes`, versiones GCC/CMake/OpenMPI coinciden, `check-placement.sh` reporta ranks y hosts observados sin sobresuscripción.

## 5. Smoke test y cuatro modalidades

```bash
cd ~/Documents/AgroChaco
bash hpc/scripts/smoke-test.sh
# Secuencial
docker compose -p agrochaco-hpc -f hpc/docker-compose.hpc.yml exec -T agrochaco-master \
  /opt/agrochaco/motor/bin/agrochaco_secuencial --config /opt/agrochaco/motor/config/simulacion_yacuiba.json --days 10 --rows 12 --cols 12 --output /opt/agrochaco/results/validacion_secuencial.json
# OpenMP
docker compose -p agrochaco-hpc -f hpc/docker-compose.hpc.yml exec -T -e OMP_NUM_THREADS=2 agrochaco-master \
  /opt/agrochaco/motor/bin/agrochaco_openmp --config /opt/agrochaco/motor/config/simulacion_yacuiba.json --days 10 --rows 12 --cols 12 --threads 2 --output /opt/agrochaco/results/validacion_openmp.json
# MPI
HPC_NP=3 bash hpc/scripts/run-mpi.sh /opt/agrochaco/motor/config/simulacion_yacuiba.json /opt/agrochaco/results/validacion_mpi.json
# Híbrido
HPC_NP=3 HPC_THREADS=2 bash hpc/scripts/run-hybrid.sh /opt/agrochaco/motor/config/simulacion_yacuiba.json /opt/agrochaco/results/validacion_hibrido.json
```

Verificación mínima de salida:

```bash
for f in validacion_secuencial.json validacion_openmp.json validacion_mpi.json validacion_hibrido.json; do
  docker compose -p agrochaco-hpc -f hpc/docker-compose.hpc.yml exec -T agrochaco-master \
    python3 -c "import json; d=json.load(open('/opt/agrochaco/results/$f')); print('$f', d.get('status'), d.get('config',{}).get('engine'))"
done
```

Resultado esperado: `status=completed` y engine correcto en cada archivo.

## 6. Benchmarks

Plan seco primero:

```bash
cd ~/Documents/AgroChaco
python3 benchmarks/run_benchmark.py --profile quick --mode local --dry-run --run-name validacion-quick-local
python3 benchmarks/run_benchmark.py --profile quick --mode cluster --dry-run --run-name validacion-quick-cluster
```

Ejecución real controlada (ajustar si el equipo es limitado):

```bash
python3 benchmarks/run_benchmark.py --profile quick --mode local --run-name validacion-quick-local-real
python3 benchmarks/summarize_benchmarks.py --report results/fase9/validacion-quick-local-real --time-basis compute
```

Criterios: sin `--oversubscribe` por defecto; cada carga débil tiene referencia secuencial del mismo tamaño; el reporte incluye `seed`, `benchmarkSeed` y `seedUsedByEngine=false`; no afirmar reproducibilidad estocástica por seed.

## 7. Render (sin desplegar servicios pagos innecesarios)

Verificación previa local/estática:

```bash
python3 -m unittest discover -s deploy/tests -p 'test_render_config.py' -v
git diff --check
```

Checklist antes de Blueprint:

- Confirmar `render.yaml`, `frontend/Dockerfile`, `frontend/nginx.conf.template`, `backend/alembic/versions/006_resultados_detalle.py`.
- Confirmar que `VITE_API_URL` y `CORS_ALLOW_ORIGINS` serán completados con URLs reales.
- Confirmar que los planes son de pago: `agrochaco-web=0.5c-512mb`, `agrochaco-api=1c-2g`, `agrochaco-worker=1c-2g`, `agrochaco-db=0.1c-256mb`.
- Confirmar que no hay claves/URLs secretas en el repo.

Despliegue (cuando se autorice):

1. Render Dashboard → New → Blueprint → seleccionar repo/rama.
2. Completar `VITE_API_URL` y `CORS_ALLOW_ORIGINS`.
3. Aplicar y revisar logs: API ejecuta `alembic upgrade head`; worker espera esquema antes del bucle.
4. Verificar `GET /api/health` = 200, frontend carga, simulación secuencial completa y detalle se lee desde PostgreSQL.

## 8. Recuperación ante errores

- **Migración falla**: no borrar datos. Revisar `docker compose logs migrate` y `alembic current`. Restaurar respaldo sólo si hubo corrupción confirmada.
- **Worker no inicia**: revisar `python -m app.deploy.wait_for_schema`; comprobar `alembic_version` y conectividad a DB.
- **API 503 /api/health**: revisar `DATABASE_URL`, red Docker/Render y estado de PostgreSQL.
- **HPC SSH/DNS falla**: `docker compose -p agrochaco-hpc -f hpc/docker-compose.hpc.yml logs`; repetir `check-dns.sh` y `check-ssh.sh`. No usar `down -v`.
- **Placement falla**: revisar `hpc/config/hostfile`, `HPC_NP`, `HPC_CPUS_PER_NODE`; no usar `--oversubscribe` en mediciones oficiales.
- **Benchmark aborta por equivalencia**: conservar `report.json` parcial; no usar para conclusiones de rendimiento; revisar configuración, binarios y tolerancias.
- **Render build frontend incorrecto**: confirmar que `VITE_API_URL` está configurado antes del build; en Vite el valor se incrusta en compilación.
- **Coste inesperado en Render**: detener servicios desde dashboard, no borrar la base sin respaldo, revisar planes y pipeline minutes.

## 9. Cierre

```bash
cd ~/Documents/AgroChaco
docker compose ps
docker compose -p agrochaco-hpc -f hpc/docker-compose.hpc.yml ps
# detener sin borrar datos
docker compose stop
docker compose -p agrochaco-hpc -f hpc/docker-compose.hpc.yml down
```

Nunca ejecutar `docker compose down -v` ni borrar `postgres_data`, `results_data`, `agrochaco_hpc_*`.
