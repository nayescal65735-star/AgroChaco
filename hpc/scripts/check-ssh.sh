#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

for origen in "${NODES[@]}"; do
    for destino in "${NODES[@]}"; do
        actual="$(node_exec "$origen" "ssh '$destino' hostname")"
        if [[ "$actual" != "$destino" ]]; then
            echo "[ssh] ERROR: $origen -> $destino esperaba $destino, obtenido $actual" >&2
            exit 1
        fi
        echo "[ssh] $origen -> $destino OK"
    done
done

echo "[ssh] Las 9 combinaciones entre nodos autentican por clave pública"
