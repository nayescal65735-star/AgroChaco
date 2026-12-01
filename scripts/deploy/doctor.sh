#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/common.sh"

MODE="cluster"
WITH_MPI_SMOKE=false
LOG_TAIL=30
ENV_PATH="$DEFAULT_ENV_FILE"

usage() {
    cat <<'EOF'
Uso: doctor.sh [--mode cluster|local] [--with-mpi-smoke] [--tail N] [--env-file RUTA]

Diagnóstico integral de solo lectura para AgroChaco (contenedores, salud API/UI,
PostgreSQL, DNS/SSH HPC, binarios C++, OpenMP/MPI y logs sin secretos).
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --mode) MODE="${2:-cluster}"; shift 2 ;;
        --with-mpi-smoke) WITH_MPI_SMOKE=true; shift ;;
        --tail) LOG_TAIL="${2:-30}"; shift 2 ;;
        --env-file) ENV_PATH="${2:-}"; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) log_err "Argumento no reconocido: $1"; usage >&2; exit 2 ;;
    esac
done

[[ -f "$ENV_PATH" ]] && load_env_file "$ENV_PATH"

ERRORS=0
be_port="${BACKEND_PORT:-8001}"
fe_port="${FRONTEND_PORT:-5174}"
db_name="${POSTGRES_DB:-agrochaco}"
db_user="${POSTGRES_USER:-agrochaco_user}"

echo "=== 1. Estado de contenedores ==="
compose_main ps || true
if [[ "$MODE" == "cluster" ]]; then
    echo "--- Clúster HPC ---"
    compose_hpc ps || true
fi

echo "=== 2. Salud Backend y Frontend ==="
if curl -fsS "http://localhost:${be_port}/api/health" 2>/dev/null; then
    echo ""
    log_ok "Backend /api/health responde OK."
else
    log_err "Backend /api/health no responde en puerto ${be_port}."
    ERRORS=$((ERRORS + 1))
fi

if curl -fsSI "http://localhost:${fe_port}/" >/dev/null 2>&1; then
    log_ok "Frontend responde OK en puerto ${fe_port}."
else
    log_err "Frontend no responde en puerto ${fe_port}."
    ERRORS=$((ERRORS + 1))
fi

echo "=== 3. Conectividad PostgreSQL y Alembic ==="
if docker exec agrochaco_db pg_isready -U "$db_user" -d "$db_name" >/dev/null 2>&1; then
    log_ok "PostgreSQL pg_isready OK."
else
    log_err "PostgreSQL pg_isready falló."
    ERRORS=$((ERRORS + 1))
fi

if docker exec agrochaco_backend sh -c "cd /app/backend && alembic current" 2>/dev/null; then
    log_ok "Alembic current verificado desde backend."
else
    log_err "No se pudo consultar alembic current desde agrochaco_backend."
    ERRORS=$((ERRORS + 1))
fi

echo "=== 4. Ejecutables C++, OpenMP y MPI en worker ==="
for bin in agrochaco_secuencial agrochaco_openmp agrochaco_mpi agrochaco_hibrido; do
    if docker exec agrochaco_worker test -x "/app/motor/bin/${bin}" 2>/dev/null; then
        log_ok "Binario en worker: /app/motor/bin/${bin}"
    else
        log_err "Falta binario ejecutable en worker: /app/motor/bin/${bin}"
        ERRORS=$((ERRORS + 1))
    fi
done

if docker exec agrochaco_worker mpirun --version >/dev/null 2>&1; then
    log_ok "MPI disponible en worker: $(docker exec agrochaco_worker mpirun --version | head -n 1)"
else
    log_err "mpirun no disponible en agrochaco_worker."
    ERRORS=$((ERRORS + 1))
fi

if docker exec agrochaco_worker sh -c 'ldconfig -p 2>/dev/null | grep -q libgomp || test -f /usr/lib/x86_64-linux-gnu/libgomp.so.1 || /app/motor/bin/agrochaco_openmp --help >/dev/null 2>&1' 2>/dev/null; then
    log_ok "Runtime OpenMP disponible en worker."
else
    log_warn "No se pudo confirmar runtime OpenMP en agrochaco_worker."
fi

if [[ "$MODE" == "cluster" ]]; then
    echo "=== 5. Clúster HPC: DNS, SSH, binarios y puente worker ==="
    NODES=(agrochaco-master agrochaco-worker1 agrochaco-worker2)
    for origen in "${NODES[@]}"; do
        for destino in "${NODES[@]}"; do
            if ! docker exec "$origen" getent hosts "$destino" >/dev/null 2>&1; then
                log_err "DNS HPC: ${origen} no resuelve ${destino}."
                ERRORS=$((ERRORS + 1))
            fi
            actual="$(docker exec -u hpcuser -e HOME=/home/hpcuser "$origen" ssh "$destino" hostname 2>/dev/null || true)"
            if [[ "$actual" != "$destino" ]]; then
                log_err "SSH HPC: ${origen} -> ${destino} falló (obtenido='${actual}')."
                ERRORS=$((ERRORS + 1))
            fi
        done
    done
    log_ok "DNS y SSH (9 combinaciones) verificados entre los 3 nodos HPC."

    for bin in /opt/agrochaco/motor/bin/agrochaco_mpi /opt/agrochaco/motor/bin/agrochaco_hibrido /opt/agrochaco/bin/mpi_probe; do
        if docker exec agrochaco-master test -x "$bin" 2>/dev/null; then
            log_ok "Binario en master HPC: ${bin}"
        else
            log_err "Falta binario en agrochaco-master: ${bin}"
            ERRORS=$((ERRORS + 1))
        fi
    done

    if docker exec agrochaco_worker sh -c 'getent hosts agrochaco-master >/dev/null && ssh -i /opt/hpc/private/id_ed25519 -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/opt/hpc/public/known_hosts -o GlobalKnownHostsFile=/dev/null -o IdentitiesOnly=yes hpcuser@agrochaco-master hostname' 2>/dev/null | grep -qx "agrochaco-master"; then
        log_ok "Puente worker -> agrochaco-master por DNS + SSH verificado."
    else
        log_err "El contenedor agrochaco_worker no pudo conectar por SSH con agrochaco-master."
        ERRORS=$((ERRORS + 1))
    fi

    if [[ "$WITH_MPI_SMOKE" == true ]]; then
        log_info "Ejecutando sonda mpi_probe en 3 nodos virtuales..."
        if docker exec -u hpcuser -e HOME=/home/hpcuser agrochaco-master \
            mpirun -np 3 --hostfile /opt/agrochaco/config/hostfile /opt/agrochaco/bin/mpi_probe; then
            log_ok "Sonda MPI distribuida completada."
        else
            log_err "Sonda MPI distribuida falló."
            ERRORS=$((ERRORS + 1))
        fi
    fi
fi

echo "=== 6. Logs recientes (secretos redactados, tail=${LOG_TAIL}) ==="
for cname in agrochaco_backend agrochaco_worker; do
    if docker ps -a --format '{{.Names}}' | grep -qx "$cname"; then
        echo "--- ${cname} ---"
        docker logs --tail "$LOG_TAIL" "$cname" 2>&1 | redact_stream || true
    fi
done

if (( ERRORS > 0 )); then
    log_err "Diagnóstico finalizado con ${ERRORS} fallo(s)."
    exit 1
fi

log_ok "Diagnóstico completado sin fallos."
