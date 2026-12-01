# Fase 39A: Despliegue Final, Migraciones Seguras e Infraestructura Docker

**Proyecto:** AgroChaco  
**Rama:** `feature/integracion-docker-final`  
**Alcance:** Infraestructura Docker, migraciones seguras PostgreSQL, scripts de despliegue Linux/Windows y preparación de la defensa académica.

---

## 1. Objetivo

Preparar AgroChaco para un despliegue local completo, seguro, reproducible y compatible con **Ubuntu Linux** y **Windows (PowerShell + Docker Desktop)** integrando:

- Frontend React + TypeScript servido con Nginx.
- Backend FastAPI con autenticación **JWT** y hashing **Argon2id**, registro de usuarios y aislamiento multiusuario.
- PostgreSQL 16 con migraciones seguras por etapas (incluyendo compatibilidad con bases históricas y futura migración `012` de catálogos agrícolas de la fase 38G/38H).
- Worker asíncrono con motor científico C++17 en cuatro modalidades: **secuencial**, **OpenMP**, **MPI** e **híbrido (MPI + OpenMP)**.
- Clúster HPC de **tres nodos virtuales** (`agrochaco-master`, `agrochaco-worker1`, `agrochaco-worker2`) integrados al worker sin exponer puertos SSH ni montar `/var/run/docker.sock`.

---

## 2. Arquitectura Docker

```text
Navegador (localhost:5174)
   │
   ▼
agrochaco_frontend (nginx:alpine, :5174 -> :80)
   │ HTTP API (localhost:8001)
   ▼
agrochaco_backend (FastAPI + Uvicorn, :8001) ──┐
   │                                            │
   ├──► agrochaco_db (postgres:16, :5432/5433) ◄┼── agrochaco_migrate (guarda segura Alembic)
   │                                            │
   └──► results_data (/app/results/simulations) ◄── agrochaco_worker (simulation_worker)
                                                        │
                        red agrochaco_hpc_net (SSH Ed25519 + StrictHostKeyChecking=yes)
                        volumen agrochaco_hpc_results_data (/opt/agrochaco/results)
                                                        ▼
                                    ┌───────────────────┼───────────────────┐
                                    ▼                   ▼                   ▼
                            agrochaco-master    agrochaco-worker1   agrochaco-worker2
                              (1 slot / 2 CPU)    (1 slot / 2 CPU)    (1 slot / 2 CPU)
```

### Diferencia entre nodos virtuales Docker y máquinas físicas

Los contenedores `agrochaco-master`, `agrochaco-worker1` y `agrochaco-worker2` son **tres nodos virtuales Docker**, no tres computadoras físicas independientes:

- Comparten el mismo kernel Linux, procesador físico, memoria RAM y reloj del host anfitrión.
- Aíslan red (`agrochaco_hpc_net`), hostnames DNS, procesos (`sshd` y ranks MPI), sistema de archivos y claves Ed25519 por contenedor.
- En ejecución local (`AGROCHACO_MPI_EXECUTION=local`), `MPI_Get_processor_name` reporta un único host; en el clúster puenteado (`cluster`), reporta tres nodos virtuales distintos (`observedNodeNames`).

---

## 3. Servicios y Dependencias

### Stack principal (`docker-compose.yml`, proyecto `agrochaco`)

| Servicio | Contenedor | Imagen | Depende de | Propósito |
| --- | --- | --- | --- | --- |
| `db` | `agrochaco_db` | `postgres:16` | — | Persistencia PostgreSQL (`pg_isready` healthcheck). |
| `migrate` | `agrochaco_migrate` | `agrochaco-backend:local` | `db` (`service_healthy`) | Ejecuta `scripts/deploy/migrate_guard.py` (evita `upgrade head` directo si hay simulaciones históricas sin `usuario_id`). |
| `backend` | `agrochaco_backend` | `agrochaco-backend:local` | `db` (`service_healthy`), `migrate` (`service_completed_successfully`) | API FastAPI (`/api/health` healthcheck). |
| `worker` | `agrochaco_worker` | `agrochaco-backend:local` | `db` (`service_healthy`), `migrate` (`service_completed_successfully`) | Espera esquema (`app.deploy.wait_for_schema`) y ejecuta `app.workers.simulation_worker --loop`. |
| `frontend` | `agrochaco_frontend` | `agrochaco-frontend:local` | `backend` (`service_healthy`) | UI React/TypeScript compilada con Vite y servida en Nginx. |

### Clúster HPC (`hpc/docker-compose.hpc.yml`, proyecto `agrochaco-hpc`)

- `agrochaco-master`, `agrochaco-worker1`, `agrochaco-worker2`: construidos desde `hpc/Dockerfile` (usuario no root `hpcuser` UID/GID `10001`, OpenMPI, GCC/G++, CMake, OpenMP, `agrochaco_mpi`, `agrochaco_hibrido`, `mpi_probe`, `sshd` en clave Ed25519 generada al arranque).
- `docker-compose.hpc-bridge.yml`: conecta únicamente al servicio `worker` a la red externa `agrochaco_hpc_net` y monta en solo lectura la clave privada del master (`agrochaco_hpc_private_keys:/opt/hpc/private:ro`), `known_hosts` (`agrochaco_hpc_public_keys:/opt/hpc/public:ro`), `hpc/config/hostfile` y el volumen compartido `agrochaco_hpc_results_data:/opt/agrochaco/results`.

---

## 4. Redes y Volúmenes

| Recurso | Tipo | Nombre | Uso |
| --- | --- | --- | --- |
| Red principal | Bridge | `agrochaco_default` | Comunicación interna `db`, `migrate`, `backend`, `worker`, `frontend`. |
| Red HPC | Bridge | `agrochaco_hpc_net` | Comunicación MPI/SSH entre los 3 nodos virtuales y `worker` (bridge). |
| Volumen DB | Persistente | `agrochaco_postgres_data` | Datos de PostgreSQL (`/var/lib/postgresql/data`). |
| Volumen resultados | Persistente | `agrochaco_results_data` | JSON permanentes compartidos entre `backend` y `worker`. |
| Volumen resultados HPC | Persistente | `agrochaco_hpc_results_data` | Archivos temporales de trabajo MPI/híbrido por job. |
| Volúmenes SSH HPC | Persistentes | `agrochaco_hpc_private_keys`, `agrochaco_hpc_worker{1,2}_private_keys`, `agrochaco_hpc_public_keys`, `agrochaco_hpc_*_host_keys` | Claves Ed25519 por nodo y confianza `known_hosts`/`authorized_keys` sin claves en el repositorio. |

> **Regla crítica:** Nunca ejecutar `docker compose down -v` ni `docker volume prune`; destruye `postgres_data`, resultados y claves SSH.

---

## 5. Requisitos Técnicos

- **Sistema operativo:** Ubuntu Linux 22.04/24.04 o Windows 10/11 con Docker Desktop (WSL 2 backend).
- **Herramientas:** Docker Engine + Docker Compose v2 (`docker compose`). Bash 4+ en Linux; PowerShell 5.1+ o 7 (`pwsh`) en Windows.
- **Recursos recomendados:** Al menos 6–8 CPUs lógicas para ejecutar el clúster de 3 nodos con `HPC_CPUS=2.0` cada uno (en equipos reducidos ajustar `hpc/.env` y `AGROCHACO_HPC_*` coordinadamente) y **>= 5 GB de espacio libre en disco** antes de construir imágenes.
- **Puertos locales por defecto:** `5432` (PostgreSQL, configurable vía `POSTGRES_PORT`), `8001` (Backend API, `BACKEND_PORT`), `5174` (Frontend, `FRONTEND_PORT`).

---

## 6. Configuración de Variables de Entorno

Partir desde `.env.example` hacia `.env` (**no versionar `.env` ni mostrar secretos en terminal o logs**):

| Variable | Requisito / Validación |
| --- | --- |
| `POSTGRES_DB`, `POSTGRES_USER` | No vacíos (ej. `agrochaco`, `agrochaco_user`). |
| `POSTGRES_PASSWORD` | Obligatoria, >= 8 caracteres, sin valores de ejemplo y sin `@ : / ? # %` ni espacios para no romper `DATABASE_URL`. |
| `POSTGRES_PORT`, `BACKEND_PORT`, `FRONTEND_PORT` | Puertos TCP válidos (`1..65535`). |
| `JWT_SECRET_KEY` | Obligatoria, **>= 32 caracteres** aleatorios, sin valores de ejemplo. |
| `JWT_ALGORITHM` | `HS256`, `HS384` o `HS512`. |
| `JWT_EXPIRE_MINUTES` | Entero positivo (por defecto `480`). |
| `AUTH_SEED_EMAIL`, `AUTH_SEED_PASSWORD`, `AUTH_SEED_NAME` | Correo válido, contraseña >= 8 caracteres sin placeholders y nombre no vacío para `app.db.seed_auth`. |
| `CORS_ALLOW_ORIGINS` | Debe incluir `http://localhost:5174` y `http://127.0.0.1:5174` (o el puerto configurado en `FRONTEND_PORT`). |
| `VITE_API_URL` | URL de la API incrustada al compilar el frontend (`http://localhost:8001`). |
| `AGROCHACO_MPI_EXECUTION` | Dejar comentada en `.env` (usa `cluster` con `hpc-bridge` y `local` sin bridge), o fijar `cluster` cuando se opere con el clúster HPC. |

Para generar secretos seguros en Linux sin imprimirlos en archivos versionados:

```bash
python3 -c 'import secrets; print("JWT_SECRET_KEY=" + secrets.token_urlsafe(48))'
```

En PowerShell:

```powershell
$bytes = New-Object byte[] 48; [System.Security.Cryptography.RandomNumberGenerator]::Fill($bytes); [Convert]::ToBase64String($bytes)
```

---

## 7. Scripts de Despliegue Local (`scripts/deploy/`)

| Acción | Bash (Ubuntu) | PowerShell (Windows) | Comportamiento |
| --- | --- | --- | --- |
| Verificación previa (solo lectura) | `./scripts/deploy/preflight.sh` | `.\scripts\deploy\preflight.ps1` | Valida Docker, disco, `.env` (JWT/DB/Seed sin mostrar secretos), puertos, Compose y conflictos de contenedores. |
| Respaldo PostgreSQL | `./scripts/deploy/backup.sh` | `.\scripts\deploy\backup.ps1` | `pg_dump -Fc` con timestamp + verificación `pg_restore -l`; `--with-results` respalda volúmenes de resultados. |
| Construcción controlada | `./scripts/deploy/build.sh --with-hpc` | `.\scripts\deploy\build.ps1 -WithHpc` | Compila imagen compartida `agrochaco-backend:local` una sola vez, luego `frontend` y `hpc`, reutilizando caché. |
| Migración segura | `./scripts/deploy/migrate.sh --confirm` | `.\scripts\deploy\migrate.ps1 -Confirm` | Inspecciona revisión, detiene escritores, respalda, migra por etapas `010 -> seed -> assign -> 011 -> head`, verifica integridad. |
| Inicio ordenado | `./scripts/deploy/up.sh --mode cluster` | `.\scripts\deploy\up.ps1 -Mode cluster` | Inicia en orden HPC -> DB -> migrate (guarda segura) -> backend -> worker -> frontend esperando healthchecks. |
| Diagnóstico (solo lectura) | `./scripts/deploy/doctor.sh --mode cluster` | `.\scripts\deploy\doctor.ps1 -Mode cluster` | Verifica contenedores, `/api/health`, frontend, PostgreSQL, Alembic, DNS/SSH HPC, binarios C++, OpenMP/MPI y logs redactados. |
| Apagado seguro | `./scripts/deploy/down.sh --confirm` | `.\scripts\deploy\down.ps1 -Confirm` | Detiene servicios sin borrar volúmenes ni respaldos. |

---

## 8. Instalación Nueva

### Ubuntu Linux

```bash
cd /home/firnt/AgroChaco-final
cp .env.example .env
cp hpc/.env.example hpc/.env
# Editar .env con credenciales seguras (POSTGRES_PASSWORD, JWT_SECRET_KEY, AUTH_SEED_PASSWORD)

./scripts/deploy/preflight.sh --mode cluster
./scripts/deploy/build.sh --with-hpc --parallel 2
./scripts/deploy/up.sh --mode cluster --with-seed
./scripts/deploy/doctor.sh --mode cluster --with-mpi-smoke
```

### Windows PowerShell

```powershell
cd C:\ruta\AgroChaco-final
Copy-Item .env.example .env
Copy-Item hpc\.env.example hpc\.env
# Editar .env con credenciales seguras

.\scripts\deploy\preflight.ps1 -Mode cluster
.\scripts\deploy\build.ps1 -WithHpc -Parallel 2
.\scripts\deploy\up.ps1 -Mode cluster -WithSeed
.\scripts\deploy\doctor.ps1 -Mode cluster -WithMpiSmoke
```

---

## 9. Actualización de una Instalación Existente y Migraciones Seguras

### Riesgo de `alembic upgrade head` directo

En bases históricas (por ejemplo en `008_referencia_hpc`) con filas previas en `simulaciones`, ejecutar directamente `alembic upgrade head` aplica `009_usuarios_auth`, `010_simulaciones_usuario_id` y luego **falla en `011_usuario_id_not_null`** porque existen simulaciones con `usuario_id IS NULL`.

Para evitarlo:

1. El servicio `migrate` en `docker-compose.yml` ejecuta `scripts/deploy/migrate_guard.py`, que **bloquea automáticamente** `alembic upgrade head` si detecta simulaciones sin propietario.
2. El script `scripts/deploy/migrate.sh` (o `migrate.ps1`) ejecuta la secuencia segura e idempotente sin `downgrade` ni borrado de datos:

```bash
# 1. Inspección previa sin cambios
./scripts/deploy/migrate.sh --check

# 2. Migración por etapas autorizada (detiene escritores, respalda, migra y verifica)
./scripts/deploy/migrate.sh --confirm --start-services --mode cluster
```

Etapas internas ejecutadas por `migrate.sh --confirm` / `migrate.ps1 -Confirm`:

1. Verifica que `agrochaco_db` corresponda al directorio del proyecto.
2. Consulta revisión Alembic actual, simulaciones totales, simulaciones sin propietario y trabajos activos (`queued`/`running`).
3. Detiene de forma controlada `backend` y `worker` si están activos.
4. Genera respaldo `pg_dump -Fc` en `backups/agrochaco_<db>_<TS>.dump` y lo valida con `pg_restore -l`.
5. Si la revisión es anterior a `010_simulaciones_usuario_id`, aplica `alembic upgrade 010_simulaciones_usuario_id` (si ya está en `010`, `011` o posterior, no retrocede).
6. Ejecuta `python -m app.db.seed_auth` (idempotente; no sobrescribe contraseñas existentes).
7. Ejecuta `python -m app.db.assign_historical_simulations` para asignar `usuario_id` únicamente donde sea `NULL`.
8. Verifica que `COUNT(*) FROM simulaciones WHERE usuario_id IS NULL` sea `0`.
9. Si aún está antes de `011_usuario_id_not_null`, aplica `alembic upgrade 011_usuario_id_not_null`.
10. Aplica `alembic upgrade head` para incluir migraciones posteriores (incluida la futura migración `012` de catálogos agrícolas de la Máquina 1).
11. Verifica integridad final (`current_revision == head`, `null_owner_simulations == 0`, preservación de simulaciones).
12. Cuando se integre la fase 38G/38H, ejecutar el comando de carga de catálogos que defina dicha rama antes o inmediatamente después de levantar `backend`.

---

## 10. Respaldo y Recuperación ante Errores

### Respaldo manual en formato custom

```bash
./scripts/deploy/backup.sh --with-results
# Verificación manual equivalente:
docker exec -i agrochaco_db pg_restore -l < backups/agrochaco_agrochaco_YYYYMMDD_HHMMSS.dump | head -n 20
```

### Escenarios de recuperación

1. **Conflicto de contenedor `agrochaco_db` en Máquina 2 (`/home/firnt/AgroChaco` vs `/home/firnt/AgroChaco-final`):**
   - `preflight.sh` y `migrate.sh` detectan si `agrochaco_db` pertenece a otro `working_dir` y se detienen sin tocar esa base.
   - Antes de migrar al despliegue definitivo, respaldar la base activa desde el contenedor antiguo sin detenerlo aún:
     `./scripts/deploy/backup.sh --container agrochaco_db --env-file /ruta/.env_de_respaldo`
   - Luego detener el stack antiguo de forma controlada (`docker compose -f /home/firnt/AgroChaco/docker-compose.yml stop`) o restaurar el `.dump` verificado en una instancia nueva con puerto libre.
2. **Bloqueo preventivo de `migrate` (`exit 2`):**
   - Indica que hay simulaciones históricas sin `usuario_id`. Ejecutar `./scripts/deploy/migrate.sh --confirm` (Linux) o `.\scripts\deploy\migrate.ps1 -Confirm` (Windows).
3. **Restauración desde respaldo custom (solo ante corrupción confirmada, en ventana autorizada):**
   ```bash
   docker compose stop backend worker
   docker exec -T agrochaco_db psql -U "$POSTGRES_USER" -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='${POSTGRES_DB}' AND pid <> pg_backend_pid();"
   docker exec -T agrochaco_db dropdb -U "$POSTGRES_USER" --if-exists "$POSTGRES_DB"
   docker exec -T agrochaco_db createdb -U "$POSTGRES_USER" "$POSTGRES_DB"
   docker exec -i agrochaco_db pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner < backups/agrochaco_agrochaco_YYYYMMDD_HHMMSS.dump
   ```
4. **Fallo de SSH/DNS en clúster HPC:**
   - Ejecutar `bash hpc/scripts/check-dns.sh` y `bash hpc/scripts/check-ssh.sh`, revisar `docker compose -p agrochaco-hpc -f hpc/docker-compose.hpc.yml logs`. Nunca usar `down -v`.

---

## 11. Validación HPC y Pruebas Funcionales (Post-Integración)

### Estado de validaciones

- **Ejecutadas en esta fase (estáticas, sin alterar bases ni contenedores):** sintaxis Bash (`bash -n`), validación de archivos Compose (`docker compose config --quiet` con entorno temporal), sintaxis Python (`py_compile` sobre `migrate_guard.py` y `verify_post_merge.py`), pruebas estáticas existentes (`hpc/tests/test_hpc_config.py`, `hpc/tests/test_ssh_provisioning.py`, `deploy/tests/test_render_config.py`) y `git diff --check`.
- **Pendientes (después de integrar ramas 38G/38H y 39A):** construcción de imágenes, migración real, arranque completo del stack + clúster HPC, validación HTTP multiusuario, pruebas de catálogos 38GH, ejecución de las 4 modalidades y verificación visual en navegador.

### Validación del clúster HPC

```bash
bash hpc/scripts/check-dns.sh
bash hpc/scripts/check-ssh.sh
bash hpc/scripts/check-versions.sh
bash hpc/scripts/smoke-test.sh
bash hpc/scripts/check-placement.sh
```

### Pruebas automatizadas HTTP (Autenticación, Multiusuario, Paralelismo y Exportaciones)

Tras integrar la rama de Máquina 1 y levantar el sistema:

```bash
# Autenticación + aislamiento multiusuario
python3 scripts/deploy/verify_post_merge.py

# Incluyendo las 4 modalidades equivalentes (secuencial, openmp, mpi, hibrido) en clúster (3 nodos)
python3 scripts/deploy/verify_post_merge.py --with-parallel --nodes 3 --mpi-processes 3 --openmp-threads 2

# Incluyendo catálogos agrícolas de Fase 38GH (ajustar rutas exactas según API integrada)
python3 scripts/deploy/verify_post_merge.py --with-parallel --catalog-endpoints "/api/catalogs/zones,/api/catalogs/soils"
```

Criterios verificados por `verify_post_merge.py`:
- **Autenticación:** `/api/health` (`200`), rutas privadas sin token (`401`), registro (`201`), correo duplicado (`409`), contraseña incorrecta (`401`), login (`200`), `/api/auth/me` (`200`).
- **Multiusuario:** usuario nuevo B ve historial vacío (`0`); usuario B recibe `404` al consultar, ejecutar, exportar CSV/JSON o eliminar una simulación de usuario A.
- **Paralelismo equivalente:** ejecuta `secuencial`, `openmp`, `mpi` e `hibrido` con parámetros idénticos, comprueba persistencia, `executionResources`, `observed.hosts`, tolerancias científicas (`|ΔaverageCWSI| <= 1e-6`, `|ΔsoilMoistureFinalPercent| <= 1e-3`, `|ΔestimatedYieldTnHa| <= 1e-3`) y reporta las métricas medidas sin fabricar valores.

### Verificación manual de Frontend (6 módulos)

1. **Dashboard** (`/`): métricas propias del usuario autenticado (en cero para usuario nuevo).
2. **Nueva Simulación** (`/nueva-simulacion`): carga de catálogos compartidos (tras 38GH), validaciones de suelo/humedad y envío por modalidad.
3. **Ejecución en Vivo** (`/ejecucion`): seguimiento de progreso y cancelación de trabajo activo.
4. **Resultados y Análisis** (`/resultados`): gráficos, tablas, balance hídrico, tarjetas de recursos observados y exportaciones CSV/JSON autenticadas.
5. **Benchmark y Speedup** (`/comparacion-rendimiento`): comparación de tiempos, speedup y eficiencia con referencia secuencial del mismo usuario.
6. **Historial de Corridas** (`/historial`): listado filtrado por propietario, detalle y eliminación.

---

## 12. Lista de Comprobación para la Defensa Académica

1. **Encendido controlado:** Ejecutar `./scripts/deploy/preflight.sh` y `./scripts/deploy/up.sh --mode cluster` (o revisar `./scripts/deploy/doctor.sh --mode cluster --with-mpi-smoke`).
2. **Verificación de los 3 nodos HPC:** Mostrar `docker compose -p agrochaco-hpc -f hpc/docker-compose.hpc.yml ps`, `check-ssh.sh` y `check-placement.sh` aclarando que son tres nodos virtuales Docker.
3. **Acceso desde navegador:** Abrir `http://localhost:5174` (limpio en `/login`).
4. **Registro e inicio de sesión:** Registrar cuenta nueva en `/registro` e iniciar sesión en `/login`; mostrar aislamiento creando o consultando datos con dos usuarios.
5. **Creación de simulación:** Crear simulación desde Nueva Simulación usando catálogos agrícolas integrados.
6. **Ejecución de las 4 modalidades:** Ejecutar secuencial, OpenMP, MPI (3 nodos) e híbrido (MPI + OpenMP) con parámetros comparables.
7. **Resultados científicos:** Inspeccionar CWSI, humedad final, rendimiento estimado y balance hídrico en Resultados y Análisis.
8. **Comparación y Speedup/Eficiencia:** Mostrar módulo Benchmark y Speedup destacando procesos, hilos y nodos observados reales.
9. **Historial y exportación:** Consultar Historial de Corridas y descargar exportaciones CSV y JSON.
10. **Recuperación ante errores:** Tener ubicado el respaldo `backups/agrochaco_*.dump` verificado con `pg_restore -l` y los comandos de diagnóstico (`doctor.sh`).

---

## 13. Limitaciones Reales

- **Espacio en disco en Máquina 2:** Solo ~13 GB libres; construir imágenes reutilizando caché y evitar compilaciones duplicadas o imágenes huérfanas innecesarias.
- **Contenedor `agrochaco_db` preexistente en Máquina 2:** Actualmente ocupado por el repositorio previo `/home/firnt/AgroChaco` en el puerto `5433`; el despliegue desde `/home/firnt/AgroChaco-final` requiere respaldo y detención o migración controlada del stack anterior antes de iniciar en este directorio.
- **Archivo `.env` ausente en `/home/firnt/AgroChaco-final`:** Debe crearse a partir de `.env.example` antes de iniciar servicios.
- **Catálogos agrícolas (Fase 38G/38H y migración `012`):** Desarrollados en Máquina 1; la carga de catálogos y las pruebas de los endpoints de catálogo quedan pendientes hasta integrar ambas ramas.
- **Pruebas en vivo pendientes:** La ejecución real de contenedores, migración sobre base activa, SSH HPC y corridas end-to-end no se ejecutaron en esta fase por restricción de no alterar el entorno ni la base activa.
- **PowerShell en Linux:** `pwsh` no está instalado en este host Ubuntu; los scripts `.ps1` requieren validación directa en Windows PowerShell.
- **Seguridad de transporte local:** Despliegue pensado para localhost/red académica; para exposición en red externa se debe colocar proxy inverso con TLS (HTTPS).
