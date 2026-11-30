#!/usr/bin/env bash
set -euo pipefail

ROLE="${HPC_ROLE:-worker}"
HPC_USER_NAME="${HPC_USER:-hpcuser}"
HPC_HOME_DIR="${HPC_HOME:-/home/hpcuser}"
PRIVATE_DIR=/opt/hpc/private
PUBLIC_DIR=/opt/hpc/public
SSH_DIR="$HPC_HOME_DIR/.ssh"

HOSTKEY_DIR="${AGROCHACO_HPC_HOST_KEYS:-/opt/hpc/hostkeys}"
HOSTS_LIST="${AGROCHACO_HPC_HOSTS:-agrochaco-master,agrochaco-worker1,agrochaco-worker2}"

wait_for_public_key() {
    local attempts=0
    while [[ ! -s "$PUBLIC_DIR/id_ed25519.pub" || ! -s "$PUBLIC_DIR/known_hosts" ]]; do
        attempts=$((attempts + 1))
        if (( attempts >= 60 )); then
            echo "[hpc-entrypoint] La provisión SSH no está disponible en $PUBLIC_DIR" >&2
            return 1
        fi
        sleep 1
    done
}

instalar_hostkeys() {
    mkdir -p "$HOSTKEY_DIR"
    if [[ ! -s "$HOSTKEY_DIR/ssh_host_ed25519_key" ]]; then
        ssh-keygen -q -t ed25519 -N '' -C 'agrochaco-hpc-host' -f "$HOSTKEY_DIR/ssh_host_ed25519_key"
    fi
    rm -f /etc/ssh/ssh_host_*
    cp "$HOSTKEY_DIR/ssh_host_ed25519_key" /etc/ssh/ssh_host_ed25519_key
    cp "$HOSTKEY_DIR/ssh_host_ed25519_key.pub" /etc/ssh/ssh_host_ed25519_key.pub
    chmod 600 /etc/ssh/ssh_host_ed25519_key
    chmod 644 /etc/ssh/ssh_host_ed25519_key.pub
    if [[ "$ROLE" == "master" ]]; then
        local clave
        local nodo
        clave="$(cut -d' ' -f1,2 "$HOSTKEY_DIR/ssh_host_ed25519_key.pub")"
        : > "$PUBLIC_DIR/known_hosts"
        IFS=',' read -ra nodos <<<"$HOSTS_LIST"
        for nodo in "${nodos[@]}"; do
            printf '%s %s\n' "$nodo" "$clave"
        done >> "$PUBLIC_DIR/known_hosts"
        chmod 644 "$PUBLIC_DIR/known_hosts"
    fi
}

rm -f /etc/ssh/ssh_host_*
mkdir -p /run/sshd "$SSH_DIR" "$PUBLIC_DIR"
instalar_hostkeys

if [[ "$ROLE" == "master" ]]; then
    mkdir -p "$PRIVATE_DIR" "$PUBLIC_DIR"
    if [[ ! -s "$PRIVATE_DIR/id_ed25519" ]]; then
        ssh-keygen -q -t ed25519 -N '' -C 'agrochaco-hpc' -f "$PRIVATE_DIR/id_ed25519"
    fi
    cp "$PRIVATE_DIR/id_ed25519.pub" "$PUBLIC_DIR/id_ed25519.pub"
    chmod 644 "$PUBLIC_DIR/id_ed25519.pub"
    cp "$PRIVATE_DIR/id_ed25519" "$SSH_DIR/id_ed25519"
    cp "$PRIVATE_DIR/id_ed25519.pub" "$SSH_DIR/id_ed25519.pub"
    cp "$PRIVATE_DIR/id_ed25519.pub" "$SSH_DIR/authorized_keys"
    chmod 600 "$SSH_DIR/id_ed25519"
else
    wait_for_public_key
    cp "$PUBLIC_DIR/id_ed25519.pub" "$SSH_DIR/authorized_keys"
fi

cp "$PUBLIC_DIR/known_hosts" "$SSH_DIR/known_hosts"
cp /etc/agrochaco/ssh_config "$SSH_DIR/config"
chmod 600 "$SSH_DIR/authorized_keys" "$SSH_DIR/config" "$SSH_DIR/known_hosts"
chown -R "$HPC_USER_NAME:$HPC_USER_NAME" "$SSH_DIR"

/usr/sbin/sshd

exec su -s /bin/bash -c 'exec tail -f /dev/null' "$HPC_USER_NAME"
