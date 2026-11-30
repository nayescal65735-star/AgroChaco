#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HPC_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
COMPOSE_FILE="$HPC_DIR/docker-compose.hpc.yml"
PROJECT_NAME="${HPC_PROJECT_NAME:-agrochaco-hpc}"
MASTER="${HPC_MASTER_CONTAINER:-agrochaco-master}"
WORKER1="${HPC_WORKER1_CONTAINER:-agrochaco-worker1}"
WORKER2="${HPC_WORKER2_CONTAINER:-agrochaco-worker2}"
NODES=("$MASTER" "$WORKER1" "$WORKER2")
HOSTFILE="${HPC_HOSTFILE:-/opt/agrochaco/config/hostfile}"
ENGINE_DIR="${HPC_ENGINE_DIR:-/opt/agrochaco/motor/bin}"
CONFIG_PATH="${HPC_CONFIG:-/opt/agrochaco/motor/config/simulacion_yacuiba.json}"
NP="${HPC_NP:-3}"
THREADS="${HPC_THREADS:-2}"
CPUS_PER_NODE="${HPC_CPUS_PER_NODE:-2}"
RESULTS_DIR="${HPC_RESULTS_DIR:-/opt/agrochaco/results}"

compose() {
    docker compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE" "$@"
}

node_exec() {
    local node="$1"
    local command="$2"
    docker exec -u hpcuser -e HOME=/home/hpcuser "$node" /bin/bash -lc "$command"
}

master_exec() {
    node_exec "$MASTER" "$1"
}
