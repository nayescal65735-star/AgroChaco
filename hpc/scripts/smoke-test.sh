#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

SMOKE_NP="${HPC_SMOKE_NP:-2}"
salida="$(master_exec "mpirun -np $SMOKE_NP --hostfile $HOSTFILE /opt/agrochaco/bin/mpi_probe")"
printf '%s\n' "$salida"

cantidad="$(grep -c '^rank=' <<<"$salida" || true)"
if [[ "$cantidad" -ne "$SMOKE_NP" ]]; then
    echo "[smoke] ERROR: se esperaban $SMOKE_NP ranks, se obtuvieron $cantidad" >&2
    exit 1
fi

for ((rank = 0; rank < SMOKE_NP; rank++)); do
    if ! grep -q "^rank=$rank " <<<"$salida"; then
        echo "[smoke] ERROR: falta el rank $rank" >&2
        exit 1
    fi
done

echo "[smoke] MPI OK con $SMOKE_NP ranks"
