#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

for node in "${NODES[@]}"; do
    echo "[dns] $node -> $(docker exec "$node" hostname)"
    for target in "${NODES[@]}"; do
        if ! docker exec "$node" getent hosts "$target" >/dev/null; then
            echo "[dns] ERROR: $node no resuelve $target" >&2
            exit 1
        fi
    done
done

echo "[dns] Resolución interna verificada en los tres nodos"
