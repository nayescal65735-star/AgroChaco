#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/common.sh"

CONFIRM=false
INCLUDE_HPC=true
REMOVE_CONTAINERS=false

usage() {
    cat <<'EOF'
Uso: down.sh --confirm [--no-hpc] [--down]

Detiene de forma controlada los servicios de AgroChaco sin eliminar volúmenes,
imágenes ni respaldos (nunca ejecuta 'down -v').
Por defecto usa 'stop'; con '--down' ejecuta 'down' sin '-v'.
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --confirm) CONFIRM=true; shift ;;
        --no-hpc) INCLUDE_HPC=false; shift ;;
        --down) REMOVE_CONTAINERS=true; shift ;;
        -h|--help) usage; exit 0 ;;
        *) log_err "Argumento no reconocido: $1"; usage >&2; exit 2 ;;
    esac
done

if [[ "$CONFIRM" == false ]]; then
    log_err "Esta operación detiene los servicios activos. Agregue '--confirm' para autorizarla."
    exit 1
fi

[[ -f "$DEFAULT_ENV_FILE" ]] && load_env_file "$DEFAULT_ENV_FILE"

if [[ "$REMOVE_CONTAINERS" == true ]]; then
    log_info "Deteniendo y removiendo contenedores principales (conservando volúmenes)..."
    compose_main down
    if [[ "$INCLUDE_HPC" == true ]]; then
        log_info "Deteniendo clúster HPC (conservando volúmenes y claves)..."
        compose_hpc down
    fi
else
    log_info "Deteniendo servicios principales (stop)..."
    compose_main stop
    if [[ "$INCLUDE_HPC" == true ]]; then
        log_info "Deteniendo clúster HPC (stop)..."
        compose_hpc stop
    fi
fi

log_ok "Servicios detenidos de forma segura. Volúmenes y respaldos intactos."
