# AgroChaco 🌽
## Simulador paralelo y distribuido de balance hídrico para el Gran Chaco boliviano

**Universidad Autónoma Juan Misael Saracho**  
**Facultad de Recursos Naturales y Tecnología**  
**Ingeniería Informática**  
**Materia:** TEL420 – Sistemas Paralelos

**Integrantes:**
- Nayeli Escalante Gudiño
- Ely Aguilar Jiménez
- Jhulenka Magne Jiménez

**Gestión:** 2026  
**Ubicación:** Yacuiba, Tarija, Bolivia

---

## 1. Descripción del proyecto

AgroChaco es un sistema de simulación agrícola diseñado para analizar el balance hídrico y el estrés hídrico del cultivo de maíz (Zea mays) en diferentes escenarios climáticos del Gran Chaco boliviano.

El proyecto integra un motor computacional desarrollado en C++17 que permite ejecutar simulaciones mediante cuatro modalidades:

- **Secuencial:** ejecución de referencia utilizando un solo flujo de ejecución.
- **OpenMP:** paralelización mediante memoria compartida y múltiples hilos.
- **MPI:** distribución del dominio de cálculo entre diferentes procesos y nodos.
- **Híbrido:** combinación de MPI y OpenMP.

El sistema incorpora una interfaz web React, una API FastAPI, persistencia PostgreSQL y ejecución asíncrona mediante workers y contenedores Docker.

El objetivo académico principal es estudiar el comportamiento, la aceleración y la eficiencia de diferentes técnicas de paralelismo.

## 2. Objetivos

### Objetivo general

Desarrollar e integrar un simulador paralelo y distribuido que permita analizar el balance hídrico del cultivo de maíz en el Gran Chaco, evaluando el rendimiento de distintas arquitecturas de computación paralela.

### Objetivos específicos

- Implementar un modelo de balance hídrico en C++17.
- Desarrollar una versión secuencial como referencia.
- Aplicar paralelismo mediante OpenMP.
- Distribuir cálculos mediante MPI.
- Integrar una arquitectura híbrida MPI + OpenMP.
- Evaluar Speedup y eficiencia paralela.
- Implementar una infraestructura HPC contenerizada.
- Persistir resultados y métricas experimentales en PostgreSQL.
- Verificar la equivalencia numérica entre los motores.

## 3. Arquitectura del sistema

La arquitectura general está compuesta por los siguientes componentes:

| Componente | Tecnología | Responsabilidad |
|---|---|---|
| Interfaz web | React, TypeScript, Vite | Interacción con el usuario |
| API | Python, FastAPI | Servicios y operaciones |
| Base de datos | PostgreSQL 16 | Persistencia de información |
| Motor científico | C++17 | Simulación agrícola |
| Paralelismo compartido | OpenMP | Distribución entre hilos |
| Paralelismo distribuido | OpenMPI | Comunicación entre procesos |
| Ejecución híbrida | MPI + OpenMP | Paralelismo combinado |
| Infraestructura | Docker y Docker Compose | Contenedores y servicios |

### Flujo de ejecución

1. El usuario configura una simulación desde React.
2. FastAPI recibe y valida los parámetros.
3. PostgreSQL almacena la configuración y el trabajo.
4. Un worker administra la ejecución.
5. El motor C++17 procesa la simulación.
6. Los resultados y las métricas se registran.
7. La API devuelve la información a la interfaz.

## 4. Arquitectura de paralelismo

### 4.1. Ejecución secuencial

Representa la implementación de referencia. Procesa las celdas de la malla espacial de forma secuencial y permite comparar la equivalencia y los tiempos de las demás modalidades.

### 4.2. OpenMP

Utiliza memoria compartida para distribuir el procesamiento de las celdas entre múltiples hilos.

Se emplean directivas como:

```cpp
#pragma omp parallel for schedule(static) \
    reduction(+:totalMoisture,totalCwsi)
```

La planificación estática distribuye las iteraciones entre los hilos.

### 4.3. MPI

Utiliza memoria distribuida y comunicación entre procesos.

El dominio espacial se divide en particiones:

```cpp
start = (total * rank) / processes;
end = (total * (rank + 1)) / processes;
```

Cada proceso calcula una sección de la malla y posteriormente participa en operaciones colectivas para obtener resultados globales.

Entre las operaciones utilizadas se encuentran:

- MPI_Comm_rank
- MPI_Comm_size
- MPI_Allreduce
- MPI_Allgather
- MPI_Bcast
- MPI_Barrier

### 4.4. Arquitectura híbrida

Combina MPI para distribuir el trabajo entre procesos y OpenMP para paralelizar el procesamiento dentro de cada proceso.

Su finalidad es aprovechar simultáneamente el paralelismo distribuido y el paralelismo de memoria compartida.

## 5. Infraestructura HPC

La infraestructura utiliza tres nodos virtuales:

| Nodo | Función |
|---|---|
| agrochaco-master | Coordinación y ejecución principal |
| agrochaco-worker1 | Procesamiento distribuido |
| agrochaco-worker2 | Procesamiento distribuido |

Los nodos se comunican mediante una red interna Docker, resolución de nombres y SSH.

La distribución de procesos MPI se configura mediante un hostfile.

La infraestructura de referencia se basa en una estación de trabajo Dell OptiPlex 7010 con 32 GB de RAM. Las asignaciones efectivas de recursos deben distinguirse de los límites previstos en la configuración.

## 6. Modelo matemático y simulación

El sistema utiliza un modelo simplificado de balance hídrico para representar la evolución diaria del agua disponible en el suelo.

Se consideran variables como:

- Precipitación.
- Evapotranspiración potencial (ET0).
- Evapotranspiración del cultivo (ETc).
- Humedad del suelo.
- Capacidad de campo.
- Punto de marchitez permanente.
- Profundidad radicular.
- Coeficientes de cultivo.
- Estrés hídrico (CWSI).

La evapotranspiración del cultivo se calcula mediante:

\[
ET_c=ET_0 \times K_c
\]

El balance hídrico considera las entradas y salidas de agua del suelo:

\[
\Delta S=P-ET_a-D
\]

Donde:

- \(P\): precipitación.
- \(ET_a\): evapotranspiración real.
- \(D\): drenaje profundo.
- \(\Delta S\): variación del almacenamiento de agua.

El motor utiliza parámetros agronómicos y escenarios climáticos deterministas. No debe confundirse el generador climático sintético con datos meteorológicos observados en tiempo real.

## 7. Resultados experimentales

### 7.1. Configuración del laboratorio

La evaluación experimental de laboratorio utilizó:

| Parámetro | Valor |
|---|---:|
| Filas | 300 |
| Columnas | 300 |
| Celdas | 90.000 |
| Duración | 120 días |
| Repeticiones | 5 |
| Calentamiento | 1 ejecución |

Se compararon seis configuraciones.

### 7.2. Resultados de rendimiento

Los siguientes valores corresponden a las medianas del tiempo de cómputo registradas en el benchmark de laboratorio.

| Motor | Procesos | Hilos | Mediana (s) | Speedup | Eficiencia (%) |
|---|---:|---:|---:|---:|---:|
| Secuencial | 1 | 1 | 0.115506 | 1.0000 | 100.00 |
| OpenMP | 1 | 2 | 0.057365 | 2.0135 | 100.68 |
| MPI | 2 | 1 | 0.057746 | 2.0003 | 100.01 |
| MPI | 3 | 1 | 0.040005 | 2.8873 | 96.24 |
| Híbrido | 2 | 2 | 0.039458 | 2.9273 | 73.18 |
| Híbrido | 3 | 2 | 0.042004 | 2.7499 | 45.83 |

La mayor aceleración de cómputo registrada fue de aproximadamente **2.93×**, correspondiente a la configuración híbrida de dos procesos y dos hilos.

Las eficiencias ligeramente superiores al 100 % se consideran posibles efectos del ruido experimental y no una demostración de superlinealidad física.

Los tiempos de pared y los tiempos de cómputo se analizan por separado debido a los costes de comunicación, SSH y arranque de procesos distribuidos.

### 7.3. Evidencias experimentales

Los resultados detallados se conservan en:

```text
benchmarks/evidence/laboratorio-final/
```

Entre los archivos de evidencia se encuentran:

- report.json
- resumen.json
- resumen.csv
- mediciones.csv
- equivalencia.csv
- plan.json

## 8. Benchmark y reproducibilidad

AgroChaco incorpora herramientas para automatizar la evaluación experimental.

### Archivos principales

```text
benchmarks/
├── benchmark_core.py
├── config/
│   ├── benchmark_laboratorio.json
│   └── benchmark_matrix.json
├── run_benchmark.py
├── summarize_benchmarks.py
├── scripts/
│   └── generate_frontend_benchmark.py
└── tests/
    └── test_benchmark_core.py
```

### Consultar el plan de ejecución

Desde la raíz del repositorio:

```bash
python3 benchmarks/run_benchmark.py \
  --matrix benchmarks/config/benchmark_laboratorio.json \
  --profile quick \
  --mode cluster \
  --scaling strong \
  --dry-run
```

### Ejecutar el benchmark de laboratorio

En un entorno Linux/WSL con los motores y la infraestructura configurados:

```bash
python3 benchmarks/run_benchmark.py \
  --matrix benchmarks/config/benchmark_laboratorio.json \
  --profile quick \
  --mode cluster \
  --scaling strong
```

### Generar resúmenes

```bash
python3 benchmarks/summarize_benchmarks.py \
  --report results/fase9/full-cluster \
  --time-basis compute
```

La ruta del informe debe corresponder al directorio real de la ejecución.

Los benchmarks incluyen validación de equivalencia numérica. Una ejecución que no supera esa validación no debe utilizarse para conclusiones de rendimiento.

## 9. Instalación y despliegue

### Requisitos generales

- Git.
- Docker Desktop o Docker Engine.
- Docker Compose.
- Linux o WSL 2 para las pruebas HPC.
- GCC/G++ compatible con C++17.
- CMake.
- OpenMP.
- OpenMPI.
- Python 3.
- Node.js y npm.
- PostgreSQL 16, si se utiliza fuera de Docker.

### Scripts de despliegue

El repositorio incluye scripts para Windows y Linux:

```text
scripts/deploy/
├── backup.ps1
├── backup.sh
├── build.ps1
├── build.sh
├── common.ps1
├── common.sh
├── doctor.ps1
├── doctor.sh
├── down.ps1
├── down.sh
├── migrate.ps1
├── migrate.sh
├── preflight.ps1
├── preflight.sh
├── up.ps1
├── up.sh
└── verify_post_merge.py
```

En Linux/WSL, desde la raíz del repositorio, se pueden utilizar los scripts correspondientes:

```bash
bash scripts/deploy/doctor.sh
bash scripts/deploy/preflight.sh
bash scripts/deploy/build.sh
bash scripts/deploy/up.sh
bash scripts/deploy/migrate.sh
```

En Windows PowerShell:

```powershell
.\scripts\deploy\doctor.ps1
.\scripts\deploy\preflight.ps1
.\scripts\deploy\build.ps1
.\scripts\deploy\up.ps1
.\scripts\deploy\migrate.ps1
```

Los scripts comprueban el entorno, preparan la construcción, levantan los servicios y gestionan las migraciones. Deben revisarse sus requisitos y variables de entorno antes de ejecutarlos.

**Importante:** la reproducibilidad desde un clon limpio todavía no está verificada. Los comandos anteriores documentan el flujo de despliegue, pero no constituyen por sí solos una prueba de instalación reproducible en otra máquina.

## 10. Pruebas de validación

El proyecto incorpora pruebas para el motor, la API, la persistencia y el benchmark.

### Backend

```bash
cd backend
source venv/bin/activate
pytest tests/ -q
```

### Motor C++

```bash
cmake --build build -j4
ctest --test-dir build --output-on-failure
```

### Frontend

```bash
cd frontend
npm test
npm run build
```

### Pruebas del benchmark

```bash
python3 -m unittest discover \
  -s benchmarks/tests \
  -p 'test_benchmark_core.py' -v
```

Estas instrucciones describen las pruebas disponibles; los resultados deben obtenerse ejecutándolas en el entorno correspondiente.

## 11. Estructura general del repositorio

```text
AgroChaco/
├── backend/
│   ├── app/
│   ├── alembic/
│   ├── tests/
│   └── requirements.txt
├── frontend/
│   ├── src/
│   ├── tests/
│   └── package.json
├── motor/
│   ├── include/
│   ├── src/
│   ├── tests/
│   ├── config/
│   └── CMakeLists.txt
├── benchmarks/
│   ├── config/
│   ├── evidence/
│   ├── scripts/
│   ├── tests/
│   ├── benchmark_core.py
│   ├── run_benchmark.py
│   └── summarize_benchmarks.py
├── hpc/
├── infrastructure/
├── scripts/
│   └── deploy/
├── docs/
└── README.md
```

La estructura representa las áreas principales del proyecto; algunos archivos y directorios adicionales se mantienen en el repositorio.

## 12. Alcances y limitaciones

- Los escenarios climáticos utilizados son deterministas y sintéticos.
- Los resultados del modelo representan simulaciones y no mediciones directas de campo.
- Las métricas de rendimiento dependen del hardware y de la configuración del entorno.
- El tiempo de pared de MPI incluye costes de comunicación y arranque.
- La validación de escalabilidad débil debe mantenerse separada de los resultados de escalabilidad fuerte.
- La reproducibilidad completa desde un clon limpio permanece pendiente de verificación.
- Los resultados experimentales deben interpretarse dentro de las condiciones documentadas del laboratorio.

## 13. Documentación y evidencias

La documentación técnica complementaria se encuentra en:

```text
docs/
```

Los informes de avance y cierre describen la evolución de la arquitectura, la implementación y la validación.

Los resultados experimentales se conservan en:

```text
benchmarks/evidence/laboratorio-final/
```

## 14. Referencias tecnológicas

- OpenMP Architecture Review Board. OpenMP Application Programming Interface.
- MPI Forum. MPI: A Message-Passing Interface Standard.
- ISO/IEC. C++ Programming Language Standard.
- Docker Documentation. Docker Engine and Docker Compose.
- PostgreSQL Global Development Group. PostgreSQL Documentation.
- Python Software Foundation. Python Documentation.
- React Documentation.
- FastAPI Documentation.

---

**AgroChaco — TEL420 Sistemas Paralelos**  
Universidad Autónoma Juan Misael Saracho  
Yacuiba, Tarija, Bolivia — 2026
