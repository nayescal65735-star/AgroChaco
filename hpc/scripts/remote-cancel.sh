#!/usr/bin/env bash
set -euo pipefail

JOB="${1:-}"

if [[ ! "$JOB" =~ ^agrochaco_hpc_[A-Za-z0-9_-]{1,64}$ ]]; then
    echo "[remote-cancel] identificador invalido" >&2
    exit 2
fi

exec python3 - "$JOB" <<'PY'
import os
import sys
import time
import signal
import select
from pathlib import Path

job = sys.argv[1]
token = b"AGROCHACO_HPC_JOB_TOKEN=" + job.encode()
uid = os.getuid()

if uid == 0:
    sys.exit("[remote-cancel] no ejecutar como root")

def localizar():
    encontrados = []

    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue

        pid = int(proc.name)

        if pid in (1, os.getpid(), os.getppid()):
            continue

        fd = None

        try:
            if proc.stat().st_uid != uid:
                continue

            fd = os.pidfd_open(pid)

            entorno = (proc / "environ").read_bytes()

            if token in entorno.split(b"\0"):
                encontrados.append((pid, fd))
                fd = None

        except (ProcessLookupError, FileNotFoundError, PermissionError):
            continue

        finally:
            if fd is not None:
                os.close(fd)

    return encontrados

def enviar(procesos, sig):
    for pid, fd in procesos:
        try:
            signal.pidfd_send_signal(fd, sig)
            print(f"[remote-cancel] {sig.name} PID={pid}")
        except ProcessLookupError:
            pass

def activos(procesos):
    pendientes = []

    for pid, fd in procesos:
        poller = select.poll()
        poller.register(fd, select.POLLIN)

        if not poller.poll(0):
            pendientes.append((pid, fd))

    return pendientes

procesos = localizar()

try:
    enviar(procesos, signal.SIGTERM)
    time.sleep(1)

    pendientes = activos(procesos)
    enviar(pendientes, signal.SIGKILL)

    limite = time.monotonic() + 3

    while activos(procesos) and time.monotonic() < limite:
        time.sleep(0.1)

    if activos(procesos):
        sys.exit("[remote-cancel] quedan procesos activos")

finally:
    for _, fd in procesos:
        os.close(fd)

restantes = localizar()

try:
    if restantes:
        sys.exit("[remote-cancel] quedan procesos del trabajo")
finally:
    for _, fd in restantes:
        os.close(fd)

print("[remote-cancel] cancelacion verificada")
PY
