#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/common.sh"

MODE="cluster"
SKIP_PREFLIGHT=false
WITH_SEED=false
ENV_PATH="$DEFAULT_ENV_FILE"

usage() {
    cat <<'EOF'
Uso: up.sh [--mode cluster|local] [--with-seed] [--skip-preflight] [--env-file RUTA]

Inicio ordenado del sistema AgroChaco respetando dependencias y healthchecks:
  cluster: HPC (master, worker1, worker2) -> db -> migrate (seguro) -> backend -> worker (bridge) -> frontend
  local:   db -> migrate (seguro) -> backend -> worker -> frontend
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --mode) MODE="${2:-cluster}"; shift 2 ;;
        --with-seed) WITH_SEED=true; shift ;;
        --skip-preflight) SKIP_PREFLIGHT=true; shift ;;
        --env-file) ENV_PATH="${2:-}"; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) log_err "Argumento no reconocido: $1"; usage >&2; exit 2 ;;
    esac
done

if [[ "$MODE" != "cluster" && "$MODE" != "local" ]]; then
    log_err "--mode debe ser 'cluster' o 'local'."
    exit 2
fi

if [[ "$SKIP_PREFLIGHT" == false ]]; then
    "${SCRIPT_DIR}/preflight.sh" --mode "$MODE" --env-file "$ENV_PATH" --allow-existing
fi

[[ -f "$ENV_PATH" ]] && load_env_file "$ENV_PATH"

if [[ "$MODE" == "cluster" ]]; then
    log_info "1/6 Iniciando clúster HPC (agrochaco-master, agrochaco-worker1, agrochaco-worker2)..."
    compose_hpc up -d --wait agrochaco-master agrochaco-worker1 agrochaco-worker2
    log_ok "Clúster HPC saludable."
fi

log_info "2/6 Iniciando PostgreSQL (db)..."
compose_main up -d --wait db
log_ok "PostgreSQL saludable."

log_info "3/6 Ejecutando guarda segura de migraciones (migrate)..."
if ! compose_main run --rm migrate; then
    log_err "El servicio migrate detuvo el arranque por seguridad. Revise la salida o ejecute './scripts/deploy/migrate.sh --confirm'."
    exit 1
fi
log_ok "Esquema verificado/migrado."

log_info "Verificando carga inicial idempotente de catálogos agrícolas..."
compose_main run --rm --no-deps migrate python -m app.db.seed_catalogs
log_ok "Catálogos agrícolas verificados/cargados."

if [[ "$WITH_SEED" == true ]]; then
    log_info "Aprovisionando usuario semilla (idempotente)..."
    compose_main run --rm --no-deps migrate python -m app.db.seed_auth
fi

log_info "4/6 Iniciando Backend FastAPI..."
compose_main up -d --wait backend
log_ok "Backend saludable."

log_info "5/6 Iniciando Worker de simulaciones (modo=${MODE})..."
if [[ "$MODE" == "cluster" ]]; then
    compose_bridge up -d --no-deps worker
else
    compose_main up -d --no-deps worker
fi
log_ok "Worker iniciado."

log_info "6/6 Iniciando Frontend..."
compose_main up -d --wait frontend
log_ok "Frontend saludable."

be_port="${BACKEND_PORT:-8001}"
fe_port="${FRONTEND_PORT:-5174}"
echo "=== AgroChaco operativo (modo=${MODE}) ==="
echo "Frontend: http://localhost:${fe_port}"
echo "API:      http://localhost:${be_port}/api/health"
