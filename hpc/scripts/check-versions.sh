#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

referencia=""

for node in "${NODES[@]}"; do
    salida="$(node_exec "$node" 'gcc --version 2>&1 | head -1; g++ --version 2>&1 | head -1; cmake --version 2>&1 | head -1; mpirun --version 2>&1 | head -1')"
    echo "[versiones] $node"
    printf '%s\n' "$salida"
    mpirun_version="$(printf '%s\n' "$salida" | grep -F 'mpirun' | head -1 || true)"
    if [[ -z "$mpirun_version" ]]; then
        echo "[versiones] ERROR: mpirun no disponible en $node" >&2
        exit 1
    fi
    if [[ -z "$referencia" ]]; then
        referencia="$mpirun_version"
    elif [[ "$mpirun_version" != "$referencia" ]]; then
        echo "[versiones] ERROR: OpenMPI divergente en $node" >&2
        exit 1
    fi
done

echo "[versiones] OpenMPI homogéneo en los tres nodos"
