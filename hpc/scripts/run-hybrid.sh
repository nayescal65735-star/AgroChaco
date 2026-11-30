#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

if [[ $# -gt 0 ]]; then
    CONFIG_PATH="$1"
fi
OUTPUT_PATH="${HPC_OUTPUT:-$RESULTS_DIR/hibrido.json}"

comando="export OMP_NUM_THREADS=$THREADS; mpirun --bind-to none -np $NP --hostfile $HOSTFILE $ENGINE_DIR/agrochaco_hibrido --config $CONFIG_PATH --threads $THREADS --output $OUTPUT_PATH"
echo "[hibrido] $comando"
master_exec "$comando"
