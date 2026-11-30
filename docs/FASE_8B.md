# FASE 8B — Integración HPC con API, worker asíncrono e interfaz

## Alcance

Esta fase conecta el clúster aislado de `hpc/` con el stack principal sin abrir puertos SSH, sin montar el socket Docker y sin degradar silenciosamente una ejecución distribuida a una ejecución local.

- `AGROCHACO_MPI_EXECUTION=local`: comportamiento anterior. Las cuatro modalidades se ejecutan en el worker principal.
- `AGROCHACO_MPI_EXECUTION=cluster`: `mpi` e `hibrido` se ejecutan en el clúster; `secuencial` y `openmp` siguen locales.
- Cualquier otro valor hace fallar la configuración del worker. No hay fallback automático.

## Arranque

Primero el clúster:

```bash
cd hpc
./scripts/build.sh
./scripts/up.sh
./scripts/check-dns.sh
./scripts/check-ssh.sh
./scripts/smoke-test.sh
./scripts/check-placement.sh
```

Luego el stack principal con el override del worker:

```bash
cd ..
docker compose -f docker-compose.yml -f docker-compose.hpc-bridge.yml up -d --build
```

El override hace que `worker` acceda a `agrochaco_hpc_net`, monte el volumen de resultados HPC en `/opt/agrochaco/results`, monte únicamente la clave privada del master como sólo lectura en `/opt/hpc/private`, monte `known_hosts` y claves públicas como sólo lectura y lea `hpc/config/hostfile` desde `/opt/agrochaco/hpc/hostfile`. Define `AGROCHACO_HPC_NODE_KIND=virtual-container`. No publica puertos SSH ni monta `/var/run/docker.sock`.

Para volver a ejecución local, usar `AGROCHACO_MPI_EXECUTION=local docker compose ...` o no aplicar el override.

## Configuración

Variables admitidas por el worker:

| Variable | Valor por defecto del override | Uso |
| --- | --- | --- |
| `AGROCHACO_MPI_EXECUTION` | `cluster` | Activa la ruta distribuida. |
| `AGROCHACO_HPC_MASTER` | `agrochaco-master` | Nodo donde se lanza `mpirun`. |
| `AGROCHACO_HPC_NODES` | master + dos workers | Nodos para SSH y cancelación. |
| `AGROCHACO_HPC_HOSTFILE_LOCAL` | `/opt/agrochaco/hpc/hostfile` | Slots disponibles, leídos por el worker. |
| `AGROCHACO_HPC_HOSTFILE` | `/opt/agrochaco/config/hostfile` | Hostfile reportado en metadatos. |
| `AGROCHACO_HPC_RESULTS_DIR` | `/opt/agrochaco/results` | Configuración, salida y hostfile por job. |
| `AGROCHACO_HPC_PRIVATE_KEY` | `/opt/hpc/private/id_ed25519` | Clave privada montada `:ro`. |
| `AGROCHACO_HPC_KNOWN_HOSTS` | `/opt/hpc/public/known_hosts` | Known_hosts aprovisionado, montado `:ro`. |
| `AGROCHACO_HPC_SSH_USER` | `hpcuser` | Usuario SSH dentro del clúster. |
| `AGROCHACO_HPC_SSH_PORT` | `22` | Puerto SSH interno. |
| `AGROCHACO_HPC_SSH_CONNECT_TIMEOUT` | `10` | Timeout de conexión SSH. |
| `AGROCHACO_HPC_MAX_PROCESSES` | `3` | Límite máximo de ranks por job. |
| `AGROCHACO_HPC_MAX_THREADS` | `2` | Límite de hilos por rank. |
| `AGROCHACO_HPC_MAX_NODES` | `4` | Límite de nodos del clúster. |
| `AGROCHACO_HPC_CPU_UNITS_PER_NODE` | `2` | Presupuesto de CPU por nodo. |
| `AGROCHACO_HPC_NODE_KIND` | `virtual-container` | Naturaleza declarada de los nodos observados. |

La API admite `2`, `3`, `4`, `8` y `16` procesos MPI y hasta 4 nodos; el clúster validado usa 3 procesos y 3 nodos. La validación rechaza slots que excedan la cuota CPU del nodo, distribución imposible de procesos/hilos, nodos que no existen y rutas, claves o `known_hosts` ausentes. El presupuesto es la suma de `min(slots[nodo], cpu_units_per_node)` para los nodos realmente usados, no `slots totales x CPU por nodo`. Ante placement MPI inconsistente: `No se pudo verificar la ubicación MPI; no se intentó ejecución local.` Ante observación MPI incoherente del motor: `El motor no informó nodos observados coherentes; no se aplicaron valores estimados.`

## Flujo de una ejecución distribuida

1. El worker valida el `simulation_id`, construye la configuración C++ y resuelve el modo.
2. `HPCConfig.validar` comprueba slots, nodos, procesos, hilos y presupuesto.
3. `HPCConfig.preparar` escribe en el volumen compartido:
   - `agrochaco_hpc_<uuid.hex>.config.json`
   - `agrochaco_hpc_<uuid.hex>.hostfile`
   - `agrochaco_hpc_<uuid.hex>.result.json`
4. Antes del motor, el worker ejecuta por SSH `mpirun -np <np> --hostfile <hostfile> /opt/agrochaco/bin/mpi_probe` y exige `rank=... size=... host=...` coherente con el plan. Esa sonda es un trabajo MPI separado, registrado como `preflight` y no como evidencia directa de la simulación posterior.
5. El worker ejecuta por SSH un único comando en el master:
   `/opt/agrochaco/bin/remote-launch <job> <np> <hostfile> <engine> <config> <output>`
   En híbrido se añade `<threads>` como último argumento posicional.
6. `remote-launch.sh` valida argumentos, slots, cuota CPU por nodo y `procesos x hilos` antes de ejecutar `mpirun ... env OMP_NUM_THREADS=... AGROCHACO_HPC_JOB_TOKEN=... <engine> ...`, sin `--oversubscribe`.
7. El worker exige que el JSON del motor contenga `observedNodeNames` y `rankNodeNames` coherentes con el plan; si faltan o contradicen `nodesCount`/`mpiProcesses`, falla sin aplicar valores estimados. Luego publica el JSON en `results/simulations/<simulation_id>.json`, persiste los recursos efectivos en `rendimientos` y expone `executionEnvironment` en la API.
8. En timeout, cancelación, pérdida de propiedad o limpieza final se ejecuta `remote-cancel` en los tres nodos y se termina el grupo local del cliente SSH. Los archivos temporales HPC se eliminan.

## Metadatos expuestos

`executionEnvironment` incluye:

- `mode`: `local` o `distributed`.
- `requested`: procesos, hilos y nodos pedidos por la API.
- `planned`: procesos, hilos, nodos, slots, `cpuBudget` y distribución por nodo aceptada por `validar()`.
- `preflight`: resultado de `mpi_probe`, con `source: "mpi_probe_preflight"` e `isSimulationEvidence: false`.
- `observed`: `placementObserved`, `consistent`, `hosts`, `ranks`, `source: "motor"`, `identitySource` y `nodeKind`, obtenidos de la propia ejecución del motor.
- `effective.nodes` y `nodeCount` sólo se llenan con hosts observados por el motor; sin esa evidencia quedan vacíos, en `1` y con `nodeCountSource: "sin-evidencia"`.
- `master`, `hostfile` e `ssh`, con `exposedPorts: false` y `dockerSocket: false`.

La API también devuelve `executionResources` con los valores persistidos cuando no está disponible el JSON de detalle. El frontend muestra el modo y la granularidad efectiva en la tarjeta de rendimiento de resultados.

No se agregaron columnas ni migraciones: los recursos se guardan en los campos existentes `Rendimiento.procesos`, `hilos` y `nodos`. Procesos e hilos se derivan del plan validado; `nodos` se deriva de `observedNodeNames` del motor y nunca de la sonda previa, del hostfile ni de la solicitud sin evidencia. El motor reporta `nodesCount` según los nombres únicos devueltos por `MPI_Get_processor_name`.

## Pruebas y verificación

Sin Docker, PostgreSQL ni SSH reales:

```bash
python -m unittest discover -s hpc/tests -p 'test_hpc_config.py'
python -m unittest discover -s backend/tests_unit -p 'test_hpc_integration.py'
python -m py_compile backend/app/services/hpc_service.py backend/app/services/motor_service.py backend/app/workers/simulation_worker.py backend/app/api/simulations.py
git diff --check
git check-attr eol -- hpc/scripts/remote-launch.sh hpc/scripts/rank-wrapper.sh hpc/scripts/remote-cancel.sh
```

Las pruebas unitarias usan mocks para comandos SSH, cancelación por nodo, errores de configuración, timeout, conservación del resultado y persistencia de recursos efectivos. No ejecutan `mpirun`, no abren conexiones SSH y no requieren PostgreSQL.

En Ubuntu, después del arranque real, ejecutar además:

```bash
python -m unittest discover -s backend/tests -p 'test_*.py'
python motor/tests/run_equivalence_7b3.py
./hpc/scripts/check-placement.sh
```

No se hicieron commit ni push en esta fase.
