#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/common.sh"

CHECK_ONLY=false
CONFIRM=false
FORCE_STOP=false
START_SERVICES=false
MODE="cluster"
ENV_PATH="$DEFAULT_ENV_FILE"

usage() {
    cat <<'EOF'
Uso: migrate.sh [--check] [--confirm] [--force-stop] [--start-services] [--mode cluster|local] [--env-file RUTA]

Procedimiento seguro e idempotente de migración PostgreSQL (008 -> 010 -> seed ->
asignación histórica -> 011 -> head/012+) con respaldo previo pg_dump -Fc.

Opciones:
  --check           Solo inspecciona revisión Alembic, simulaciones y trabajos activos.
  --confirm         Autoriza detener backend/worker, respaldar y migrar la base.
  --force-stop      Permite detener worker aunque existan trabajos en cola/ejecución.
  --start-services  Inicia los servicios en orden al finalizar la migración.
  --mode            Modalidad al iniciar servicios ('cluster' o 'local').
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --check) CHECK_ONLY=true; shift ;;
        --confirm) CONFIRM=true; shift ;;
        --force-stop) FORCE_STOP=true; shift ;;
        --start-services) START_SERVICES=true; shift ;;
        --mode) MODE="${2:-cluster}"; shift 2 ;;
        --env-file) ENV_PATH="${2:-}"; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) log_err "Argumento no reconocido: $1"; usage >&2; exit 2 ;;
    esac
done

if [[ ! -f "$ENV_PATH" ]]; then
    log_err "No existe '${ENV_PATH}'."
    exit 1
fi
load_env_file "$ENV_PATH"
validate_env_vars "$MODE"

# 1. Verificar que agrochaco_db pertenezca a este proyecto/directorio si ya existe
if docker ps -a --format '{{.Names}}' | grep -qx "agrochaco_db"; then
    db_wd="$(docker inspect agrochaco_db --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' 2>/dev/null || true)"
    if [[ -n "$db_wd" && "$db_wd" != "$PROJECT_ROOT" ]]; then
        log_err "El contenedor 'agrochaco_db' pertenece a otro directorio ('${db_wd}'), no a '${PROJECT_ROOT}'."
        log_err "No se tocará esa base automáticamente. Respalde y migre en el proyecto correcto o detenga primero el stack anterior."
        exit 1
    fi
fi

if [[ "$CHECK_ONLY" == false && "$CONFIRM" == false ]]; then
    log_err "Esta operación puede detener backend/worker y modificar el esquema de PostgreSQL."
    log_err "Use '--check' para inspección o '--confirm' para autorizar la ejecución."
    exit 1
fi

if ! docker ps --format '{{.Names}}' | grep -qx "agrochaco_db"; then
    if [[ "$CHECK_ONLY" == true ]]; then
        log_err "El contenedor 'agrochaco_db' no está activo para inspección --check."
        exit 1
    fi
    log_info "Iniciando servicio 'db' y esperando healthcheck..."
    compose_main up -d --wait db
fi

# 2. Inspeccionar revisión Alembic y conteos
log_info "Inspeccionando estado actual de PostgreSQL y Alembic..."
INSPECT_JSON="$(compose_main run --rm --no-deps migrate python /opt/agrochaco/deploy/migrate_guard.py --inspect)"
printf '%s\n' "$INSPECT_JSON"

read_json_field() {
    python3 -c "import json,sys; d=json.loads(sys.argv[1]); print(d.get(sys.argv[2]))" "$INSPECT_JSON" "$1"
}

UNKNOWN_REV="$(read_json_field unknown_revision)"
CURRENT_REV="$(read_json_field current_revision)"
HEAD_REV="$(read_json_field head_revision)"
TOTAL_SIMS="$(read_json_field total_simulations)"
NULL_SIMS="$(read_json_field null_owner_simulations)"
ACTIVE_JOBS="$(read_json_field active_jobs)"
BEFORE_010="$(read_json_field before_010)"
BEFORE_011="$(read_json_field before_011)"
AT_HEAD="$(read_json_field at_head)"

if [[ "$UNKNOWN_REV" == "True" ]]; then
    log_err "La revisión actual '${CURRENT_REV}' no pertenece al historial Alembic conocido. Abortando."
    exit 1
fi

if [[ "$CHECK_ONLY" == true ]]; then
    log_ok "Inspección completada (modo solo lectura)."
    exit 0
fi

# 3. Verificar trabajos activos
if (( ACTIVE_JOBS > 0 )) && [[ "$FORCE_STOP" == false ]]; then
    log_err "Existen ${ACTIVE_JOBS} trabajo(s) activos ('queued' o 'running'). Espere a que finalicen o use '--force-stop'."
    exit 1
fi

# 4. Detención controlada de servicios escritores
for svc in backend worker; do
    if docker ps --format '{{.Names}}' | grep -qx "agrochaco_${svc}"; then
        log_info "Deteniendo servicio escritor '${svc}' de forma controlada..."
        compose_main stop "$svc"
    fi
done

# 5 y 6. Respaldo obligatorio pg_dump -Fc + pg_restore -l
"${SCRIPT_DIR}/backup.sh" --container agrochaco_db --env-file "$ENV_PATH"

# 7. Migración por etapas (nunca downgrade)
if [[ "$BEFORE_010" == "True" ]]; then
    log_info "Aplicando migración hasta '010_simulaciones_usuario_id'..."
    compose_main run --rm --no-deps migrate sh -c "cd /app/backend && alembic upgrade 010_simulaciones_usuario_id"
else
    log_info "Revisión actual (${CURRENT_REV}) ya alcanzó o superó 010_simulaciones_usuario_id."
fi

# 8. Aprovisionar usuario semilla (idempotente)
log_info "Aprovisionando usuario semilla mediante app.db.seed_auth..."
compose_main run --rm --no-deps migrate python -m app.db.seed_auth

# 9. Asignar simulaciones históricas sin propietario
log_info "Asignando simulaciones históricas sin propietario mediante app.db.assign_historical_simulations..."
compose_main run --rm --no-deps migrate python -m app.db.assign_historical_simulations

# 10. Verificar que no existan simulaciones con usuario_id NULL
POST_ASSIGN_JSON="$(compose_main run --rm --no-deps migrate python /opt/agrochaco/deploy/migrate_guard.py --inspect)"
POST_NULL_SIMS="$(python3 -c "import json,sys; print(json.loads(sys.argv[1])['null_owner_simulations'])" "$POST_ASSIGN_JSON")"
if (( POST_NULL_SIMS > 0 )); then
    log_err "Aún existen ${POST_NULL_SIMS} simulaciones con usuario_id NULL. Abortando antes de 011."
    exit 1
fi
log_ok "Verificado: 0 simulaciones con usuario_id NULL."

# 11. Aplicar migración 011 si aún falta
if [[ "$BEFORE_011" == "True" ]]; then
    log_info "Aplicando migración '011_usuario_id_not_null'..."
    compose_main run --rm --no-deps migrate sh -c "cd /app/backend && alembic upgrade 011_usuario_id_not_null"
fi

# 12. Aplicar migraciones posteriores disponibles (incluida 012_catalogos_agricolas)
log_info "Aplicando migraciones restantes hasta head (${HEAD_REV})..."
compose_main run --rm --no-deps migrate sh -c "cd /app/backend && alembic upgrade head"

# 13. Carga inicial idempotente de catálogos agrícolas (post-012)
log_info "Ejecutando carga inicial idempotente de catálogos agrícolas mediante app.db.seed_catalogs..."
compose_main run --rm --no-deps migrate python -m app.db.seed_catalogs

# 14. Verificación final de integridad
FINAL_JSON="$(compose_main run --rm --no-deps migrate python /opt/agrochaco/deploy/migrate_guard.py --inspect)"
FINAL_REV="$(python3 -c "import json,sys; print(json.loads(sys.argv[1])['current_revision'])" "$FINAL_JSON")"
FINAL_SIMS="$(python3 -c "import json,sys; print(json.loads(sys.argv[1])['total_simulations'])" "$FINAL_JSON")"
FINAL_NULLS="$(python3 -c "import json,sys; print(json.loads(sys.argv[1])['null_owner_simulations'])" "$FINAL_JSON")"

if [[ "$FINAL_REV" != "$HEAD_REV" || "$FINAL_NULLS" -ne 0 || "$FINAL_SIMS" -lt "$TOTAL_SIMS" ]]; then
    log_err "Verificación final falló (rev=${FINAL_REV}/${HEAD_REV}, sims=${FINAL_SIMS}/${TOTAL_SIMS}, nulls=${FINAL_NULLS})."
    exit 1
fi

log_ok "Migración completada con éxito: rev=${FINAL_REV}, simulaciones=${FINAL_SIMS}, sin_propietario=${FINAL_NULLS}."
log_ok "Catálogos agrícolas verificados/cargados de forma idempotente (app.db.seed_catalogs)."

if [[ "$START_SERVICES" == true ]]; then
    "${SCRIPT_DIR}/up.sh" --mode "$MODE" --skip-preflight
fi
