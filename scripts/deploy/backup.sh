#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/common.sh"

CONTAINER_NAME="${POSTGRES_CONTAINER_NAME:-agrochaco_db}"
BACKUP_DIR="${PROJECT_ROOT}/backups"
WITH_RESULTS=false
ENV_PATH="$DEFAULT_ENV_FILE"

usage() {
    cat <<'EOF'
Uso: backup.sh [--container NOMBRE] [--output-dir DIR] [--env-file RUTA] [--with-results]

Genera un respaldo PostgreSQL en formato custom (-Fc), lo verifica con
pg_restore -l y conserva respaldos previos sin exponer credenciales.
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --container) CONTAINER_NAME="${2:-}"; shift 2 ;;
        --output-dir) BACKUP_DIR="${2:-}"; shift 2 ;;
        --env-file) ENV_PATH="${2:-}"; shift 2 ;;
        --with-results) WITH_RESULTS=true; shift ;;
        -h|--help) usage; exit 0 ;;
        *) log_err "Argumento no reconocido: $1"; usage >&2; exit 2 ;;
    esac
done

[[ -f "$ENV_PATH" ]] && load_env_file "$ENV_PATH"

DB_NAME="${POSTGRES_DB:-agrochaco}"
DB_USER="${POSTGRES_USER:-agrochaco_user}"

if ! docker ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
    log_err "El contenedor PostgreSQL '${CONTAINER_NAME}' no está activo."
    exit 1
fi

mkdir -p "$BACKUP_DIR"
TS="$(date +'%Y%m%d_%H%M%S')"
DUMP_FILE="${BACKUP_DIR}/agrochaco_${DB_NAME}_${TS}.dump"
TMP_FILE="${DUMP_FILE}.tmp"

log_info "Respaldando base '${DB_NAME}' desde contenedor '${CONTAINER_NAME}' (formato custom)..."
trap 'rm -f "$TMP_FILE"' EXIT

if ! docker exec "$CONTAINER_NAME" pg_dump -U "$DB_USER" -d "$DB_NAME" -Fc > "$TMP_FILE"; then
    log_err "Falló pg_dump sobre '${DB_NAME}'."
    exit 1
fi

if [[ ! -s "$TMP_FILE" ]]; then
    log_err "El archivo de respaldo generado está vacío."
    exit 1
fi

if ! docker exec -i "$CONTAINER_NAME" pg_restore -l < "$TMP_FILE" >/dev/null; then
    log_err "La verificación con 'pg_restore -l' falló."
    exit 1
fi

mv "$TMP_FILE" "$DUMP_FILE"
trap - EXIT

ENTRY_COUNT="$(docker exec -i "$CONTAINER_NAME" pg_restore -l < "$DUMP_FILE" | grep -vcE '^[[:space:]]*(;|$)' || true)"
FILE_SIZE="$(du -h "$DUMP_FILE" | cut -f1)"
log_ok "Respaldo PostgreSQL verificado: ${DUMP_FILE} (${FILE_SIZE}, ${ENTRY_COUNT} objetos)."

if [[ "$WITH_RESULTS" == true ]]; then
    for vol_pair in "${MAIN_PROJECT_NAME}_results_data:results_simulations" "agrochaco_hpc_results_data:results_hpc"; do
        vol="${vol_pair%%:*}"
        label="${vol_pair##*:}"
        if docker volume inspect "$vol" >/dev/null 2>&1; then
            archive="${BACKUP_DIR}/${label}_${TS}.tar.gz"
            log_info "Respaldando volumen '${vol}' en '${archive}'..."
            docker run --rm -v "${vol}:/source:ro" -v "${BACKUP_DIR}:/backup" alpine:3.20 \
                tar -czf "/backup/$(basename "$archive")" -C /source .
            log_ok "Archivo de resultados generado: ${archive}"
        else
            log_info "Volumen '${vol}' no existe; se omite."
        fi
    done
fi
