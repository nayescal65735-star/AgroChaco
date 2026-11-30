#!/usr/bin/env bash
set -euo pipefail

export AGROCHACO_HPC_NODE="${AGROCHACO_HPC_NODE:-$(hostname)}"

/usr/local/bin/hpc-provision-ssh

/usr/sbin/sshd

exec su -s /bin/bash -c 'exec tail -f /dev/null' "${HPC_USER:-hpcuser}"
