#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/common.sh"

MODE="cluster"
ENV_PATH="$DEFAULT_ENV_FILE"
ALLOW_EXISTING_CONTAINERS=false

usage() {
    cat <<'EOF'
Uso: preflight.sh [--mode cluster|local] [--env-file RUTA] [--allow-existing]

Verificación previa no destructiva para AgroChaco (Docker, disco, puertos,
conflictos de proyecto/contenedores/redes/volúmenes y variables JWT/PostgreSQL).
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --mode)
            MODE="${2:-}"
            shift 2 ;;
        --env-file)
            ENV_PATH="${2:-}"
            shift 2 ;;
        --allow-existing)
            ALLOW_EXISTING_CONTAINERS=true
            shift ;;
        -h|--help)
            usage
            exit 0 ;;
        *)
            log_err "Argumento no reconocido: $1"
            usage >&2
            exit 2 ;;
    esac
done

if [[ "$MODE" != "cluster" && "$MODE" != "local" ]]; then
    log_err "--mode debe ser 'cluster' o 'local'."
    exit 2
fi

ERRORS=0
echo "=== AgroChaco Preflight (modo=${MODE}, solo lectura) ==="
echo "Proyecto raíz: ${PROJECT_ROOT}"
echo "Proyecto Compose principal: ${MAIN_PROJECT_NAME}"
[[ "$MODE" == "cluster" ]] && echo "Proyecto Compose HPC: ${HPC_PROJECT_NAME}"

# 1. Docker y Docker Compose
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    log_ok "Docker disponible: $(docker --version)"
else
    log_err "Docker no está disponible o el demonio no responde."
    ERRORS=$((ERRORS + 1))
fi

if docker compose version >/dev/null 2>&1; then
    log_ok "Docker Compose disponible: $(docker compose version)"
else
    log_err "Docker Compose v2 no está disponible."
    ERRORS=$((ERRORS + 1))
fi

# 2. Almacenamiento disponible (al menos 2 GB libres; aviso bajo 5 GB)
avail_kb="$(df -Pk "$PROJECT_ROOT" | awk 'NR==2 {print $4}')"
avail_gb="$(awk -v kb="$avail_kb" 'BEGIN {printf "%.1f", kb/1048576}')"
if (( avail_kb < 2097152 )); then
    log_err "Espacio en disco insuficiente: ${avail_gb} GB disponibles (mínimo 2.0 GB)."
    ERRORS=$((ERRORS + 1))
elif (( avail_kb < 5242880 )); then
    log_warn "Espacio en disco ajustado: ${avail_gb} GB disponibles; evite compilaciones sin caché."
else
    log_ok "Espacio disponible: ${avail_gb} GB."
fi

# 3. Variables de entorno (.env)
if [[ -f "$ENV_PATH" ]]; then
    log_ok "Archivo de entorno encontrado: ${ENV_PATH}"
    load_env_file "$ENV_PATH"
    if ! validate_env_vars "$MODE"; then
        ERRORS=$((ERRORS + 1))
    fi
else
    log_err "No existe archivo de entorno en '${ENV_PATH}'. Copie .env.example a .env y complete secretos reales."
    ERRORS=$((ERRORS + 1))
fi

# 4. Validación sintáctica de archivos Compose
if [[ -f "$ENV_PATH" ]]; then
    if docker compose -p "$MAIN_PROJECT_NAME" --env-file "$ENV_PATH" -f "$MAIN_COMPOSE_FILE" config --quiet >/dev/null 2>&1; then
        log_ok "docker-compose.yml válido."
    else
        log_err "docker-compose.yml falló validación con '${ENV_PATH}'."
        ERRORS=$((ERRORS + 1))
    fi
    if [[ "$MODE" == "cluster" ]]; then
        if docker compose -p "$HPC_PROJECT_NAME" -f "$HPC_COMPOSE_FILE" config --quiet >/dev/null 2>&1; then
            log_ok "hpc/docker-compose.hpc.yml válido."
        else
            log_err "hpc/docker-compose.hpc.yml falló validación."
            ERRORS=$((ERRORS + 1))
        fi
        # Si hpc_net aún no existe, config sigue validando sintaxis external.
        if docker compose -p "$MAIN_PROJECT_NAME" --env-file "$ENV_PATH" -f "$MAIN_COMPOSE_FILE" -f "$BRIDGE_COMPOSE_FILE" config --quiet >/dev/null 2>&1; then
            log_ok "docker-compose.hpc-bridge.yml válido."
        else
            log_err "docker-compose.hpc-bridge.yml falló validación."
            ERRORS=$((ERRORS + 1))
        fi
    fi
fi

# 5. Detección de contenedores existentes y conflictos de proyecto/directorio
CONTAINERS=(agrochaco_db agrochaco_migrate agrochaco_backend agrochaco_worker agrochaco_frontend)
if [[ "$MODE" == "cluster" ]]; then
    CONTAINERS+=(agrochaco-master agrochaco-worker1 agrochaco-worker2)
fi

for cname in "${CONTAINERS[@]}"; do
    if docker ps -a --format '{{.Names}}' | grep -qx "$cname"; then
        c_state="$(docker inspect "$cname" --format '{{.State.Status}}' 2>/dev/null || echo desconocido)"
        c_proj="$(docker inspect "$cname" --format '{{index .Config.Labels "com.docker.compose.project"}}' 2>/dev/null || true)"
        c_wd="$(docker inspect "$cname" --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' 2>/dev/null || true)"
        expected_wd="$PROJECT_ROOT"
        if [[ "$cname" == agrochaco-* ]]; then
            expected_wd="${PROJECT_ROOT}/hpc"
        fi
        if [[ -n "$c_wd" && "$c_wd" != "$expected_wd" ]]; then
            log_err "Conflicto de contenedor '${cname}' (estado=${c_state}): pertenece a proyecto '${c_proj}' en '${c_wd}', no a '${expected_wd}'."
            ERRORS=$((ERRORS + 1))
        elif [[ "$ALLOW_EXISTING_CONTAINERS" == true ]]; then
            log_warn "Contenedor existente '${cname}' (estado=${c_state}, proyecto=${c_proj})."
        else
            log_warn "Contenedor existente '${cname}' detectado (estado=${c_state}, proyecto=${c_proj}). Use --allow-existing si es actualización controlada."
        fi
    fi
done

# 6. Redes y volúmenes existentes
for net in "${MAIN_PROJECT_NAME}_default" agrochaco_hpc_net; do
    if docker network inspect "$net" >/dev/null 2>&1; then
        net_proj="$(docker network inspect "$net" --format '{{index .Labels "com.docker.compose.project"}}' 2>/dev/null || true)"
        log_info "Red existente detectada: ${net} (proyecto=${net_proj:-sin-etiqueta})."
    fi
done

VOLUMES_TO_CHECK=("${MAIN_PROJECT_NAME}_postgres_data" "${MAIN_PROJECT_NAME}_results_data" agrochaco_hpc_results_data agrochaco_hpc_private_keys agrochaco_hpc_public_keys)
if [[ "$MAIN_PROJECT_NAME" != "agrochaco" ]]; then
    VOLUMES_TO_CHECK+=(agrochaco_postgres_data)
fi
for vol in "${VOLUMES_TO_CHECK[@]}"; do
    if docker volume inspect "$vol" >/dev/null 2>&1; then
        vol_proj="$(docker volume inspect "$vol" --format '{{index .Labels "com.docker.compose.project"}}' 2>/dev/null || true)"
        log_info "Volumen existente detectado: ${vol} (proyecto=${vol_proj:-sin-etiqueta})."
    fi
done

# 7. Puertos del host
pg_port="${POSTGRES_PORT:-5432}"
be_port="${BACKEND_PORT:-8001}"
fe_port="${FRONTEND_PORT:-5174}"
check_port_free_or_owned "$pg_port" "agrochaco_db" || ERRORS=$((ERRORS + 1))
check_port_free_or_owned "$be_port" "agrochaco_backend" || ERRORS=$((ERRORS + 1))
check_port_free_or_owned "$fe_port" "agrochaco_frontend" || ERRORS=$((ERRORS + 1))

if (( ERRORS > 0 )); then
    log_err "Preflight finalizado con ${ERRORS} error(es). No se realizaron modificaciones."
    exit 1
fi

log_ok "Preflight completado sin errores."
