#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

contenido_hostfile="$(master_exec "cat \"$HOSTFILE\"")"

declare -A slots_por_nodo
while read -r nodo valor || [[ -n "${nodo:-}" ]]; do
    [[ -z "${nodo:-}" || "$nodo" == \#* ]] && continue
    if [[ ! "$valor" =~ ^slots=[1-9][0-9]*$ ]]; then
        echo "[placement] hostfile inválido: $nodo $valor" >&2
        exit 1
    fi
    slots="${valor#slots=}"
    if awk -v slots="$slots" -v cpu="$CPUS_PER_NODE" 'BEGIN { exit !(slots > cpu) }'; then
        echo "[placement] $nodo declara $slots slots pero su cuota es $CPUS_PER_NODE CPU" >&2
        exit 1
    fi
    slots_por_nodo["$nodo"]="$slots"
done <<< "$contenido_hostfile"

salida="$(master_exec "mpirun -np $NP --hostfile $HOSTFILE /opt/agrochaco/bin/mpi_probe")"
printf '%s\n' "$salida"

cantidad="$(grep -c '^rank=' <<<"$salida" || true)"
if [[ "$cantidad" -ne "$NP" ]]; then
    echo "[placement] ERROR: se esperaban $NP ranks, se obtuvieron $cantidad" >&2
    exit 1
fi

restante="$NP"
for nodo in "${NODES[@]}"; do
    [[ -n "${slots_por_nodo[$nodo]:-}" ]] || continue
    capacidad="${slots_por_nodo[$nodo]}"
    (( capacidad > 0 )) || continue
    asignados=$(( restante < capacidad ? restante : capacidad ))
    if (( asignados <= 0 )); then
        break
    fi
    actual="$(grep -c "host=$nodo\$" <<<"$salida" || true)"
    if [[ "$actual" -ne "$asignados" ]]; then
        echo "[placement] ERROR: $nodo tiene $actual ranks, se esperaban $asignados" >&2
        exit 1
    fi
    echo "[placement] $nodo: $actual rank(s)"
    restante=$((restante - asignados))
done

if (( restante != 0 )); then
    echo "[placement] ERROR: quedaron $restante ranks sin nodo declarado" >&2
    exit 1
fi

echo "[placement] $NP ranks verificados sin sobresuscripción"
