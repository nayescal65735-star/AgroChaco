#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

for node in "${NODES[@]}"; do
    actual="$(master_exec "ssh '$node' hostname")"
    if [[ "$actual" != "$node" ]]; then
        echo "[ssh] ERROR: esperado $node, obtenido $actual" >&2
        exit 1
    fi
    echo "[ssh] master -> $node OK"
done

actual="$(node_exec "$WORKER1" "ssh '$WORKER2' hostname")"
if [[ "$actual" != "$WORKER2" ]]; then
    echo "[ssh] ERROR: worker1 -> worker2 obtuvo $actual" >&2
    exit 1
fi
echo "[ssh] worker1 -> $WORKER2 OK"
