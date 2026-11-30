#!/usr/bin/env bash
set -euo pipefail

NODE="${AGROCHACO_HPC_NODE:-$(hostname)}"
NODES_LIST="${AGROCHACO_HPC_NODES:-agrochaco-master,agrochaco-worker1,agrochaco-worker2}"
USER_NAME="${AGROCHACO_HPC_USER:-hpcuser}"
HOME_DIR="${AGROCHACO_HPC_HOME:-/home/hpcuser}"
PRIVATE_DIR="${AGROCHACO_HPC_PRIVATE_DIR:-/opt/hpc/private}"
HOSTKEY_DIR="${AGROCHACO_HPC_HOSTKEY_DIR:-/opt/hpc/hostkeys}"
PUBLIC_DIR="${AGROCHACO_HPC_PUBLIC_DIR:-/opt/hpc/public}"
SSHD_DIR="${AGROCHACO_HPC_SSHD_DIR:-/etc/ssh}"
CLIENT_CONFIG="${AGROCHACO_HPC_CLIENT_CONFIG:-/etc/agrochaco/ssh_config}"
ESPERA_SEGUNDOS="${AGROCHACO_HPC_PROVISION_WAIT:-90}"

IFS=',' read -ra NODOS <<<"$NODES_LIST"

validar_nodo() {
    local candidato="$1"
    local conocido
    [[ "$candidato" =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]{0,63}$ ]] || return 1
    for conocido in "${NODOS[@]}"; do
        [[ "$candidato" == "$conocido" ]] && return 0
    done
    return 1
}

if [[ "$USER_NAME" == "root" ]]; then
    echo "[provision-ssh] El acceso SSH como root está prohibido" >&2
    exit 2
fi
if ! validar_nodo "$NODE"; then
    echo "[provision-ssh] Nombre de nodo no permitido: $NODE" >&2
    exit 2
fi
if [[ ${#NODOS[@]} -eq 0 ]]; then
    echo "[provision-ssh] La lista de nodos está vacía" >&2
    exit 2
fi

SSH_DIR="$HOME_DIR/.ssh"
USERS_DIR="$PUBLIC_DIR/users"
HOSTS_DIR="$PUBLIC_DIR/hosts"

mkdir -p "$PRIVATE_DIR" "$HOSTKEY_DIR" "$PUBLIC_DIR" "$USERS_DIR" "$HOSTS_DIR" "$SSH_DIR" "$SSHD_DIR"
chmod 755 "$PUBLIC_DIR" "$USERS_DIR" "$HOSTS_DIR"

generar_clave() {
    local destino="$1"
    local comentario="$2"
    local temporal="${destino}.tmp.$$"

    if [[ ! -s "$destino" ]]; then
        rm -f "$temporal" "${temporal}.pub"
        ssh-keygen -q -t ed25519 -N '' -C "$comentario" -f "$temporal"
        mv "$temporal" "$destino"
        mv "${temporal}.pub" "${destino}.pub"
    elif [[ ! -s "${destino}.pub" ]] || ! ssh-keygen -y -f "$destino" >/dev/null 2>&1; then
        ssh-keygen -y -f "$destino" > "${destino}.pub"
    fi

    chmod 600 "$destino"
    chmod 644 "${destino}.pub"
}

publicar() {
    local origen="$1"
    local destino="$2"
    local temporal="${destino}.tmp.$$"
    cp "$origen" "$temporal"
    chmod 644 "$temporal"
    mv "$temporal" "$destino"
}

exec 9>"$PRIVATE_DIR/.provision-user-key.lock"
flock 9
generar_clave "$PRIVATE_DIR/id_ed25519" "agrochaco-user-$NODE"

# Permitir al usuario HPC y al worker autorizado (UID 10001)
# utilizar la clave privada sin ampliar sus permisos.
if id "$USER_NAME" >/dev/null 2>&1; then
    chown "$(id -u "$USER_NAME"):$(id -g "$USER_NAME")" "$PRIVATE_DIR/id_ed25519"
fi
chmod 600 "$PRIVATE_DIR/id_ed25519"

flock -u 9

exec 8>"$HOSTKEY_DIR/.provision-host-key.lock"
flock 8
generar_clave "$HOSTKEY_DIR/ssh_host_ed25519_key" "agrochaco-host-$NODE"
flock -u 8

publicar "$PRIVATE_DIR/id_ed25519.pub" "$USERS_DIR/$NODE.pub"
publicar "$HOSTKEY_DIR/ssh_host_ed25519_key.pub" "$HOSTS_DIR/$NODE.pub"
if [[ "$NODE" == "${NODOS[0]}" ]]; then
    publicar "$PRIVATE_DIR/id_ed25519.pub" "$PUBLIC_DIR/id_ed25519.pub"
fi

intentos=0
while :; do
    faltan=0
    for conocido in "${NODOS[@]}"; do
        [[ -s "$USERS_DIR/$conocido.pub" && -s "$HOSTS_DIR/$conocido.pub" ]] || faltan=1
    done
    [[ "$faltan" -eq 0 ]] && break
    intentos=$((intentos + 1))
    if (( intentos >= ESPERA_SEGUNDOS )); then
        echo "[provision-ssh] No aparecieron las claves públicas de todos los nodos" >&2
        exit 1
    fi
    sleep 1
done

temporal="$(mktemp "$PUBLIC_DIR/.authorized_keys.XXXXXX")"
for conocido in "${NODOS[@]}"; do
    cat "$USERS_DIR/$conocido.pub" >> "$temporal"
done
chmod 644 "$temporal"
mv "$temporal" "$PUBLIC_DIR/authorized_keys"

temporal="$(mktemp "$PUBLIC_DIR/.known_hosts.XXXXXX")"
for conocido in "${NODOS[@]}"; do
    clave="$(cut -d' ' -f1,2 "$HOSTS_DIR/$conocido.pub")"
    printf '%s %s\n' "$conocido" "$clave" >> "$temporal"
done
chmod 644 "$temporal"
mv "$temporal" "$PUBLIC_DIR/known_hosts"

cp "$PRIVATE_DIR/id_ed25519" "$SSH_DIR/id_ed25519"
cp "$PRIVATE_DIR/id_ed25519.pub" "$SSH_DIR/id_ed25519.pub"
cp "$PUBLIC_DIR/authorized_keys" "$SSH_DIR/authorized_keys"
cp "$PUBLIC_DIR/known_hosts" "$SSH_DIR/known_hosts"
cp "$CLIENT_CONFIG" "$SSH_DIR/config"

cp "$HOSTKEY_DIR/ssh_host_ed25519_key" "$SSHD_DIR/ssh_host_ed25519_key"
cp "$HOSTKEY_DIR/ssh_host_ed25519_key.pub" "$SSHD_DIR/ssh_host_ed25519_key.pub"
chmod 600 "$SSHD_DIR/ssh_host_ed25519_key"
chmod 644 "$SSHD_DIR/ssh_host_ed25519_key.pub"

chmod 700 "$SSH_DIR"
chmod 600 "$SSH_DIR/id_ed25519" "$SSH_DIR/authorized_keys" "$SSH_DIR/known_hosts" "$SSH_DIR/config"
chmod 644 "$SSH_DIR/id_ed25519.pub"

if id "$USER_NAME" >/dev/null 2>&1; then
    chown -R "$USER_NAME:$USER_NAME" "$SSH_DIR"
fi

echo "[provision-ssh] $NODE: clave de usuario y host propias; confianza publicada para ${#NODOS[@]} nodos"
