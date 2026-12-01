# FASE 38 — Auditoría Integral de Catálogos Agrícolas y Geográficos

**Proyecto:** AgroChaco
**Rama:** `audit/integracion-final`
**Alcance:** Auditoría de coherencia entre frontend (`frontend/`), backend (`backend/`), base de datos PostgreSQL (`backend/app/models/`, `backend/alembic/`, `backend/app/db/`) y motor científico C++17 (`motor/`), correspondiente a las subfases **38A, 38B, 38C, 38D y 38E**.

> [!IMPORTANT]
> Este documento reporta únicamente datos, fórmulas, identificadores, rutas y comportamientos verificados directamente en el código fuente del repositorio. No se modificaron fórmulas científicas, parámetros agronómicos ni registros de PostgreSQL.

---

## 1. Inventario General de Catálogos

| Catálogo | Registros | Ubicación Frontend | Ubicación Backend / BD | Ubicación Motor C++ | Estado de administración |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **Zonas geográficas** | **6** | `frontend/src/services/mockData.ts` (`GRAN_CHACO_ZONES`), `frontend/src/types/index.ts`, `NewSimulation.tsx`, `Dashboard.tsx`, `History.tsx` | `Zone` (`Literal`) y `department` (`Literal`) en `backend/app/api/simulations.py`; guardado en `parametros.configuracion_json` (JSONB) | `GranChacoZoneId` en `motor/include/agrochaco/types.hpp`, `zoneToString`/`stringToZone` en `motor/src/common.cpp`, `ZONES` en `motor/src/agronomic_data.cpp` | Estático en código (sin CRUD ni tabla catálogo) |
| **Tipos de suelo** | **4** | `frontend/src/services/mockData.ts` (`SOIL_INFOS`), `frontend/src/types/index.ts`, `NewSimulation.tsx`, `Results.tsx`, `History.tsx` | `SoilType` (`Literal`) y `SOIL_WATER_CAPACITY_MAP` en `simulations.py`; `SOIL_WATER_LIMITS` y `CheckConstraint` en `backend/app/models/parametro.py`; migración `004_humedad_inicial_pmp_cc.py` | `SoilType` en `types.hpp`, `soilToString`/`stringToSoil` en `common.cpp`, `SOILS` en `agronomic_data.cpp`, balance en `motor/src/soil_model.cpp` | Estático en código y restricción `CHECK` SQL (sin CRUD) |
| **Variedades de maíz** | **4** | `frontend/src/services/mockData.ts` (`CORN_VARIETIES`), `frontend/src/types/index.ts`, `NewSimulation.tsx`, `Results.tsx`, `History.tsx` | `CornVariety` (`Literal`) en `simulations.py`; guardado en `parametros.configuracion_json` (JSONB) | `CornVarietyId` en `types.hpp`, `varietyToString`/`stringToVariety` en `common.cpp`, `CORN_VARIETIES` y `getPhenology` en `agronomic_data.cpp`, `motor/src/crop_model.cpp` | Estático en código (sin CRUD ni tabla catálogo) |
| **Escenarios de sequía y proyección** | **4** | `DROUGHT_SCENARIOS` en `frontend/src/services/mockData.ts`, `DroughtScenario` en `types/index.ts`, `NewSimulation.tsx`, `Results.tsx`, `History.tsx` | `DroughtScenario` (`Literal`) en `simulations.py`; columna `simulaciones.escenario` y `parametros.configuracion_json` | `DroughtScenario` en `types.hpp`, `scenarioToString`/`stringToScenario` en `common.cpp`, `getDailyClimate` en `agronomic_data.cpp` | Estático en código (sin CRUD ni tabla catálogo) |

---

## 2. FASE 38A — Auditoría de Zonas Geográficas

### 2.1 Inventario completo (6 registros)

| ID (`zone`) | Nombre (`name` / `zoneName`) | Departamento | Latitud | Longitud | Altitud | Lluvia anual ref. (mm) | Temp. media ref. (°C) | Suelo defecto ref. | Riesgo ref. | Superficie ref. (ha) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- | :---: |
| `yacuiba` | Yacuiba | Tarija | -22.0167 | -63.6833 | No modelada | 780 | 31.4 | Franco-arenoso | `severo` | 24 500 |
| `villamontes` | Villa Montes | Tarija | -21.2592 | -63.4694 | No modelada | 620 | 34.8 | Arenoso | `critico` | 18 200 |
| `charagua` | Charagua Iyambae | Santa Cruz | -19.7892 | -63.2083 | No modelada | 590 | 33.1 | Franco-arcilloso | `severo` | 32 000 |
| `machareti` | Macharetí | Chuquisaca | -20.8033 | -63.3644 | No modelada | 540 | 33.9 | Franco-arenoso | `critico` | 14 800 |
| `carapari` | Caraparí | Tarija | -21.8267 | -63.7433 | No modelada | 890 | 28.5 | Franco | `moderado` | 11 500 |
| `boyuibe` | Boyuibe | Santa Cruz | -20.4317 | -63.2831 | No modelada | 610 | 32.2 | Arenoso | `moderado` | 9 400 |

### 2.2 Coherencia de identificadores y campos
- **Identificadores (`zone`)**: Los 6 identificadores (`yacuiba`, `villamontes`, `carapari`, `charagua`, `machareti`, `boyuibe`) coinciden exactamente entre `frontend/src/types/index.ts`, `frontend/src/services/mockData.ts`, `backend/app/api/simulations.py` (`Zone`) y `motor/src/common.cpp` (`stringToZone` / `zoneToString`).
- **Coordenadas y atributos**: Los valores de `latitude`, `longitude`, `annualRainfallMm`, `averageTempC`, `soilDefault`, `currentRisk` y `activeHectares` son idénticos entre `GRAN_CHACO_ZONES` (`mockData.ts`) y `ZONES` (`motor/src/agronomic_data.cpp`).
- **Altitud**: No existe campo de altitud en ninguna capa (`GranChacoZone`, `GranChacoZoneInfo`, ni en la ecuación de $ET_0$). La única mención histórica (`"Yacuiba (600 msnm)"`) correspondía a texto informativo de ayuda en el módulo eliminado `Settings.tsx`.
- **Uso real en el motor C++**: `AgronomicData::getDailyClimate` utiliza únicamente `zone.averageTempC` y `zone.annualRainfallMm`. Los campos `latitude`, `longitude`, `soilDefault`, `currentRisk` y `activeHectares` no intervienen en el cálculo numérico.
- **Inconsistencia detectada y corregida (presentación)**: En `frontend/src/pages/History.tsx`, el filtro de zonas mostraba `"Charagua (Santa Cruz)"` en lugar de `"Charagua Iyambae (Santa Cruz)"`. Se unificó utilizando `GRAN_CHACO_ZONES`.
- **Inconsistencia arquitectónica observada (sin modificación en esta fase)**:
  1. `SimulationCreate` en `simulations.py` valida `zone` y `department` de forma independiente, permitiendo combinaciones cruzadas (por ejemplo `zone="yacuiba"` con `department="Santa Cruz"` o un `zoneName` arbitrario), y el motor acepta el `zone` numérico ignorando discrepancias en `zoneName`/`department`.
  2. `NewSimulation.tsx` no sincroniza automáticamente `soilType` con `zone.soilDefault` (que además está almacenado como texto descriptivo `"Franco-arenoso"` en vez de `SoilType`), manteniendo por defecto `franco_arenoso`.

### 2.3 Procedencia y clasificación de datos climáticos asociados
- **Datos reales documentados**: No existen series meteorológicas reales observadas en el repositorio (`csv`, `json`, `netcdf`) asociadas a las estaciones mencionadas.
- **Datos de referencia estáticos**: Coordenadas aproximadas de cabeceras municipales del Gran Chaco boliviano, precipitación media anual de referencia, temperatura base y superficie agrícola referencial embebidas en código (`mockData.ts` y `agronomic_data.cpp`). No incluyen cita de estación específica, periodo de registro ni metadatos de altitud.
- **Datos sintéticos**:
  - `AgronomicData::getDailyClimate` (`motor/src/agronomic_data.cpp:264-304`) genera una $ET_0$ diaria determinista mediante onda senoidal (`4.5 + sin(day / 18.0) * 1.5 + (temperature - 30.0) * 0.12`, con cota inferior `3.0 mm/día`) y un calendario fijo de 6 eventos de lluvia (días `4, 18, 32, 60, 78, 102`) ponderados por `zone.annualRainfallMm / 650.0`.
  - Los registros semilla en `backend/app/db/seeds.py` incluyen nombres de archivos y estaciones (`Estación Meteorológica SENAMHI Yacuiba`, `clima_historico_yacuiba_2000_2023.csv`, etc.) con hashes hexadecimales repetitivos de demostración (`es_demo = True`); dichos archivos no existen en el repositorio.

---

## 3. FASE 38B — Auditoría de Tipos de Suelo

### 3.1 Inventario completo (4 registros)

| ID (`soilType`) | Etiqueta (`label`) | Capacidad de Campo CC (% vol.) | Punto de Marchitez PMP (% vol.) | Agua útil (`availableWaterMmPerM`) | Umbral backend (`umbral_hidrico`) | Rango permitido `initialMoisturePercent` (%) | Saturación ($\theta_{sat}$) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `franco_arenoso` | Franco-Arenoso (Típico Chaco Central) | 18.5 | 8.2 | 103.0 mm/m | 51.50 | `[8.20, 18.50]` | No definida |
| `franco_arcilloso` | Franco-Arcilloso (Aluvial Pilcomayo) | 31.0 | 17.5 | 135.0 mm/m | 67.50 | `[17.50, 31.00]` | No definida |
| `arenoso` | Arenoso (Dunas paleo eólicas de Charagua) | 12.0 | 4.8 | 72.0 mm/m | 36.00 | `[4.80, 12.00]` | No definida |
| `franco` | Franco Equilibrado (Pie de Monte) | 24.0 | 11.0 | 130.0 mm/m | 65.00 | `[11.00, 24.00]` | No definida |

### 3.2 Coherencia hidráulica, unidades y validación cruzada
- **Identificadores**: Los 4 identificadores (`franco_arenoso`, `franco_arcilloso`, `arenoso`, `franco`) coinciden exactamente en `frontend` (`SOIL_INFOS`), `backend` (`SoilType` Literal, `SOIL_WATER_LIMITS`, `SOIL_WATER_CAPACITY_MAP`), PostgreSQL (`chk_parametros_agua_inicial` en `parametro.py` y migración `004_humedad_inicial_pmp_cc.py`) y motor C++ (`stringToSoil`, `SOILS`).
- **Coherencia aritmética CC / PMP / Agua útil**:
  - En los 4 tipos de suelo se cumple $CC > PMP$.
  - El agua útil por metro de perfil cumple exactamente $\text{Agua útil (mm/m)} = (CC - PMP) \times 10$:
    - `franco_arenoso`: $(18.5 - 8.2) \times 10 = 103\text{ mm/m}$
    - `franco_arcilloso`: $(31.0 - 17.5) \times 10 = 135\text{ mm/m}$
    - `arenoso`: $(12.0 - 4.8) \times 10 = 72\text{ mm/m}$
    - `franco`: $(24.0 - 11.0) \times 10 = 130\text{ mm/m}$
  - La humedad se interpreta como porcentaje volumétrico (%). En `soil_model.cpp`, para una profundidad radicular $Z_r$ (m), se convierte mediante $(\theta / 100) \times (Z_r \times 1000)\text{ mm}$.
- **Saturación ($\theta_{sat}$)**: No existe parámetro de saturación en el modelo. `soil_model.cpp` toma `fieldCapacity` como cota máxima de almacenamiento (`waterMaxMm`); cualquier exceso de infiltración sobre CC pasa directamente a `deepDrainage`, y `ConfigValidator::validate` junto con `SoilModel::updateCellMoisture` rechazan humedades iniciales mayores a CC (no se admite condición inicial entre CC y saturación).
- **Fracción de agotamiento ($p$)**: `soil_model.cpp:79` fija `depletionFraction = 0.50` de forma uniforme para los cuatro suelos y cualquier demanda $ET_c$.
- **Inconsistencias detectadas y corregidas (presentación)**:
  - `History.tsx` y `Results.tsx` mostraban el identificador técnico (`franco_arenoso`) en lugar de la etiqueta legible del catálogo. Se corrigió mediante `soilLabel()`.
- **Fuentes y limitaciones**: No hay ensayos edafológicos de laboratorio del Gran Chaco citados en el código; los valores responden a rangos texturales referenciales estándar y el modelo hidrológico es mono-capa sin escorrentía superficial (`surfaceRunoffMm = null`) ni flujo lateral entre celdas.

---

## 4. FASE 38C — Auditoría de Variedades de Maíz

### 4.1 Inventario completo (4 registros)

| ID (`cornVariety`) | Nombre (`name`) | Ciclo (`cycleDays`, días) | Rendimiento potencial (`potentialYieldTnHa`, tn/ha) | Resistencia a sequía (informativa) | Etapa crítica declarada (informativa) |
| :--- | :--- | :---: | :---: | :--- | :--- |
| `chaco_01_criollo` | Chaco 01 Criollo Blanco | 125 | 3.8 | Muy Alta | Floración (R1) - Alta rusticidad radicular |
| `iniaf_h1` | INIAF H1 Chaqueño | 120 | 5.4 | Alta | Espigamiento a llenado de grano (R1-R3) |
| `dekalb_7088` | Dekalb DKB 7088 | 115 | 6.8 | Media | Panoja y fecundación |
| `pioneer_30f35` | Pioneer 30F35 VyR | 118 | 6.1 | Alta | Floración femenina (R1) |

### 4.2 Parámetros fenológicos, $K_c$, $K_y$ y profundidad radicular
- **Identificadores**: Coinciden exactamente (`chaco_01_criollo`, `iniaf_h1`, `dekalb_7088`, `pioneer_30f35`) entre frontend, backend (`CornVariety` Literal) y motor C++ (`stringToVariety`, `CORN_VARIETIES`).
- **Fenología real implementada en el motor (`AgronomicData::getPhenology`, `motor/src/agronomic_data.cpp:181-228`)**:
  - Se divide en **5 etapas** según `frac = day / cycleDays`:
    1. `frac <= 0.15`: *Emergencia (VE - V2)* — `Kc = 0.40`, `Ky = 0.20`.
    2. `0.15 < frac <= 0.38`: *Desarrollo Vegetativo (V6 - V12)* — `Kc = 0.40 + ((frac - 0.15)/0.23) * (0.80 - 0.40)` (rango `0.40` a `0.80`), `Ky = 0.40`.
    3. `0.38 < frac <= 0.58`: *Floración y Polinización (R1)* — `Kc = 1.20`, `Ky = 1.25`, `isCritical = true`.
    4. `0.58 < frac <= 0.80`: *Llenado de Grano (R2 - R4)* — `Kc = 1.05`, `Ky = 0.50`.
    5. `frac > 0.80`: *Maduración Fisiológica (R6)* — `Kc = max(0.55, 1.05 - ((frac - 0.80)/0.20) * (1.05 - 0.60))`, `Ky = 0.20`.
- **Profundidad radicular ($Z_r$)**: En `CropModel::calculateRootDepth` (`motor/src/crop_model.cpp:8-24`), crece linealmente de `0.25 m` a `1.00 m` durante la primera mitad del ciclo (`frac <= 0.50`) y se mantiene constante en `1.00 m` para el resto del ciclo, sin variación entre variedades.
- **Uso real de atributos varietales**: En `CropModel::calculateYieldLoss` (`crop_model.cpp:42`), el parámetro `variety` no altera la pérdida relativa (`(void)variety;`) tras haberse eliminado los multiplicadores heurísticos (`0.85`, `0.95`, `1.05`). Por tanto, la variedad afecta únicamente `cycleDays` y `potentialYieldTnHa`, mientras que `droughtResistance` y `criticalStage` son metadatos descriptivos.
- **Inconsistencias detectadas**:
  1. **Presentación corregida**: `History.tsx` y `Results.tsx` mostraban `cornVariety` crudo (`chaco_01_criollo`) en vez del nombre legible (`Chaco 01 Criollo Blanco`). Se corrigió con `varietyLabel()`. Además, en `NewSimulation.tsx` se añadió nota aclaratoria sobre el carácter informativo de la rusticidad varietal.
  2. **Observación en código de soporte (sin alteración científica)**:
     - En `mockData.ts`, la constante exportada no renderizada `SCIENTIFIC_CONSTANTS.cornKcStages` define 4 etapas fijas de 120 días que difieren de las 5 etapas reales de `agronomic_data.cpp` y `executionPresentation.ts`.
     - En `agronomic_data.cpp:198-200`, el comentario indica interpolación de `Kc` entre `0.40` y `1.20`, pero el código interpola entre `0.40` y `0.80`, produciendo un salto discreto de `0.80` a `1.20` al ingresar a `R1` (`frac > 0.38`).
     - En `simulations.py:202`, el fallback de serialización usa `chaco_01_criollo` cuando falta en JSON, mientras `motor_service.py:459` usa `iniaf_h1` al construir la entrada del motor.

---

## 5. FASE 38D — Auditoría de Escenarios de Sequía y Proyección

### 5.1 Inventario completo (4 registros)

| ID (`droughtScenario`) | Modificador Temp. (`agronomic_data.cpp`) | Multiplicador Precipitación | Multiplicador $ET_0$ | Regla adicional en motor | Etiqueta UI corregida (`NewSimulation.tsx` / `mockData.ts`) |
| :--- | :---: | :---: | :---: | :--- | :--- |
| `historico` | `+0.0 °C` | `× 1.00` | `× 1.00` | Ninguna | Histórico base referencial (modelo sintético determinista) |
| `moderado_ssp245` | `+1.5 °C` | `× 0.75` | `× 1.10` | Ninguna | Sequía moderada tipo SSP2-4.5 (+1.5 °C, lluvia ×0.75) |
| `extremo_ssp585` | `+3.2 °C` | `× 0.45` | `× 1.25` | Ninguna | Sequía severa tipo SSP5-8.5 (+3.2 °C, lluvia ×0.45) |
| `sequia_recente_2023` | `+2.8 °C` | `× 0.50` | `× 1.20` | Día 60: precipitación forzada a `2.0 mm` | Sequía extrema tipo evento 2023 (+2.8 °C, lluvia ×0.50) |

### 5.2 Diferenciación científica e inconsistencias encontradas
- **Diferencia entre escenarios sintéticos inspirados en SSP y proyecciones climáticas oficiales**:
  - Ninguno de los cuatro escenarios consume series históricas diarias de SENAMHI ni proyecciones climáticas regionales/downscaled de modelos CMIP6 (IPCC).
  - Todos se implementan mediante perturbaciones escalares fijas sobre un generador meteorológico determinista sintético en `AgronomicData::getDailyClimate`.
- **Inconsistencias de presentación detectadas y corregidas**:
  1. **Discrepancia numérica en `extremo_ssp585`**: La etiqueta anterior en `NewSimulation.tsx` indicaba `+3.0°C`, mientras el motor C++ aplica `+3.2 °C`. Se corrigió a `+3.2 °C`.
  2. **Afirmaciones no respaldadas por datos**: Las etiquetas anteriores (`"Histórico Normal (Promedios SENAMHI 1991-2020)"`, `"CMIP6 SSP2-4.5..."`, `"CMIP6 SSP5-8.5..."`, `"Sequía Extrema Reciente (Evento histórico 2023)"`) presentaban modelos sintéticos como datos oficiales observados o salidas CMIP6. Se reescribieron las etiquetas y se agregó una nota discreta explícita en `NewSimulation.tsx`.
  3. **Centralización y etiquetas en vistas de consulta**: Se centralizó `DROUGHT_SCENARIOS` y `scenarioLabel()` en `mockData.ts` para mostrar nombres descriptivos en `Results.tsx` e `History.tsx` en lugar de códigos crudos.
- **Observación conservada por compatibilidad**: El identificador `sequia_recente_2023` presenta un error ortográfico heredado (`recente` en lugar de `reciente`), pero coincide exactamente entre frontend, backend, semillas y motor C++; modificarlo rompería compatibilidad hacia atrás con registros almacenados.

---

## 6. FASE 38E — Requerimientos, Capacidades CRUD y Criterios de Aceptación

### 6.1 Soporte real actual de creación, edición, eliminación o desactivación de catálogos
**Resultado de la inspección:** **Inexistente.** No existe soporte en base de datos, API FastAPI ni interfaz frontend para crear, editar, eliminar o desactivar registros de zonas geográficas, tipos de suelo, variedades de maíz o escenarios de sequía.

- **Funcionalidades implementadas:**
  - Lectura estática de catálogos en frontend (`mockData.ts`) para poblar formularios (`NewSimulation.tsx`), tarjetas de referencia (`Dashboard.tsx`), filtros (`History.tsx`) y etiquetas legibles (`Results.tsx`, `History.tsx`).
  - Validación estricta de identificadores cerrados (`Literal`) en FastAPI (`simulations.py`) y de rango físico `[PMP, CC]` por tipo de suelo en backend (`parametro.py`), PostgreSQL (`chk_parametros_agua_inicial`) y motor C++ (`ConfigValidator::validate`).
  - CRUD completo únicamente para **simulaciones** (`POST`, `GET`, `DELETE` en `/api/simulations`), recalibración de humedad/suelo de simulaciones heredadas (`POST /api/simulations/{id}/recalibrate`) y ejecución/cancelación asíncrona de trabajos (`/api/jobs`).
- **Funcionalidades parcialmente implementadas:**
  - Trazabilidad de configuración por simulación en `parametros.configuracion_json` y `parametros_historico`, pero sin versionado de catálogos ni referencia a tabla maestra.
  - Tabla `fuentes_datos` existente en PostgreSQL, utilizada en semillas DEMO (`seeds.py`), pero no poblada con metadatos reales desde `POST /api/simulations` para describir los parámetros climáticos del motor.
  - Mapeo `soilDefault` en zonas y metadatos varietales (`droughtResistance`, `criticalStage`) definidos en código pero no conectados a lógica automática ni parametrizados en motor.
- **Funcionalidades inexistentes:**
  - Tablas maestras en PostgreSQL para zonas, suelos, variedades y escenarios.
  - Endpoints REST (`GET`/`POST`/`PUT`/`PATCH`/`DELETE`) para administrar catálogos agrícolas o geográficos.
  - Eliminación lógica / desactivación (`activo`/`inactivo`) de ítems de catálogo.
  - Carga parametrizada de catálogos dinámicos desde archivo/JSON hacia el motor C++ (actualmente usa `enum class` y arreglos estáticos compilados en `agronomic_data.cpp`).
  - Importación de series meteorológicas reales (CSV/NetCDF) por zona y campaña.

### 6.2 Limitaciones científicas y técnicas
- **Limitaciones científicas:**
  1. Generador climático determinista sintético (sin variabilidad interanual real, sin datos diarios observados de estaciones ni salidas CMIP6).
  2. Modelo hidrológico mono-capa (*bucket model*) sin escorrentía superficial (`null`), sin flujo subsuperficial lateral entre celdas y con precipitación espacialmente uniforme.
  3. Profundidad radicular máxima (`1.00 m`) y fracción de agotamiento (`p = 0.50`) fijas e idénticas para todas las variedades y suelos.
  4. Sin calibración experimental de campo en parcelas reales del Gran Chaco boliviano.
- **Limitaciones técnicas:**
  1. Duplicación manual de catálogos en tres lenguajes (TypeScript, Python/SQL y C++17), lo que exige recompilar el motor C++ y actualizar restricciones `CHECK` de PostgreSQL ante cualquier nuevo ítem.
  2. Ausencia de validación cruzada en `SimulationCreate` entre `zone`, `zoneName` y `department`.
  3. Ausencia de control de acceso y roles administrativos reales en backend para habilitar operaciones CRUD protegidas.

### 6.3 Requerimientos funcionales actuales (estado vigente)
- **RF-CAT-01:** El sistema debe exponer en el formulario de nueva simulación las 6 zonas del Gran Chaco, 4 tipos de suelo, 4 variedades de maíz y 4 escenarios climáticos sintéticos con sus identificadores canónicos.
- **RF-CAT-02:** El sistema debe validar de manera coherente en frontend, API FastAPI, PostgreSQL y motor C++ que la humedad inicial ingresada pertenezca al intervalo físico `[PMP, CC]` del tipo de suelo seleccionado.
- **RF-CAT-03:** La interfaz debe presentar etiquetas y notas metodológicas consistentes con el comportamiento real del motor C++, evitando atribuir datos sintéticos a mediciones en vivo o proyecciones climáticas oficiales no ejecutadas.
- **RF-CAT-04:** Las pantallas de consulta (`Historial` y `Resultados`) deben presentar nombres legibles correspondientes a cada código almacenado en `parametros.configuracion_json`.
- **RF-CAT-05:** Todas las ejecuciones y simulaciones históricas deben conservar la reproducibilidad de sus parámetros de entrada independientemente de ajustes de presentación.

### 6.4 Criterios de aceptación verificables por catálogo (5 por catálogo)

#### A. Catálogo de Zonas Geográficas
1. **Unicidad e integridad de IDs:** Exactamente los 6 identificadores (`yacuiba`, `villamontes`, `carapari`, `charagua`, `machareti`, `boyuibe`) son aceptados por `Zone` en `simulations.py`, `GRAN_CHACO_ZONES` en `mockData.ts` y `stringToZone` en `common.cpp`; cualquier otro identificador devuelve error HTTP `422` en API y error de validación en motor.
2. **Consistencia de metadatos de referencia:** Para cada zona, `name`, `department`, `latitude`, `longitude`, `annualRainfallMm` y `averageTempC` coinciden exactamente entre `mockData.ts` y `agronomic_data.cpp`.
3. **Coherencia de etiquetas en interfaz:** El selector de zonas en `NewSimulation.tsx` y el filtro de zonas en `History.tsx` muestran los mismos 6 nombres oficiales (incluyendo `Charagua Iyambae (Santa Cruz)`).
4. **Transparencia de procedencia:** En `Dashboard.tsx` y `NewSimulation.tsx` se aclara explícitamente que el riesgo y los valores climáticos zonales son parámetros referenciales locales y no telemetría en vivo.
5. **Rechazo de entradas inválidas en motor:** Invocar el motor C++ con una zona inexistente en JSON produce código de salida distinto de cero y mensaje de error explícito sin usar valores por defecto silenciosos.

#### B. Catálogo de Tipos de Suelo
1. **Alineación de identificadores y límites:** Los 4 tipos de suelo (`franco_arenoso`, `franco_arcilloso`, `arenoso`, `franco`) coinciden en `SOIL_INFOS`, `SOIL_WATER_LIMITS`, `chk_parametros_agua_inicial` y `SOILS`.
2. **Invariante hidráulica física:** Todo tipo de suelo cumple $CC > PMP > 0$ y $\text{agua útil (mm/m)} = (CC - PMP) \times 10$.
3. **Bloqueo de humedad fuera de `[PMP, CC]`:** Al enviar `initialMoisturePercent < PMP` o `initialMoisturePercent > CC`, tanto el formulario (`NewSimulation.tsx`), como la API (`POST /api/simulations` -> HTTP `422`) y PostgreSQL (`CheckConstraint`) rechazan la operación.
4. **Autoajuste en cambio de suelo:** Al cambiar el tipo de suelo en `NewSimulation.tsx`, la humedad inicial se ajusta automáticamente dentro del rango `[PMP, CC]` del nuevo suelo mediante `ajustarHumedadInicial`.
5. **Presentación legible en consultas:** `History.tsx` y `Results.tsx` muestran la etiqueta descriptiva del suelo (`soilLabel`) en lugar del código técnico crudo.

#### C. Catálogo de Variedades de Maíz
1. **Alineación de identificadores:** Exactamente las 4 variedades (`chaco_01_criollo`, `iniaf_h1`, `dekalb_7088`, `pioneer_30f35`) están soportadas de punta a punta en frontend, API y motor C++.
2. **Consistencia de parámetros productivos:** `cycleDays` (`125`, `120`, `115`, `118`) y `potentialYieldTnHa` (`3.8`, `5.4`, `6.8`, `6.1`) coinciden entre `CORN_VARIETIES` en `mockData.ts` y `agronomic_data.cpp`.
3. **Correspondencia fenológica en resultados:** La tabla fenológica en `Results.tsx` (`executionPresentation.ts`) agrupa las 5 etapas reales emitidas por `AgronomicData::getPhenology` e identifica los `Kc` mostrados como referenciales.
4. **Transparencia de alcance varietal:** La interfaz informa que la variedad define la duración del ciclo y el rendimiento potencial, sin atribuir efectos no calibrados de rusticidad en la pérdida de rendimiento.
5. **Presentación legible:** `History.tsx` y `Results.tsx` muestran el nombre de la variedad (`varietyLabel`) en lugar del identificador interno.

#### D. Catálogo de Escenarios de Sequía y Proyección
1. **Alineación de identificadores:** Exactamente los 4 escenarios (`historico`, `moderado_ssp245`, `extremo_ssp585`, `sequia_recente_2023`) coinciden entre `DROUGHT_SCENARIOS`, `DroughtScenario` (`simulations.py`) y `stringToScenario` (`common.cpp`).
2. **Exactitud numérica de etiquetas:** Las etiquetas de `DROUGHT_SCENARIOS` en frontend reflejan exactamente los incrementos térmicos y factores de precipitación implementados en `agronomic_data.cpp` (`+0.0 °C / ×1.00`, `+1.5 °C / ×0.75`, `+3.2 °C / ×0.45`, `+2.8 °C / ×0.50`).
3. **Ausencia de afirmaciones no respaldadas:** Ninguna etiqueta de escenario en interfaz presenta el generador determinista sintético como series oficiales SENAMHI 1991-2020 o salidas CMIP6 reales.
4. **Nota metodológica visible:** El formulario de nueva simulación muestra de forma discreta que el motor utiliza un generador meteorológico determinista sintético.
5. **Visualización descriptiva en inspección:** La ventana de inspección de `History.tsx` y el diagnóstico de `Results.tsx` muestran la etiqueta descriptiva del escenario (`scenarioLabel`).

### 6.5 Propuesta de ampliación futura (administración dinámica de catálogos)
Para evolucionar hacia una administración dinámica sin romper la reproducibilidad científica:
1. **Capa de datos (PostgreSQL + Alembic):**
   - Crear tablas maestras `cat_zonas`, `cat_suelos`, `cat_variedades`, `cat_escenarios` con campos de auditoría, `activo BOOLEAN` (borrado lógico), `version INTEGER` y restricciones físicas (`CHECK (capacidad_campo > punto_marchitez)`).
2. **API FastAPI protegida:**
   - Exponer endpoints de lectura pública (`GET /api/catalogs/*` para ítems activos) y administración autenticada (`POST`, `PATCH`, `DELETE` lógico bajo rol autorizado cuando exista autenticación real).
   - Reemplazar las listas `Literal` y el `CASE` rígido de `chk_parametros_agua_inicial` por validación dinámica contra la tabla `cat_suelos` y persistencia de una **instantánea inmutable** de los parámetros de zona, suelo, variedad y escenario en `parametros.configuracion_json` al momento de crear la simulación.
3. **Motor C++ desacoplado de catálogos fijos:**
   - Ampliar `JsonSerializer::parseConfig` para aceptar opcionalmente el bloque completo de parámetros físicos/climáticos resueltos por el backend (coordenadas, $T_{base}$, lluvia base, `CC`, `PMP`, `cycleDays`, `potentialYieldTnHa`, perturbaciones de escenario), conservando los catálogos internos como fallback por compatibilidad hacia atrás.
4. **Frontend desacoplado:**
   - Cargar dinámicamente las opciones activas desde `/api/catalogs/*`, mostrar badges para ítems inactivos en simulaciones históricas y habilitar vistas de gestión únicamente cuando exista backend autenticado.

---

## 7. Resumen de correcciones de presentación realizadas en Fase 38

1. **[frontend/src/services/mockData.ts](file:///home/firnt/AgroChaco/frontend/src/services/mockData.ts)**: Se agregó el catálogo centralizado `DROUGHT_SCENARIOS` con los parámetros exactos del motor (`+3.2 °C` para `extremo_ssp585`, etc.) y helpers `soilLabel`, `varietyLabel`, `scenarioLabel`.
2. **[frontend/src/pages/NewSimulation.tsx](file:///home/firnt/AgroChaco/frontend/src/pages/NewSimulation.tsx)**: Se reemplazaron las opciones hardcoded de escenarios por `DROUGHT_SCENARIOS` (corrigiendo `+3.0°C` a `+3.2 °C` y retirando menciones no respaldadas a `CMIP6` y `Promedios SENAMHI 1991-2020`) y se añadieron notas discretas sobre procedencia referencial de zonas, carácter informativo de rusticidad varietal y generador climático sintético determinista.
3. **[frontend/src/pages/History.tsx](file:///home/firnt/AgroChaco/frontend/src/pages/History.tsx)**: Se corrigió el filtro de zonas usando `GRAN_CHACO_ZONES` (`Charagua Iyambae (Santa Cruz)`) y se mostraron etiquetas legibles para variedad, suelo y escenario.
4. **[frontend/src/pages/Results.tsx](file:///home/firnt/AgroChaco/frontend/src/pages/Results.tsx)**: Se mostraron etiquetas legibles para variedad, suelo y escenario en la sección `Configuración evaluada`.
5. **[frontend/tests/fase38Catalogs.test.tsx](file:///home/firnt/AgroChaco/frontend/tests/fase38Catalogs.test.tsx)**: Se agregaron pruebas automatizadas de coherencia de catálogos y etiquetas de presentación.
