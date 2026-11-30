#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

validar_slots() {
    if [[ ! "$1" =~ ^[1-9][0-9]*$ ]]; then
        echo "[hostfile] slots debe ser un entero positivo: $1" >&2
        exit 1
    fi
}

MASTER_SLOTS="${HPC_MASTER_SLOTS:-1}"
WORKER1_SLOTS="${HPC_WORKER1_SLOTS:-1}"
WORKER2_SLOTS="${HPC_WORKER2_SLOTS:-1}"

validar_slots "$MASTER_SLOTS"
validar_slots "$WORKER1_SLOTS"
validar_slots "$WORKER2_SLOTS"

temporal="$(mktemp "$HPC_DIR/config/.hostfile.XXXXXX")"
printf 'agrochaco-master slots=%s\nagrochaco-worker1 slots=%s\nagrochaco-worker2 slots=%s\n' \
    "$MASTER_SLOTS" "$WORKER1_SLOTS" "$WORKER2_SLOTS" > "$temporal"
mv "$temporal" "$HPC_DIR/config/hostfile"

echo "[hostfile] $HPC_DIR/config/hostfile actualizado"
cat "$HPC_DIR/config/hostfile"
