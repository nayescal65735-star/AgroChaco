#!/usr/bin/env bash
set -euo pipefail

DEPLOY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${DEPLOY_DIR}/../.." && pwd)"
MAIN_COMPOSE_FILE="${PROJECT_ROOT}/docker-compose.yml"
BRIDGE_COMPOSE_FILE="${PROJECT_ROOT}/docker-compose.hpc-bridge.yml"
HPC_COMPOSE_FILE="${PROJECT_ROOT}/hpc/docker-compose.hpc.yml"
DEFAULT_ENV_FILE="${PROJECT_ROOT}/.env"
HPC_ENV_FILE="${PROJECT_ROOT}/hpc/.env"

MAIN_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-agrochaco}"
HPC_PROJECT_NAME="${HPC_PROJECT_NAME:-agrochaco-hpc}"

log_info()  { printf '[INFO] %s\n' "$*"; }
log_ok()    { printf '[OK]   %s\n' "$*"; }
log_warn()  { printf '[WARN] %s\n' "$*" >&2; }
log_err()   { printf '[ERR]  %s\n' "$*" >&2; }

# Carga variables de un archivo .env sin ejecutar código shell ni mostrar valores.
load_env_file() {
    local env_path="${1:-$DEFAULT_ENV_FILE}"
    [[ -f "$env_path" ]] || return 1
    local line key val
    while IFS= read -r line || [[ -n "$line" ]]; do
        line="${line%$'\r'}"
        [[ -z "${line//[[:space:]]/}" || "$line" =~ ^[[:space:]]*# ]] && continue
        [[ "$line" == *=* ]] || continue
        key="${line%%=*}"
        val="${line#*=}"
        key="${key//[[:space:]]/}"
        [[ "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || continue
        if [[ ${#val} -ge 2 ]]; then
            if [[ ( "$val" == \"*\" && "$val" == *\" ) || ( "$val" == \'*\' && "$val" == *\' ) ]]; then
                val="${val:1:${#val}-2}"
            fi
        fi
        export "${key}=${val}"
    done < "$env_path"
}

compose_main() {
    local env_opt=()
    [[ -f "$DEFAULT_ENV_FILE" ]] && env_opt=(--env-file "$DEFAULT_ENV_FILE")
    docker compose -p "$MAIN_PROJECT_NAME" "${env_opt[@]}" -f "$MAIN_COMPOSE_FILE" "$@"
}

compose_bridge() {
    local env_opt=()
    [[ -f "$DEFAULT_ENV_FILE" ]] && env_opt=(--env-file "$DEFAULT_ENV_FILE")
    docker compose -p "$MAIN_PROJECT_NAME" "${env_opt[@]}" -f "$MAIN_COMPOSE_FILE" -f "$BRIDGE_COMPOSE_FILE" "$@"
}

compose_hpc() {
    local env_opt=()
    [[ -f "$HPC_ENV_FILE" ]] && env_opt=(--env-file "$HPC_ENV_FILE")
    docker compose -p "$HPC_PROJECT_NAME" "${env_opt[@]}" -f "$HPC_COMPOSE_FILE" "$@"
}

is_placeholder_value() {
    local val="${1:-}"
    local lower
    lower="$(printf '%s' "$val" | tr '[:upper:]' '[:lower:]')"
    case "$lower" in
        ""|*"cambiar"*|*"changeme"*|*"example"*|*"ejemplo"*|*"placeholder"*|*"agrochaco_dev"*|*"secret"*|*"password"*|*"123456"*)
            return 0 ;;
    esac
    return 1
}

# Valida configuración de PostgreSQL, JWT y usuario semilla sin imprimir secretos.
validate_env_vars() {
    local mode="${1:-cluster}"
    local errors=0

    local pg_db="${POSTGRES_DB:-}"
    local pg_user="${POSTGRES_USER:-}"
    local pg_pass="${POSTGRES_PASSWORD:-}"
    local pg_port="${POSTGRES_PORT:-5432}"
    local be_port="${BACKEND_PORT:-8001}"
    local fe_port="${FRONTEND_PORT:-5174}"
    local jwt_secret="${JWT_SECRET_KEY:-}"
    local jwt_alg="${JWT_ALGORITHM:-HS256}"
    local jwt_exp="${JWT_EXPIRE_MINUTES:-480}"
    local seed_email="${AUTH_SEED_EMAIL:-}"
    local seed_pass="${AUTH_SEED_PASSWORD:-}"
    local seed_name="${AUTH_SEED_NAME:-}"
    local mpi_exec="${AGROCHACO_MPI_EXECUTION:-}"
    local cors="${CORS_ALLOW_ORIGINS:-http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174}"

    if [[ -z "$pg_db" || -z "$pg_user" ]]; then
        log_err "Faltan POSTGRES_DB o POSTGRES_USER."
        errors=$((errors + 1))
    fi

    if [[ -z "$pg_pass" ]]; then
        log_err "Falta POSTGRES_PASSWORD."
        errors=$((errors + 1))
    elif is_placeholder_value "$pg_pass" || [[ ${#pg_pass} -lt 8 ]]; then
        log_err "POSTGRES_PASSWORD es débil (< 8 caracteres) o conserva un valor de ejemplo."
        errors=$((errors + 1))
    elif [[ "$pg_pass" =~ [@:/\?#%\ ] ]]; then
        log_err "POSTGRES_PASSWORD contiene caracteres reservados de URL (@, :, /, ?, #, %, espacio) incompatibles con interpolación directa en DATABASE_URL."
        errors=$((errors + 1))
    else
        log_ok "POSTGRES_PASSWORD configurado (longitud ${#pg_pass}, sin valor de ejemplo)."
    fi

    for port_name in POSTGRES_PORT:$pg_port BACKEND_PORT:$be_port FRONTEND_PORT:$fe_port; do
        local pname="${port_name%%:*}" pval="${port_name##*:}"
        if [[ ! "$pval" =~ ^[0-9]+$ ]] || (( pval < 1 || pval > 65535 )); then
            log_err "$pname inválido: $pval"
            errors=$((errors + 1))
        fi
    done

    if [[ -z "$jwt_secret" ]]; then
        log_err "Falta JWT_SECRET_KEY."
        errors=$((errors + 1))
    elif is_placeholder_value "$jwt_secret"; then
        log_err "JWT_SECRET_KEY conserva un valor de ejemplo/inseguro."
        errors=$((errors + 1))
    elif [[ ${#jwt_secret} -lt 32 ]]; then
        log_err "JWT_SECRET_KEY tiene longitud ${#jwt_secret}; se requieren al menos 32 caracteres."
        errors=$((errors + 1))
    else
        log_ok "JWT_SECRET_KEY válido (longitud ${#jwt_secret} >= 32)."
    fi

    local jwt_alg_upper
    jwt_alg_upper="$(printf '%s' "$jwt_alg" | tr '[:lower:]' '[:upper:]')"
    case "$jwt_alg_upper" in
        HS256|HS384|HS512)
            log_ok "JWT_ALGORITHM=${jwt_alg_upper}" ;;
        *)
            log_err "JWT_ALGORITHM no permitido: '${jwt_alg}' (permitidos: HS256, HS384, HS512)."
            errors=$((errors + 1)) ;;
    esac

    if [[ ! "$jwt_exp" =~ ^[1-9][0-9]*$ ]]; then
        log_err "JWT_EXPIRE_MINUTES debe ser un entero positivo (actual: '${jwt_exp}')."
        errors=$((errors + 1))
    else
        log_ok "JWT_EXPIRE_MINUTES=${jwt_exp}"
    fi

    if [[ -z "$seed_email" || ! "$seed_email" =~ ^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$ ]]; then
        log_err "AUTH_SEED_EMAIL ausente o con formato inválido."
        errors=$((errors + 1))
    else
        log_ok "AUTH_SEED_EMAIL configurado (${seed_email})."
    fi

    if [[ -z "$seed_pass" ]]; then
        log_err "Falta AUTH_SEED_PASSWORD."
        errors=$((errors + 1))
    elif is_placeholder_value "$seed_pass" || [[ ${#seed_pass} -lt 8 ]]; then
        log_err "AUTH_SEED_PASSWORD es débil (< 8 caracteres) o conserva un valor de ejemplo."
        errors=$((errors + 1))
    else
        log_ok "AUTH_SEED_PASSWORD configurado (longitud ${#seed_pass} >= 8)."
    fi

    if [[ -z "${seed_name//[[:space:]]/}" ]]; then
        log_err "Falta AUTH_SEED_NAME."
        errors=$((errors + 1))
    else
        log_ok "AUTH_SEED_NAME configurado."
    fi

    if [[ "$mode" == "cluster" && "$mpi_exec" == "local" ]]; then
        log_err "Conflicto de configuración: AGROCHACO_MPI_EXECUTION=local en .env anula el modo cluster de docker-compose.hpc-bridge.yml."
        errors=$((errors + 1))
    elif [[ "$mode" == "local" && "$mpi_exec" == "cluster" ]]; then
        log_err "Conflicto de configuración: AGROCHACO_MPI_EXECUTION=cluster requiere iniciar con docker-compose.hpc-bridge.yml y el clúster HPC."
        errors=$((errors + 1))
    fi

    if [[ "$cors" != *"localhost:${fe_port}"* && "$cors" != *"127.0.0.1:${fe_port}"* ]]; then
        log_warn "CORS_ALLOW_ORIGINS no incluye http://localhost:${fe_port} (verifique acceso del navegador)."
    fi

    return "$errors"
}

check_port_free_or_owned() {
    local port="$1"
    local expected_container="$2"
    local listeners=""
    if command -v ss >/dev/null 2>&1; then
        listeners="$(ss -ltnH "sport = :$port" 2>/dev/null || true)"
    elif command -v lsof >/dev/null 2>&1; then
        listeners="$(lsof -iTCP:"$port" -sTCP:LISTEN -nP 2>/dev/null || true)"
    fi
    if [[ -z "$listeners" ]]; then
        log_ok "Puerto TCP ${port} libre."
        return 0
    fi
    local docker_owner
    docker_owner="$(docker ps --filter "publish=${port}" --format '{{.Names}}' | head -n 1 || true)"
    if [[ -n "$docker_owner" ]]; then
        local owner_wd
        owner_wd="$(docker inspect "$docker_owner" --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' 2>/dev/null || true)"
        if [[ "$docker_owner" == "$expected_container" && "$owner_wd" == "$PROJECT_ROOT" ]]; then
            log_ok "Puerto TCP ${port} en uso por contenedor propio (${docker_owner})."
            return 0
        fi
        log_err "Puerto TCP ${port} ocupado por contenedor '${docker_owner}' (working_dir=${owner_wd:-desconocido})."
        return 1
    fi
    log_err "Puerto TCP ${port} ocupado por otro proceso del host."
    return 1
}

redact_stream() {
    sed -E \
        -e 's/(Authorization:[[:space:]]*Bearer[[:space:]]+)[^[:space:]]+/\1[REDACTED]/Ig' \
        -e 's/(postgresql(\+psycopg)?:\/\/[^:]+:)[^@]+(@)/\1[REDACTED]\3/Ig' \
        -e 's/((JWT_SECRET_KEY|POSTGRES_PASSWORD|AUTH_SEED_PASSWORD|PASSWORD|SECRET|TOKEN)[[:space:]]*[:=][[:space:]]*)[^[:space:],;]+/\1[REDACTED]/Ig'
}
