# Clúster HPC virtual AgroChaco

Infraestructura MPI aislada con tres contenedores: `agrochaco-master`, `agrochaco-worker1` y `agrochaco-worker2`. Usa una sola imagen para los tres nodos, por lo que GCC/G++, CMake, OpenMPI, OpenMP y el motor C++17 son idénticos en todo el clúster.

Esta pila es independiente de `docker-compose.yml`. No publica puertos y no monta `postgres_data` ni `results_data`. La integración FASE 8B conecta el worker del stack principal mediante un override, sin modificar esta pila.

## Arquitectura implementada

- Imagen `agrochaco-hpc:local`, construida desde `hpc/Dockerfile` con contexto la raíz del repositorio.
- Red bridge interna `agrochaco_hpc_net`, con DNS de Docker por `hostname` y `container_name`.
- Usuario no root `hpcuser` (uid/gid 10001). `sshd` arranca como root y las ejecuciones MPI se lanzan con `docker exec -u hpcuser`.
- Cada nodo genera en el arranque su propia clave Ed25519 de usuario y de host mediante `provision-ssh.sh`. Las claves privadas viven en volúmenes separados por nodo (`agrochaco_hpc_private_keys`, `agrochaco_hpc_worker1_private`, `agrochaco_hpc_worker2_private` y los de hostkeys); el worker del stack principal sólo monta la clave privada del master en modo `ro`.
  Sólo las claves `.pub` se publican en `agrochaco_hpc_public_keys`; de ahí se construyen `authorized_keys` y `known_hosts` con las tres identidades. No hay claves privadas versionadas, SSH usa `StrictHostKeyChecking=yes` y las 9 combinaciones origin→destino autentican por clave pública.
- Resultados del clúster en el volumen nuevo `agrochaco_hpc_results_data`, montado en `/opt/agrochaco/results`.
- Hostfile explícito en `hpc/config/hostfile`, montado de sólo lectura en `/opt/agrochaco/config/hostfile`.
- Sonda `mpi_probe` compilada con `mpicxx` para comprobar rank y hostname reales.

## Tres contenedores no son tres computadoras físicas

Los tres contenedores comparten el mismo kernel, CPU, memoria, interfaces y reloj de la máquina anfitriona. La red bridge y los hostnames simulan tres nodos: el aislamiento es de procesos, filesystem y red, no de hardware. Por tanto:

- MPI ve tres hosts distintos y `ssh` entre contenedores funciona de verdad.
- La memoria y la CPU son las del anfitrión; los límites de Compose evitan que un nodo consuma todo.
- Un fallo físico, de kernel o de fuente del anfitrión afecta a los tres contenedores.
- En tres computadoras físicas habría tres kernels, NICs y memorias independientes, y haría falta distribuir claves, hostfile, imágenes y montajes con un orquestador real.

El motor C++ obtiene la identidad real de cada rank con `MPI_Get_processor_name` y la difunde con `MPI_Allgather`. `nodesCount` se calcula a partir de los nombres únicos observados y se serializa como `observedNodeNames` y `rankNodeNames` en el JSON. En la ejecución local con `mpirun -np 3` sobre una sola máquina, el valor observado es 1; en el clúster de tres contenedores, son 3 hosts virtuales. Estos nombres identifican nodos virtuales MPI, no computadoras físicas independientes.

## Requisitos previos

- Ubuntu en Dell OptiPlex 7010 con 32 GB de RAM.
- Docker Engine y Docker Compose v2 (`docker compose`, con soporte para `up --wait`).
- Acceso a Internet para la primera construcción de la imagen Debian bookworm.
- Los scripts Linux deben ejecutarse con finales de línea LF; los incluidos en `hpc/scripts/` ya están normalizados.

## Construcción y arranque

Desde la raíz del repositorio:

```bash
cd hpc
cp .env.example .env
./scripts/build.sh
./scripts/up.sh
```

Para cambiar los slots antes de arrancar:

```bash
cd hpc
HPC_MASTER_SLOTS=1 HPC_WORKER1_SLOTS=1 HPC_WORKER2_SLOTS=1 ./scripts/render-hostfile.sh
./scripts/up.sh
```

## Validación

```bash
cd hpc
./scripts/check-dns.sh
./scripts/check-ssh.sh
./scripts/check-versions.sh
./scripts/smoke-test.sh
./scripts/check-placement.sh
```

`check-placement.sh` exige un rank por nodo. Si se aumentan los slots, se debe ajustar `HPC_NP` y la expectativa de distribución.

## Ejecución del motor

```bash
cd hpc
./scripts/run-mpi.sh
./scripts/run-hybrid.sh
./scripts/run-mpi.sh /opt/agrochaco/motor/config/simulacion_villamontes.json
```

Variables útiles:

- `HPC_NP`: número de procesos MPI, por defecto 3.
- `HPC_THREADS`: hilos OpenMP por rank en modalidad híbrida, por defecto 2.
- `HPC_CONFIG`: configuración C++ dentro del contenedor.
- `HPC_OUTPUT`: archivo de salida; por defecto `mpi.json` o `hibrido.json` en `/opt/agrochaco/results`.

Con los valores por defecto, 3 ranks MPI usan 1 CPU por nodo y la modalidad híbrida usa 2 hilos por rank, que coincide con `HPC_CPUS=2.0` y `HPC_CPUS_PER_NODE=2` por contenedor. No usar `mpirun --oversubscribe`: `validar()`, `remote-launch.sh` y `check-placement.sh` rechazan slots o `procesos x hilos` que excedan la cuota por nodo.

## Detención sin pérdida de datos

```bash
cd hpc
./scripts/down.sh
```

El script ejecuta `docker compose down` sin `-v`. Los volúmenes `agrochaco_hpc_private_keys`, `agrochaco_hpc_public_keys` y `agrochaco_hpc_results_data` se conservan. Nunca ejecutar `docker compose down -v` sobre este proyecto si se quieren conservar claves y resultados.

## Recursos ajustables

Editar `hpc/.env`:

```text
HPC_BUILD_PARALLEL=2
HPC_CPUS=2.0
HPC_CPUS_PER_NODE=2
HPC_MEM_LIMIT=1g
HPC_MEM_RESERVATION=512m
HPC_PIDS_LIMIT=256
```

Los límites son por contenedor. Con tres nodos, `HPC_CPUS=2.0` reserva hasta 6 CPUs lógicas. `HPC_CPUS_PER_NODE` debe coincidir con `HPC_CPUS` y con `AGROCHACO_HPC_CPU_UNITS_PER_NODE` del worker. En equipos más pequeños, bajar esos valores junto con `HPC_NP` y `HPC_THREADS` de forma coordinada.

## Diagnóstico

```bash
docker compose -p agrochaco-hpc -f hpc/docker-compose.hpc.yml ps
docker compose -p agrochaco-hpc -f hpc/docker-compose.hpc.yml logs agrochaco-master
docker exec agrochaco-master bash -lc 'cat /opt/agrochaco/config/hostfile'
docker exec -u hpcuser -e HOME=/home/hpcuser agrochaco-master bash -lc 'ssh agrochaco-worker1 hostname'
docker exec agrochaco-worker1 bash -lc 'mpirun --version'
```

Si `check-ssh.sh` falla, revisar los logs de `provision-ssh.sh` en los tres nodos, que las claves públicas estén en `/opt/hpc/public/users` y `/opt/hpc/public/hosts`, y que los workers estén en `agrochaco_hpc_net`. Si `check-placement.sh` falla, revisar slots del hostfile y que `HPC_NP` no supere la suma de slots.

## Integración con FastAPI y el worker asíncrono

La integración FASE 8B ya está implementada. El worker del stack principal puede unirse a `agrochaco_hpc_net` con `docker-compose.hpc-bridge.yml`, sin publicar puertos SSH ni montar el socket Docker.

```bash
cd ..
docker compose -f docker-compose.yml -f docker-compose.hpc-bridge.yml up -d --build
```

`AGROCHACO_MPI_EXECUTION=cluster` envía `mpi` e `hibrido` al clúster mediante `ssh` + `remote-launch`; `local` conserva la ejecución anterior. No existe fallback silencioso. Los detalles, variables, metadatos y comandos de verificación están en `docs/FASE_8B.md`.
