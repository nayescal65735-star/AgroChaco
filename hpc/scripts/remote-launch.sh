#!/usr/bin/env bash
set -euo pipefail

# Configuracion interna del contenedor HPC.
# No depender de funciones Docker destinadas al host.
CPUS_PER_NODE="${HPC_CPUS_PER_NODE:-2}"

if [[ ! "$CPUS_PER_NODE" =~ ^[1-9][0-9]*$ ]]; then
    echo "[remote-launch] cuota CPU por nodo invalida" >&2
    exit 2
fi

JOB="${1:-}"
NP="${2:-}"
HOSTFILE="${3:-}"
ENGINE="${4:-}"
CONFIG="${5:-}"
OUTPUT="${6:-}"
THREADS="${7:-1}"

if [[ ! "$JOB" =~ ^agrochaco_hpc_[A-Za-z0-9_-]{1,64}$ ]]; then
    echo "[remote-launch] identificador de trabajo inválido" >&2
    exit 2
fi
if [[ ! "$NP" =~ ^[1-9][0-9]*$ ]]; then
    echo "[remote-launch] número de procesos inválido" >&2
    exit 2
fi
if [[ ! "$HOSTFILE" == /opt/agrochaco/results/* ]]; then
    echo "[remote-launch] hostfile fuera del volumen permitido" >&2
    exit 2
fi
if [[ ! "$ENGINE" =~ ^/opt/agrochaco/motor/bin/agrochaco_(mpi|hibrido)$ ]]; then
    echo "[remote-launch] ejecutable no permitido" >&2
    exit 2
fi
if [[ ! "$CONFIG" == /opt/agrochaco/results/* ]] || [[ ! "$OUTPUT" == /opt/agrochaco/results/* ]]; then
    echo "[remote-launch] rutas de configuración/salida fuera del volumen permitido" >&2
    exit 2
fi
if [[ ! "$THREADS" =~ ^[1-9][0-9]*$ ]]; then
    echo "[remote-launch] número de hilos inválido" >&2
    exit 2
fi

awk -v hostfile="$HOSTFILE" -v np="$NP" -v threads="$THREADS" -v cpu="$CPUS_PER_NODE" '
    /^[[:space:]]*($|#)/ { next }
    {
        valor = ""
        for (i = 1; i <= NF; i++) {
            if ($i ~ /^slots=[1-9][0-9]*$/) {
                split($i, partes, "=")
                valor = partes[2]
            }
        }
        if (valor == "") { exit 2 }
        if (valor > cpu || valor * threads > cpu) { exit 3 }
        total_slots += valor
        total_cpu += cpu
    }
    END {
        if (total_slots < np || total_cpu < np * threads) { exit 4 }
    }
' "$HOSTFILE" || {
    estado=$?
    if [[ "$estado" -eq 3 ]]; then
        echo "[remote-launch] los slots superan la cuota CPU por nodo" >&2
    else
        echo "[remote-launch] recursos insuficientes para $NP procesos x $THREADS hilos" >&2
    fi
    exit 2
}

argumentos=(--config "$CONFIG" --output "$OUTPUT")
if [[ "$ENGINE" == */agrochaco_hibrido ]]; then
    argumentos+=(--threads "$THREADS")
fi

export OMP_NUM_THREADS="$THREADS"
export AGROCHACO_HPC_JOB_TOKEN="$JOB"

exec mpirun --bind-to none -np "$NP" --hostfile "$HOSTFILE" \
    -x OMP_NUM_THREADS \
    -x AGROCHACO_HPC_JOB_TOKEN \
    "$ENGINE" "${argumentos[@]}"
