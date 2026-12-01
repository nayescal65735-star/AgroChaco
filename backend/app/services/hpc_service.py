"""Configuración, validación y construcción segura de ejecuciones MPI distribuidas."""

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
from typing import Any, Mapping
from uuid import UUID

MODOS_MPI = ("local", "cluster")
ENGINOS_DISTRIBUIDOS = ("mpi", "hibrido")
NOMBRE_BINARIO = {
    "mpi": "agrochaco_mpi",
    "hibrido": "agrochaco_hibrido",
}
NODO_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9.-]{0,63}$")
JOB_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


class HPCConfigurationError(Exception):
    """La configuración distribuida es inválida o incompleta."""


class HPCConexionError(Exception):
    """Falló la comunicación SSH con uno o más nodos del clúster."""


def _entero(env: Mapping[str, str], clave: str, valor: int, minimo: int = 1) -> int:
    crudo = env.get(clave)
    if crudo is None or crudo == "":
        return valor
    try:
        numero = int(crudo)
    except (TypeError, ValueError) as error:
        raise HPCConfigurationError(f"{clave} debe ser un entero: {crudo!r}") from error
    if numero < minimo:
        raise HPCConfigurationError(f"{clave} debe ser >= {minimo}")
    return numero


def _decimal(env: Mapping[str, str], clave: str, valor: float, minimo: float = 0.0) -> float:
    crudo = env.get(clave)
    if crudo is None or crudo == "":
        return float(valor)
    try:
        numero = float(crudo)
    except (TypeError, ValueError) as error:
        raise HPCConfigurationError(f"{clave} debe ser un número: {crudo!r}") from error
    if not 0.0 < numero or numero < minimo:
        raise HPCConfigurationError(f"{clave} debe ser > {minimo}")
    return numero


def validar_job_id(job_id: str) -> str:
    try:
        valor = str(UUID(str(job_id)))
    except (TypeError, ValueError, AttributeError) as error:
        raise HPCConfigurationError("Identificador de trabajo inválido para HPC") from error
    return valor


@dataclass(frozen=True)
class HPCConfig:
    mode: str = "local"
    master: str = "agrochaco-master"
    nodes: tuple[str, ...] = (
        "agrochaco-master",
        "agrochaco-worker1",
        "agrochaco-worker2",
    )
    hostfile_local: Path = Path("/opt/agrochaco/hpc/hostfile")
    hostfile_remote: Path = Path("/opt/agrochaco/config/hostfile")
    results_dir: Path = Path("/opt/agrochaco/results")
    engine_dir: Path = Path("/opt/agrochaco/motor/bin")
    private_key: Path = Path("/opt/hpc/private/id_ed25519")
    known_hosts: Path = Path("/opt/hpc/public/known_hosts")
    launcher: str = "/opt/agrochaco/bin/remote-launch"
    cancelador: str = "/opt/agrochaco/bin/remote-cancel"
    ssh_user: str = "hpcuser"
    ssh_port: int = 22
    ssh_connect_timeout: int = 10
    max_processes: int = 16
    max_threads: int = 16
    max_nodes: int = 4
    cpu_units_per_node: float = 2.0
    node_kind: str = "virtual-container"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "HPCConfig":
        valores = dict(os.environ if env is None else env)
        mode = valores.get("AGROCHACO_MPI_EXECUTION", "local").strip().lower()
        if mode not in MODOS_MPI:
            raise HPCConfigurationError(
                "AGROCHACO_MPI_EXECUTION debe ser 'local' o 'cluster'; "
                "no se aplicará ningún valor por defecto."
            )
        nodes = tuple(
            parte.strip()
            for parte in valores.get(
                "AGROCHACO_HPC_NODES",
                "agrochaco-master,agrochaco-worker1,agrochaco-worker2",
            ).split(",")
            if parte.strip()
        )
        if not nodes or any(not NODO_RE.match(nodo) for nodo in nodes):
            raise HPCConfigurationError("AGROCHACO_HPC_NODES contiene nombres inválidos")
        master = valores.get("AGROCHACO_HPC_MASTER", nodes[0]).strip()
        if master not in nodes:
            raise HPCConfigurationError("AGROCHACO_HPC_MASTER debe figurar en AGROCHACO_HPC_NODES")
        node_kind = valores.get("AGROCHACO_HPC_NODE_KIND", cls.node_kind).strip().lower()
        if node_kind not in {"virtual-container", "physical"}:
            raise HPCConfigurationError("AGROCHACO_HPC_NODE_KIND debe ser virtual-container o physical")
        return cls(
            mode=mode,
            master=master,
            nodes=nodes,
            hostfile_local=Path(valores.get("AGROCHACO_HPC_HOSTFILE_LOCAL", str(cls.hostfile_local))),
            hostfile_remote=Path(valores.get("AGROCHACO_HPC_HOSTFILE", str(cls.hostfile_remote))),
            results_dir=Path(valores.get("AGROCHACO_HPC_RESULTS_DIR", str(cls.results_dir))),
            engine_dir=Path(valores.get("AGROCHACO_HPC_ENGINE_DIR", str(cls.engine_dir))),
            private_key=Path(valores.get("AGROCHACO_HPC_PRIVATE_KEY", str(cls.private_key))),
            known_hosts=Path(valores.get("AGROCHACO_HPC_KNOWN_HOSTS", str(cls.known_hosts))),
            ssh_user=valores.get("AGROCHACO_HPC_SSH_USER", cls.ssh_user),
            ssh_port=_entero(valores, "AGROCHACO_HPC_SSH_PORT", cls.ssh_port),
            ssh_connect_timeout=_entero(
                valores, "AGROCHACO_HPC_SSH_CONNECT_TIMEOUT", cls.ssh_connect_timeout
            ),
            max_processes=_entero(valores, "AGROCHACO_HPC_MAX_PROCESSES", cls.max_processes),
            max_threads=_entero(valores, "AGROCHACO_HPC_MAX_THREADS", cls.max_threads),
            max_nodes=_entero(valores, "AGROCHACO_HPC_MAX_NODES", cls.max_nodes),
            cpu_units_per_node=_decimal(
                valores, "AGROCHACO_HPC_CPU_UNITS_PER_NODE", cls.cpu_units_per_node
            ),
            node_kind=node_kind,
        )

    def identidad_entorno(self) -> dict[str, Any]:
        canonico = json.dumps(
            {
                "master": self.master,
                "nodes": list(self.nodes),
                "nodeKind": self.node_kind,
                "cpuUnitsPerNode": self.cpu_units_per_node,
                "hostfile": str(self.hostfile_remote),
                "engineDir": str(self.engine_dir),
                "launcher": str(self.launcher),
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        return {
            "id": "hpc-env-" + hashlib.sha256(canonico.encode("utf-8")).hexdigest()[:16],
            "source": "hpc_config",
            "master": self.master,
            "nodes": list(self.nodes),
            "nodeKind": self.node_kind,
            "cpuUnitsPerNode": self.cpu_units_per_node,
            "hostfile": str(self.hostfile_remote),
            "engineDir": str(self.engine_dir),
        }

    def leer_slots(self) -> dict[str, int]:
        if self.mode == "cluster":
            raise HPCConfigurationError(
                "La lectura de slots desde hostfile local no está permitida en modo cluster."
            )
        try:
            lineas = self.hostfile_local.read_text(encoding="utf-8").splitlines()
        except OSError as error:
            raise HPCConfigurationError(
                f"No se pudo leer el hostfile local {self.hostfile_local}: {error}"
            ) from error

        slots: dict[str, int] = {}
        patron = re.compile(r"^([a-zA-Z0-9][a-zA-Z0-9.-]*)\s+slots=([1-9][0-9]*)$")
        for linea in lineas:
            limpia = linea.strip()
            if not limpia or limpia.startswith("#"):
                continue
            coincidencia = patron.match(limpia)
            if coincidencia is None:
                raise HPCConfigurationError(f"Línea de hostfile no válida: {limpia!r}")
            nodo, cantidad = coincidencia.group(1), int(coincidencia.group(2))
            if nodo in slots:
                raise HPCConfigurationError(f"Nodo duplicado en hostfile: {nodo}")
            slots[nodo] = cantidad

        for nodo in self.nodes:
            if nodo not in slots:
                raise HPCConfigurationError(f"El hostfile no declara slots para {nodo}")
        return slots

    def distribuir_procesos(
        self,
        procesos: int,
        hilos: int,
        nodos: tuple[str, ...],
        slots: Mapping[str, int],
    ) -> dict[str, int]:
        asignacion: dict[str, int] = {}
        restantes = procesos
        for nodo in nodos:
            declarados = slots[nodo]
            if declarados > self.cpu_units_per_node:
                raise HPCConfigurationError(
                    f"{nodo} declara {declarados} slots pero su cuota es "
                    f"{self.cpu_units_per_node} CPU; no se permite sobresuscripción."
                )
            capacidad_cpu = int(self.cpu_units_per_node // hilos)
            capacidad_procesos = min(declarados, capacidad_cpu)
            if capacidad_procesos < 1:
                raise HPCConfigurationError(
                    f"{nodo} no puede alojar {hilos} hilos con cuota de "
                    f"{self.cpu_units_per_node} CPU."
                )
            asignados = min(restantes, capacidad_procesos)
            if asignados:
                asignacion[nodo] = asignados
                restantes -= asignados
            if restantes == 0:
                break
        if restantes:
            raise HPCConfigurationError(
                f"No hay capacidad suficiente para {procesos} procesos con {hilos} hilos."
            )
        return asignacion

    def validar(self, config_dict: Mapping[str, Any]) -> "HPCPlan":
        engine = str(config_dict.get("engine", "")).lower()
        if engine not in ENGINOS_DISTRIBUIDOS:
            raise HPCConfigurationError(
                f"La modalidad '{engine}' no es distribuible; sólo {ENGINOS_DISTRIBUIDOS}"
            )

        try:
            procesos = int(config_dict.get("mpiProcesses") or 1)
            hilos = int(config_dict.get("openmpThreads") or 1) if engine == "hibrido" else 1
            nodos = int(config_dict.get("nodesCount") or 1)
        except (TypeError, ValueError) as error:
            raise HPCConfigurationError("Parámetros MPI/híbridos no enteros") from error

        if not 1 <= procesos <= min(self.max_processes, 16):
            raise HPCConfigurationError(
                f"Se solicitaron {procesos} procesos; el máximo permitido es {self.max_processes}."
            )
        if not 1 <= hilos <= self.max_threads:
            raise HPCConfigurationError(
                f"Se solicitaron {hilos} hilos por proceso; el máximo permitido es {self.max_threads}."
            )
        if not 1 <= nodos <= min(self.max_nodes, len(self.nodes)):
            raise HPCConfigurationError(
                f"Se solicitaron {nodos} nodos; el clúster declara {len(self.nodes)}."
            )

        seleccionados = self.nodes[:nodos]
        if self.mode == "local":
            slots = self.leer_slots()
            distribucion = self.distribuir_procesos(procesos, hilos, seleccionados, slots)
            planificados = tuple(nodo for nodo in seleccionados if nodo in distribucion)
            presupuesto = sum(float(self.cpu_units_per_node) for nodo in planificados)
            consumo = procesos * hilos
            if consumo > presupuesto:
                raise HPCConfigurationError(
                    f"Se solicitaron {procesos}x{hilos}={consumo} unidades de cómputo "
                    f"pero el presupuesto por nodo es {presupuesto}."
                )
            slots_plan = {nodo: slots[nodo] for nodo in planificados}
        else:
            # En cluster no usamos hostfile local ni SSH desde Windows; la asignación
            # efectiva se reporta por el launcher remoto en planned_resources.
            planificados = seleccionados
            distribucion = {nodo: 0 for nodo in planificados}
            presupuesto = float(self.cpu_units_per_node * len(planificados))
            slots_plan = {nodo: int(self.cpu_units_per_node) for nodo in planificados}

        return HPCPlan(
            engine=engine,
            requested_processes=procesos,
            requested_threads=hilos,
            requested_nodes=nodos,
            planned_processes=procesos,
            planned_threads=hilos,
            planned_nodes=planificados,
            slots=slots_plan,
            cpu_budget=presupuesto,
            distribution=distribucion,
            config=self,
        )

    def preparar(self, job_id: str, plan: "HPCPlan", configuracion: Mapping[str, Any]) -> "HPCPlan":
        identificador = validar_job_id(job_id)
        if not self.private_key.is_file():
            raise HPCConfigurationError(
                f"No está disponible la clave privada HPC en {self.private_key}; "
                "no se intentará ejecución local."
            )
        if not self.known_hosts.is_file():
            raise HPCConfigurationError(
                f"No está disponible known_hosts en {self.known_hosts}; "
                "no se intentará ejecución local."
            )
        try:
            self.results_dir.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise HPCConfigurationError(f"No se pudo crear {self.results_dir}: {error}") from error

        marca = f"agrochaco_hpc_{UUID(identificador).hex}"
        base = self.results_dir / marca
        config_path = Path(f"{base}.config.json")
        output_path = Path(f"{base}.result.json")
        hostfile_path = Path(f"{base}.hostfile")

        try:
            config_path.write_text(json.dumps(configuracion, indent=2), encoding="utf-8")
            hostfile_path.write_text(
                "".join(
                    f"{nodo} slots={procesos}\n"
                    for nodo, procesos in plan.distribution.items()
                ),
                encoding="utf-8",
            )
        except OSError as error:
            raise HPCConfigurationError(f"No se pudieron preparar archivos HPC: {error}") from error

        return HPCPlan(
            engine=plan.engine,
            requested_processes=plan.requested_processes,
            requested_threads=plan.requested_threads,
            requested_nodes=plan.requested_nodes,
            planned_processes=plan.planned_processes,
            planned_threads=plan.planned_threads,
            planned_nodes=plan.planned_nodes,
            slots=plan.slots,
            cpu_budget=plan.cpu_budget,
            distribution=plan.distribution,
            config=self,
            job_id=identificador,
            marker=marca,
            config_path=config_path,
            output_path=output_path,
            hostfile_path=hostfile_path,
        )

    def _opciones_ssh(self) -> list[str]:
        return [
            "-i", str(self.private_key),
            "-o", "BatchMode=yes",
            "-o", "StrictHostKeyChecking=yes",
            "-o", f"UserKnownHostsFile={self.known_hosts}",
            "-o", "GlobalKnownHostsFile=/dev/null",
            "-o", "IdentitiesOnly=yes",
            "-o", f"ConnectTimeout={self.ssh_connect_timeout}",
            "-p", str(self.ssh_port),
        ]

    def _destino(self, nodo: str) -> str:
        return f"{self.ssh_user}@{nodo}"

    def construir_comando_ssh(self, plan: "HPCPlan") -> list[str]:
        if plan.job_id is None or plan.marker is None:
            raise HPCConfigurationError("El plan HPC no fue preparado")
        binario = self.engine_dir / NOMBRE_BINARIO[plan.engine]
        remoto = [
            self.launcher,
            plan.marker,
            str(plan.planned_processes),
            str(self.hostfile_remote if plan.hostfile_path is None else plan.hostfile_path),
            str(binario),
            str(plan.config_path),
            str(plan.output_path),
        ]
        if plan.engine == "hibrido":
            remoto.append(str(plan.planned_threads))
        return ["ssh", *self._opciones_ssh(), self._destino(self.master), " ".join(shlex.quote(x) for x in remoto)]

    def construir_comando_placement(self, plan: "HPCPlan") -> list[str]:
        if plan.job_id is None or plan.hostfile_path is None:
            raise HPCConfigurationError("El plan HPC no fue preparado")
        hostfile = str(plan.hostfile_path)
        remoto = [
            "mpirun",
            "-np", str(plan.planned_processes),
            "--hostfile", hostfile,
            "/opt/agrochaco/bin/mpi_probe",
        ]
        return [
            "ssh",
            *self._opciones_ssh(),
            self._destino(self.master),
            " ".join(shlex.quote(x) for x in remoto),
        ]

    def construir_comandos_cancelacion(self, job_id: str) -> list[tuple[str, list[str]]]:
        identificador = validar_job_id(job_id)
        marca = f"agrochaco_hpc_{UUID(identificador).hex}"
        remoto = f"{self.cancelador} {shlex.quote(marca)}"
        return [
            (nodo, ["ssh", *self._opciones_ssh(), self._destino(nodo), remoto])
            for nodo in self.nodes
        ]


@dataclass(frozen=True)
class HPCPlan:
    engine: str
    requested_processes: int
    requested_threads: int
    requested_nodes: int
    planned_processes: int
    planned_threads: int
    planned_nodes: tuple[str, ...]
    slots: dict[str, int]
    cpu_budget: float
    distribution: dict[str, int]
    config: HPCConfig
    job_id: str | None = None
    marker: str | None = None
    config_path: Path | None = None
    output_path: Path | None = None
    hostfile_path: Path | None = None

    def entorno(
        self,
        placement: list[dict[str, Any]] | None = None,
        observacion: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        preflight_ok = placement_consistente(placement, self.planned_processes)
        preflight_hosts = (
            sorted({p["host"] for p in placement or [] if p.get("host")})
            if preflight_ok
            else []
        )
        hosts = list(observacion["hosts"]) if observacion else []
        ranks = list(observacion["ranks"]) if observacion else []
        coherente = bool(hosts) and all(host in self.planned_nodes for host in hosts)
        planificacion = {
            "processes": self.planned_processes,
            "threads": self.planned_threads,
            "nodes": list(self.planned_nodes),
            "nodeCount": len(self.planned_nodes),
            "slots": dict(self.slots),
            "cpuBudget": self.cpu_budget,
            "distribution": {
                nodo: {
                    "processes": cantidad,
                    "threads": self.planned_threads,
                    "cpuUsed": cantidad * self.planned_threads,
                }
                for nodo, cantidad in self.distribution.items()
            },
        }
        observado = {
            "placementObserved": bool(hosts),
            "consistent": coherente,
            "hosts": hosts,
            "ranks": ranks,
            "source": "motor" if observacion else None,
            "identitySource": "MPI_Get_processor_name" if observacion else None,
            "nodeKind": self.config.node_kind,
        }
        return {
            "mode": "distributed",
            "sharedEnvironment": self.config.identidad_entorno(),
            "engine": self.engine,
            "requested": {
                "processes": self.requested_processes,
                "threads": self.requested_threads,
                "nodes": self.requested_nodes,
            },
            "planned": planificacion,
            "effective": {
                "processes": self.planned_processes,
                "threads": self.planned_threads,
                "nodes": hosts,
                "nodeCount": len(hosts) if hosts else 1,
                "nodeCountSource": "motor" if hosts else "sin-evidencia",
                "slots": dict(self.slots),
                "cpuBudget": self.cpu_budget,
            },
            "preflight": {
                "consistent": preflight_ok,
                "hosts": preflight_hosts,
                "ranks": placement or [],
                "source": "mpi_probe_preflight",
                "isSimulationEvidence": False,
            },
            "observed": observado,
            "placementObserved": observado["placementObserved"],
            "observedHosts": hosts,
            "observedRanks": ranks,
            "master": self.config.master,
            "hostfile": str(self.config.hostfile_remote),
            "ssh": {
                "user": self.config.ssh_user,
                "port": self.config.ssh_port,
                "privateKey": str(self.config.private_key),
                "knownHosts": str(self.config.known_hosts),
                "exposedPorts": False,
                "dockerSocket": False,
            },
        }


def entorno_local(
    config_dict: Mapping[str, Any],
    observacion: dict[str, Any] | None = None,
    shared_environment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    engine = str(config_dict.get("engine", "secuencial")).lower()
    procesos = 1
    hilos = 1
    if engine == "openmp":
        hilos = int(config_dict.get("openmpThreads") or 1)
    elif engine == "mpi":
        procesos = int(config_dict.get("mpiProcesses") or 1)
    elif engine == "hibrido":
        procesos = int(config_dict.get("mpiProcesses") or 1)
        hilos = int(config_dict.get("openmpThreads") or 1)
    hosts = list(observacion["hosts"]) if observacion else []
    ranks = list(observacion["ranks"]) if observacion else []
    recursos = {"processes": procesos, "threads": hilos, "nodes": 1}
    return {
        "mode": "local",
        "sharedEnvironment": shared_environment,
        "engine": engine,
        "requested": dict(recursos),
        "planned": dict(recursos),
        "effective": {
            **recursos,
            "nodes": hosts,
            "nodeCount": len(hosts) if hosts else 1,
            "nodeCountSource": "motor" if hosts else "sin-evidencia",
            "nodeNamesAvailable": bool(hosts),
        },
        "preflight": {
            "consistent": False,
            "hosts": [],
            "ranks": [],
            "source": None,
            "isSimulationEvidence": False,
        },
        "observed": {
            "placementObserved": bool(hosts),
            "consistent": bool(hosts),
            "hosts": hosts,
            "ranks": ranks,
            "source": "motor" if observacion else None,
            "identitySource": "MPI_Get_processor_name" if observacion else None,
            "nodeKind": "local-process",
        },
        "placementObserved": bool(hosts),
        "observedHosts": hosts,
        "observedRanks": ranks,
        "master": None,
        "hostfile": None,
        "ssh": None,
    }


def placement_consistente(
    placement: list[dict[str, Any]] | None, procesos_esperados: int
) -> bool:
    hallazgos = placement or []
    if len(hallazgos) != procesos_esperados:
        return False
    if {int(hallazgo["rank"]) for hallazgo in hallazgos} != set(range(procesos_esperados)):
        return False
    if any(int(hallazgo.get("size", 0)) != procesos_esperados for hallazgo in hallazgos):
        return False
    return all(bool(str(hallazgo.get("host", "")).strip()) for hallazgo in hallazgos)


def parsear_placement(texto: str) -> list[dict[str, Any]]:
    patron = re.compile(r"rank=(\d+)\s+size=(\d+)\s+host=([^\s]+)")
    hallazgos: list[dict[str, Any]] = []
    for coincidencia in patron.finditer(texto or ""):
        hallazgos.append(
            {
                "rank": int(coincidencia.group(1)),
                "size": int(coincidencia.group(2)),
                "host": coincidencia.group(3),
            }
        )
    return hallazgos


def _lista_nombres(valor: Any) -> list[str]:
    if not isinstance(valor, list):
        return []
    return [str(elemento).strip() for elemento in valor if str(elemento).strip()]


def observacion_motor(output_data: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Extrae la identidad de nodos informada por la propia ejecución del motor."""
    config = (output_data or {}).get("config") or {}
    if not isinstance(config, Mapping):
        return None
    hosts = sorted(set(_lista_nombres(config.get("observedNodeNames"))))
    ranks = _lista_nombres(config.get("rankNodeNames"))
    if not hosts and not ranks:
        return None
    return {
        "hosts": hosts,
        "ranks": ranks,
        "nodesCount": config.get("nodesCount"),
        "mpiProcesses": config.get("mpiProcesses"),
    }


def validar_observacion_motor(
    observacion: dict[str, Any] | None, procesos_esperados: int
) -> dict[str, Any]:
    """Exige evidencia interna coherente; la sonda previa no puede sustituirla."""
    if not observacion:
        raise HPCConfigurationError("El motor no informó nodos observados durante la simulación")
    hosts = observacion.get("hosts") or []
    ranks = observacion.get("ranks") or []
    if not hosts or not ranks:
        raise HPCConfigurationError("La observación del motor está incompleta")
    if len(ranks) != procesos_esperados:
        raise HPCConfigurationError(
            f"El motor informó {len(ranks)} ranks pero el plan válido era {procesos_esperados}"
        )
    if set(ranks) != set(hosts):
        raise HPCConfigurationError("Los nombres por rank y los nodos únicos del motor difieren")
    declarados = observacion.get("nodesCount")
    if declarados is not None and int(declarados) != len(hosts):
        raise HPCConfigurationError("nodesCount del motor contradice sus nodos observados")
    declarados_procesos = observacion.get("mpiProcesses")
    if declarados_procesos is not None and int(declarados_procesos) != procesos_esperados:
        raise HPCConfigurationError("mpiProcesses del motor contradice el plan validado")
    return observacion


class HPCClusterLauncher:
    """Ejecuta cancelaciones SSH sin montar el socket Docker en el backend."""

    def __init__(self, config: HPCConfig, runner: Any | None = None) -> None:
        self.config = config
        self.runner = runner or subprocess.run

    def cancelar(self, job_id: str) -> list[str]:
        fallos: list[str] = []
        for nodo, comando in self.config.construir_comandos_cancelacion(job_id):
            try:
                resultado = self.runner(
                    comando,
                    capture_output=True,
                    text=True,
                    timeout=self.config.ssh_connect_timeout + 10,
                    check=False,
                )
            except Exception as error:
                fallos.append(f"{nodo}: {type(error).__name__}")
                continue
            if getattr(resultado, "returncode", 0) != 0:
                fallos.append(f"{nodo}: código {resultado.returncode}")
        return fallos
