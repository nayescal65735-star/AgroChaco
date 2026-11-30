#!/usr/bin/env bash
set -euo pipefail

JOB="${1:-}"
if [[ ! "$JOB" =~ ^agrochaco_hpc_[A-Za-z0-9_-]{1,64}$ ]]; then
    echo "[remote-cancel] identificador de trabajo inválido" >&2
    exit 2
fi

PATTERN="[a]grochaco_hpc_${JOB#agrochaco_hpc_}"
pkill -TERM -f "$PATTERN" || true
sleep 1
pkill -KILL -f "$PATTERN" || true
