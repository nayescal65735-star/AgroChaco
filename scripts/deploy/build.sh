#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/common.sh"

WITH_HPC=false
NO_CACHE=false
BACKEND_PARALLEL="${BACKEND_BUILD_PARALLEL:-2}"
HPC_PARALLEL="${HPC_BUILD_PARALLEL:-2}"

usage() {
    cat <<'EOF'
Uso: build.sh [--with-hpc] [--no-cache] [--parallel N]

Construye las imágenes Docker de AgroChaco de forma controlada, reutilizando
caché por defecto y evitando compilar backend tres veces.
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --with-hpc) WITH_HPC=true; shift ;;
        --no-cache) NO_CACHE=true; shift ;;
        --parallel) BACKEND_PARALLEL="${2:-2}"; HPC_PARALLEL="${2:-2}"; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) log_err "Argumento no reconocido: $1"; usage >&2; exit 2 ;;
    esac
done

if [[ ! "$BACKEND_PARALLEL" =~ ^[1-9][0-9]*$ ]]; then
    log_err "--parallel debe ser un entero positivo."
    exit 2
fi

[[ -f "$DEFAULT_ENV_FILE" ]] && load_env_file "$DEFAULT_ENV_FILE"

avail_kb="$(df -Pk "$PROJECT_ROOT" | awk 'NR==2 {print $4}')"
if (( avail_kb < 2097152 )); then
    log_err "Espacio insuficiente para construir imágenes (< 2.0 GB disponibles)."
    exit 1
fi

build_flags=()
[[ "$NO_CACHE" == true ]] && build_flags+=(--no-cache)

# migrate, backend y worker comparten image: agrochaco-backend:local; construir backend una sola vez.
log_info "Construyendo imagen compartida backend/worker/migrate (BUILD_PARALLEL=${BACKEND_PARALLEL})..."
BACKEND_BUILD_PARALLEL="$BACKEND_PARALLEL" compose_main build "${build_flags[@]}" --build-arg "BUILD_PARALLEL=${BACKEND_PARALLEL}" backend
log_ok "Imagen agrochaco-backend:local lista."

log_info "Construyendo imagen frontend..."
compose_main build "${build_flags[@]}" frontend
log_ok "Imagen agrochaco-frontend:local lista."

if [[ "$WITH_HPC" == true ]]; then
    log_info "Construyendo imagen del clúster HPC (HPC_BUILD_PARALLEL=${HPC_PARALLEL})..."
    HPC_BUILD_PARALLEL="$HPC_PARALLEL" compose_hpc build "${build_flags[@]}" --build-arg "BUILD_PARALLEL=${HPC_PARALLEL}" agrochaco-master
    log_ok "Imagen agrochaco-hpc:local lista."
fi
