"""Pruebas estáticas de la infraestructura HPC de la Fase 8A."""

import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
HPC = RAIZ / "hpc"
COMPOSE = HPC / "docker-compose.hpc.yml"
BRIDGE = RAIZ / "docker-compose.hpc-bridge.yml"
DOCKERFILE = HPC / "Dockerfile"
HOSTFILE = HPC / "config/hostfile"
README = HPC / "README.md"
SCRIPTS = HPC / "scripts"


def _texto(ruta):
    return ruta.read_text(encoding="utf-8")


class ConfiguracionHPC(unittest.TestCase):
    def test_compose_aislado_y_nodos(self):
        texto = _texto(COMPOSE)
        self.assertIn("name: agrochaco-hpc", texto)
        for nodo in ("agrochaco-master", "agrochaco-worker1", "agrochaco-worker2"):
            self.assertIn(f"container_name: {nodo}", texto)
            self.assertIn(f"hostname: {nodo}", texto)
        self.assertIn("driver: bridge", texto)
        self.assertIn("name: agrochaco_hpc_net", texto)
        self.assertNotIn("ports:", texto)
        self.assertNotIn("postgres_data", texto)
        self.assertNotIn("- results_data:", texto)
        self.assertIn("hpc_private_keys:/opt/hpc/private", texto)
        self.assertIn("hpc_public_keys:/opt/hpc/public", texto)
        self.assertNotIn("hpc_public_keys:/opt/hpc/public:ro", texto)
        self.assertIn("hpc_worker1_private:/opt/hpc/private", texto)
        self.assertIn("hpc_worker2_private:/opt/hpc/private", texto)
        self.assertIn("hpc_worker1_hostkeys:/opt/hpc/hostkeys", texto)
        self.assertIn("hpc_worker2_hostkeys:/opt/hpc/hostkeys", texto)
        self.assertIn("hpc_results_data:/opt/agrochaco/results", texto)

    def test_limites_ajustables(self):
        texto = _texto(COMPOSE)
        for variable in (
            "${HPC_BUILD_PARALLEL:-2}",
            "${HPC_CPUS:-2.0}",
            "${HPC_MEM_LIMIT:-1g}",
            "${HPC_MEM_RESERVATION:-512m}",
            "${HPC_PIDS_LIMIT:-256}",
        ):
            self.assertIn(variable, texto)

    def test_imagen_y_usuario_no_root(self):
        texto = _texto(DOCKERFILE)
        for paquete in (
            "build-essential",
            "cmake",
            "libopenmpi-dev",
            "openmpi-bin",
            "openssh-server",
            "openssh-client",
        ):
            self.assertIn(paquete, texto)
        self.assertIn("--uid 10001 --gid hpcuser", texto)
        self.assertIn("cmake --build /opt/agrochaco/motor/build", texto)
        self.assertIn("${BUILD_PARALLEL}", texto)
        self.assertIn("mpicxx -std=c++17", texto)
        self.assertIn("test -x /opt/agrochaco/motor/bin/agrochaco_mpi", texto)
        self.assertIn("test -x /opt/agrochaco/motor/bin/agrochaco_hibrido", texto)
        self.assertIn('ENTRYPOINT ["/usr/local/bin/hpc-entrypoint"]', texto)
        self.assertNotRegex(texto, r"COPY[^\n]*id_ed25519")

    def test_hostfile_con_slots_explicitos(self):
        lineas = [linea.strip() for linea in _texto(HOSTFILE).splitlines() if linea.strip()]
        self.assertEqual(len(lineas), 3)
        for linea in lineas:
            self.assertRegex(linea, r"^agrochaco-(master|worker1|worker2) slots=[1-9][0-9]*$")
        self.assertEqual(
            {linea.split()[0] for linea in lineas},
            {"agrochaco-master", "agrochaco-worker1", "agrochaco-worker2"},
        )

    def test_scripts_requeridos_con_shebang_y_lf(self):
        requeridos = (
            "common.sh",
            "entrypoint.sh",
            "provision-ssh.sh",
            "build.sh",
            "up.sh",
            "check-dns.sh",
            "check-ssh.sh",
            "check-versions.sh",
            "smoke-test.sh",
            "check-placement.sh",
            "run-mpi.sh",
            "run-hybrid.sh",
            "down.sh",
            "render-hostfile.sh",
        )
        for nombre in requeridos:
            ruta = SCRIPTS / nombre
            self.assertTrue(ruta.is_file(), nombre)
            datos = ruta.read_bytes()
            self.assertNotIn(b"\r", datos, nombre)
            self.assertTrue(datos.startswith(b"#!/usr/bin/env bash\n"), nombre)

    def test_gitattributes_fuerza_lf(self):
        texto = _texto(HPC / ".gitattributes")
        self.assertIn("*.sh text eol=lf", texto)
        self.assertIn("Dockerfile text eol=lf", texto)

    def test_todos_los_archivos_nuevos_usan_lf(self):
        for ruta in HPC.rglob("*"):
            if ruta.is_file() and ruta.suffix not in {".pyc"}:
                self.assertNotIn(b"\r", ruta.read_bytes(), str(ruta))

    def test_aprovisionamiento_ssh_sin_claves_versionadas(self):
        entrada = _texto(SCRIPTS / "entrypoint.sh")
        self.assertIn("/usr/local/bin/hpc-provision-ssh", entrada)
        self.assertIn("/usr/sbin/sshd", entrada)
        self.assertIn("exec su -s /bin/bash", entrada)
        self.assertNotIn("wait_for_public_key", entrada)

        provision = _texto(SCRIPTS / "provision-ssh.sh")
        for token in (
            "ssh-keygen -q -t ed25519",
            "flock 9",
            "flock 8",
            "$USERS_DIR/$NODE.pub",
            "$HOSTS_DIR/$NODE.pub",
            "$PUBLIC_DIR/authorized_keys",
            "$PUBLIC_DIR/known_hosts",
            "chmod 600 \"$SSH_DIR/id_ed25519\"",
            "chmod 700 \"$SSH_DIR\"",
        ):
            self.assertIn(token, provision)
        self.assertEqual(list(HPC.rglob("id_ed25519*")), [])
        self.assertEqual(list(HPC.rglob("id_rsa*")), [])

    def test_verificaciones_y_ejecucion(self):
        contenidos = {
            "check-dns.sh": ("getent hosts", "hostname"),
            "check-ssh.sh": ("for origen in \"${NODES[@]}\"", "ssh '$destino' hostname", "9 combinaciones"),
            "check-versions.sh": (
                "gcc --version",
                "g++ --version",
                "cmake --version",
                "mpirun --version",
            ),
            "smoke-test.sh": ("mpi_probe", "mpirun -np", "HPC_SMOKE_NP"),
            "check-placement.sh": ("mpi_probe", "host=$nodo", "^rank="),
            "run-mpi.sh": ("agrochaco_mpi", "--hostfile", "--config"),
            "run-hybrid.sh": ("agrochaco_hibrido", "OMP_NUM_THREADS", "--threads"),
            "render-hostfile.sh": ("HPC_MASTER_SLOTS", "slots="),
        }
        for nombre, tokens in contenidos.items():
            texto = _texto(SCRIPTS / nombre)
            for token in tokens:
                self.assertIn(token, texto, nombre)

        down = _texto(SCRIPTS / "down.sh")
        self.assertIn("compose down", down)
        self.assertNotIn("down -v", down)

    def test_sonda_mpi_informa_rank_y_host(self):
        texto = _texto(HPC / "mpi_probe.cpp")
        for token in ("MPI_Init", "MPI_Comm_rank", "MPI_Get_processor_name", "MPI_Finalize"):
            self.assertIn(token, texto)

    def test_documentacion_operativa(self):
        texto = _texto(README)
        for token in (
            "Tres contenedores no son tres computadoras físicas",
            "./scripts/check-ssh.sh",
            "./scripts/check-placement.sh",
            "./scripts/run-hybrid.sh",
            "sin `-v`",
            "FASE 8B",
            "observedNodeNames",
            "nodos virtuales",
        ):
            self.assertIn(token, texto)

    def test_stack_original_no_alterado(self):
        texto = _texto(RAIZ / "docker-compose.yml")
        for servicio in (
            "container_name: agrochaco_db",
            "container_name: agrochaco_backend",
            "container_name: agrochaco_worker",
            "container_name: agrochaco_frontend",
        ):
            self.assertIn(servicio, texto)
        self.assertNotIn("agrochaco-master", texto)


class Correcciones8B1(unittest.TestCase):
    def test_ssh_exige_known_hosts_aprovisionado(self):
        ssh_config = _texto(HPC / "config/ssh_config")
        provision = _texto(SCRIPTS / "provision-ssh.sh")
        self.assertIn("StrictHostKeyChecking yes", ssh_config)
        self.assertIn("UserKnownHostsFile ~/.ssh/known_hosts", ssh_config)
        self.assertIn("PreferredAuthentications publickey", ssh_config)
        self.assertNotIn("StrictHostKeyChecking no", ssh_config)
        self.assertNotIn("UserKnownHostsFile /dev/null", ssh_config)
        self.assertIn("ssh_host_ed25519_key", provision)
        self.assertIn("$PUBLIC_DIR/known_hosts", provision)
        self.assertIn("ssh-keygen -q -t ed25519", provision)
        self.assertIn("El acceso SSH como root está prohibido", provision)

    def test_worker_monta_known_hosts_y_clave_publica(self):
        texto = _texto(BRIDGE)
        self.assertIn("AGROCHACO_HPC_KNOWN_HOSTS", texto)
        self.assertIn("agrochaco_hpc_public_keys:/opt/hpc/public:ro", texto)
        self.assertIn("AGROCHACO_HPC_CPU_UNITS_PER_NODE", texto)
        self.assertIn("AGROCHACO_HPC_NODE_KIND", texto)
        self.assertNotIn("agrochaco_hpc_worker1_private", texto)
        self.assertNotIn("agrochaco_hpc_worker2_private", texto)

    def test_hostkeys_y_claves_privadas_son_por_nodo(self):
        texto = _texto(COMPOSE)
        self.assertIn("hpc_host_keys:/opt/hpc/hostkeys", texto)
        self.assertIn("hpc_worker1_hostkeys:/opt/hpc/hostkeys", texto)
        self.assertIn("hpc_worker2_hostkeys:/opt/hpc/hostkeys", texto)
        self.assertIn("hpc_private_keys:/opt/hpc/private", texto)
        self.assertIn("hpc_worker1_private:/opt/hpc/private", texto)
        self.assertIn("hpc_worker2_private:/opt/hpc/private", texto)
        self.assertIn("HPC_CPUS_PER_NODE", texto)
        self.assertIn("AGROCHACO_HPC_NODE", texto)
        self.assertIn("agrochaco-master,agrochaco-worker1,agrochaco-worker2", texto)

    def test_remote_launch_sin_probe_incompatible(self):
        remoto = _texto(SCRIPTS / "remote-launch.sh")
        envoltorio = _texto(SCRIPTS / "rank-wrapper.sh")
        self.assertNotIn("rank-wrapper", remoto)
        self.assertNotIn("--oversubscribe", remoto)
        self.assertIn("CPUS_PER_NODE", remoto)
        self.assertIn("AGROCHACO_HPC_JOB_TOKEN", remoto)
        self.assertIn("exec mpirun", remoto)
        self.assertEqual(envoltorio.strip().splitlines()[-1], 'exec "$@"')
        self.assertNotIn("MPI_Init", envoltorio)
        self.assertNotIn("mpi_probe", envoltorio)

    def test_motor_reporta_nodos_observados_por_mpi(self):
        runtime = _texto(RAIZ / "motor/src/mpi_runtime.cpp")
        types = _texto(RAIZ / "motor/include/agrochaco/types.hpp")
        serializer = _texto(RAIZ / "motor/src/json_serializer.cpp")
        for archivo in (RAIZ / "motor/src/main_mpi.cpp", RAIZ / "motor/src/main_hybrid.cpp"):
            texto = _texto(archivo)
            self.assertIn("gatherProcessorNames", texto, str(archivo))
            self.assertIn("observedNodeNames", texto, str(archivo))
            self.assertNotIn("nodesCount = 1", texto, str(archivo))
        for token in ("MPI_Get_processor_name", "MPI_Allgather"):
            self.assertIn(token, runtime)
        for token in ("observedNodeNames", "rankNodeNames"):
            self.assertIn(token, types)
            self.assertIn(token, serializer)

    def test_placement_respeta_cuota_por_nodo(self):
        texto = _texto(SCRIPTS / "check-placement.sh")
        self.assertIn("CPUS_PER_NODE", texto)
        self.assertIn("slots_por_nodo", texto)
        self.assertIn("sin sobresuscripción", texto)
        self.assertNotIn("se esperaba 1", texto)


if __name__ == "__main__":
    unittest.main()
