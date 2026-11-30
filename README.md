# AgroChaco

Simulador paralelo y distribuido de sequías y estrés hídrico en cultivos de maíz del Gran Chaco. Integra motor C++17 (secuencial, OpenMP, MPI e híbrido), backend FastAPI con PostgreSQL/Alembic, worker asíncrono, frontend React+Vite y configuración de despliegue en Render.

## Estado actual

- Fase 8B.1: clúster HPC virtual con control de placement, presupuesto CPU por nodo y ejecución distribuida sin fallback silencioso.
- Fase 9: benchmarks reproducibles con perfiles `quick/full`, escalabilidad fuerte/débil, equivalencia numérica y resúmenes CSV/JSON.
- Fase 10/11: preparación Render con blueprint, detalle de resultados compartido en PostgreSQL, `preDeployCommand`, health checks y documentación de validación final.

## Estructura relevante

- `motor/`: motor C++17 y tests de equivalencia.
- `backend/`: API FastAPI, modelos, migraciones Alembic, worker y servicios.
- `frontend/`: SPA React + Vite, build Docker y nginx para Render/local.
- `hpc/`: Docker Compose HPC, scripts de verificación, hostfile y lanzadores remotos.
- `benchmarks/`: matriz, runner, summarizer y pruebas ligeras.
- `deploy/tests/`: pruebas estáticas de configuración Render.
- `docs/`: guías por fase y validación final.

## Ejecución local con Docker Compose

Desde la raíz del repositorio:

```bash
cp .env.example .env
docker compose up -d --build
docker compose ps
```

Servicios locales: frontend `http://localhost:5174`, API `http://localhost:8001/api/health`, PostgreSQL `localhost:${POSTGRES_PORT}`. El volumen `postgres_data` y `results_data` se conservan.

## Validación ligera en este entorno

```powershell
$env:PYTHONPATH='C:\Users\HP\AppData\Local\Temp\opencode\deps'
python -m unittest discover -s benchmarks/tests -p 'test_benchmark_core.py' -v
python -m unittest discover -s hpc/tests -p 'test_hpc_config.py' -v
python -m unittest discover -s deploy/tests -p 'test_render_config.py' -v
$env:DATABASE_URL='sqlite://'; python -m unittest discover -s backend/tests_unit -p 'test_hpc_integration.py' -v
python -m py_compile backend/app/main.py backend/app/db/database.py backend/app/api/simulations.py backend/app/services/export_service.py backend/app/services/motor_service.py backend/app/db/repository.py backend/app/deploy/wait_for_schema.py backend/alembic/env.py benchmarks/benchmark_core.py benchmarks/run_benchmark.py benchmarks/summarize_benchmarks.py
git diff --check
```

## Render

El blueprint `render.yaml` define `agrochaco-web`, `agrochaco-api`, `agrochaco-worker` y `agrochaco-db`. `VITE_API_URL` y `CORS_ALLOW_ORIGINS` se completan con las URLs reales; `VITE_API_URL` se incorpora durante el build Docker del frontend. En el plan 1c-2g actual, Render queda limitado a la modalidad secuencial para demostración pública; MPI/híbrido/cluster permanecen fuera de Render.

## Documentación clave

- `docs/FASE_8B.md`: infraestructura y correcciones HPC.
- `docs/FASE_9.md`: benchmarks y equivalencia numérica.
- `docs/FASE_10.md`: despliegue Render y limitaciones.
- `docs/VALIDACION_FINAL.md`: comandos exactos para pruebas en Ubuntu antes de la defensa.
