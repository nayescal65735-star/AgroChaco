"""Pruebas funcionales del aprovisionamiento SSH sin Docker ni sshd."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

RAIZ = Path(__file__).resolve().parents[2]
PROVISION = RAIZ / "hpc" / "scripts" / "provision-ssh.sh"
SSH_CONFIG = RAIZ / "hpc" / "config" / "ssh_config"
NODOS = ("agrochaco-master", "agrochaco-worker1", "agrochaco-worker2")


class AprovisionamientoSSH(unittest.TestCase):
    def setUp(self) -> None:
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.raiz = Path(self.temporal.name)
        self.publico = self.raiz / "public"
        self.publico.mkdir()

    def _entorno(self, nodo: str) -> dict[str, str]:
        base = self.raiz / nodo
        return {
            **os.environ,
            "AGROCHACO_HPC_NODE": nodo,
            "AGROCHACO_HPC_NODES": ",".join(NODOS),
            "AGROCHACO_HPC_USER": "hpcuser",
            "AGROCHACO_HPC_HOME": str(base / "home"),
            "AGROCHACO_HPC_PRIVATE_DIR": str(base / "private"),
            "AGROCHACO_HPC_HOSTKEY_DIR": str(base / "hostkeys"),
            "AGROCHACO_HPC_PUBLIC_DIR": str(self.publico),
            "AGROCHACO_HPC_SSHD_DIR": str(base / "sshd"),
            "AGROCHACO_HPC_CLIENT_CONFIG": str(SSH_CONFIG),
            "AGROCHACO_HPC_PROVISION_WAIT": "5",
        }

    def _proveer(self, nodo: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(PROVISION)],
            env=self._entorno(nodo),
            capture_output=True,
            text=True,
            check=False,
        )

    def _proveer_concurrente(self) -> None:
        procesos = {
            nodo: subprocess.Popen(
                ["bash", str(PROVISION)],
                env=self._entorno(nodo),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for nodo in NODOS
        }
        for nodo, proceso in procesos.items():
            _stdout, stderr = proceso.communicate(timeout=20)
            self.assertEqual(proceso.returncode, 0, f"{nodo}: {stderr}")

    def test_aprovisiona_tres_nodos_sin_claves_privadas_compartidas(self) -> None:
        self._proveer_concurrente()

        privadas = {
            nodo: (self.raiz / nodo / "private" / "id_ed25519").read_bytes()
            for nodo in NODOS
        }
        self.assertEqual(len(set(privadas.values())), 3)

        hostkeys = {
            nodo: (self.raiz / nodo / "hostkeys" / "ssh_host_ed25519_key").read_bytes()
            for nodo in NODOS
        }
        self.assertEqual(len(set(hostkeys.values())), 3)

        autorizadas = (self.publico / "authorized_keys").read_text(encoding="utf-8")
        claves_usuario = [
            (self.publico / "users" / f"{nodo}.pub").read_text(encoding="utf-8").strip()
            for nodo in NODOS
        ]
        for clave in claves_usuario:
            self.assertIn(clave, autorizadas)

        conocidas = (self.publico / "known_hosts").read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(conocidas), 3)
        for nodo in NODOS:
            self.assertTrue(
                any(linea.startswith(f"{nodo} ssh-ed25519 ") for linea in conocidas),
                conocidas,
            )

        publicos = {ruta.name for ruta in self.publico.rglob("*") if ruta.is_file()}
        self.assertNotIn("id_ed25519", publicos)
        self.assertNotIn("ssh_host_ed25519_key", publicos)

        config = (self.raiz / NODOS[0] / "home" / ".ssh" / "config").read_text(encoding="utf-8")
        self.assertIn("StrictHostKeyChecking yes", config)
        self.assertIn("User hpcuser", config)

        for nodo in NODOS:
            ssh_dir = self.raiz / nodo / "home" / ".ssh"
            self.assertEqual(ssh_dir.stat().st_mode & 0o777, 0o700)
            for nombre in ("id_ed25519", "authorized_keys", "known_hosts", "config"):
                self.assertEqual((ssh_dir / nombre).stat().st_mode & 0o777, 0o600, nombre)

    def test_reprovisionar_no_cambia_identidades(self) -> None:
        self._proveer_concurrente()

        antes = {
            ruta: ruta.read_bytes()
            for nodo in NODOS
            for ruta in (
                self.raiz / nodo / "private" / "id_ed25519",
                self.raiz / nodo / "hostkeys" / "ssh_host_ed25519_key",
            )
        }
        self._proveer_concurrente()
        despues = {ruta: ruta.read_bytes() for ruta in antes}
        self.assertEqual(antes, despues)

    def test_rechaza_nodo_fuera_de_la_lista_y_usuario_root(self) -> None:
        entorno = self._entorno(NODOS[0])
        entorno["AGROCHACO_HPC_NODE"] = "intruso"
        self.assertNotEqual(
            subprocess.run(
                ["bash", str(PROVISION)], env=entorno, capture_output=True, check=False
            ).returncode,
            0,
        )
        entorno = self._entorno(NODOS[0])
        entorno["AGROCHACO_HPC_USER"] = "root"
        self.assertNotEqual(
            subprocess.run(
                ["bash", str(PROVISION)], env=entorno, capture_output=True, check=False
            ).returncode,
            0,
        )


if __name__ == "__main__":
    unittest.main()
