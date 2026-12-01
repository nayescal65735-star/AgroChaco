# Fase 38F.2: Registro de Usuarios y Aislamiento Multiusuario

**Proyecto:** AgroChaco  
**Rama:** `audit/integracion-final`  
**Fecha:** 2026-12-01  

---

## 1. Requisitos funcionales

1. **RF-01 (Registro público controlado):** El sistema debe ofrecer el endpoint `POST /api/auth/register` y la pantalla `/registro` para crear cuentas nuevas con nombre completo, correo electrónico normalizado y contraseña de al menos 8 caracteres.
2. **RF-02 (Seguridad de credenciales y privilegios):** Toda contraseña se almacena con hash **Argon2id**, nunca se retorna `password_hash` en respuestas, y el cliente no puede enviar `role`, `id` ni `is_active` al registrarse (`extra="forbid"`).
3. **RF-03 (Unicidad de correo y concurrencia):** Los registros duplicados (incluyendo variaciones de mayúsculas/espacios y solicitudes concurrentes) deben rechazarse con HTTP `409 Conflict`.
4. **RF-04 (Propiedad obligatoria de simulaciones):** Cada fila de `simulaciones` pertenece a un único `Usuario` (`usuario_id` con clave foránea a `usuarios.id`, índice y restricción `NOT NULL`), asignado exclusivamente en servidor desde `get_current_user`.
5. **RF-05 (Aislamiento estricto por propietario):** Todas las operaciones privadas —listado, consulta individual, eliminación, ejecución, consulta/cancelación de trabajos, resultados, eventos, exportaciones CSV/JSON, recalibraciones y selección de referencias secuenciales HPC— deben filtrarse por `usuario_id`, respondiendo HTTP `404` ante recursos ajenos o inexistentes.
6. **RF-06 (Operación autónoma del worker y preservación histórica):** El worker de ejecuciones continúa operando sin tokens JWT, los registros históricos existentes se conservan intactos mediante migración y asignación explícita al usuario semilla autorizado, y los catálogos agrícolas / benchmarks experimentales generales permanecen disponibles para todo usuario autenticado.

---

## 2. Historias de usuario y criterios de aceptación

### HU-01: Registro de nueva cuenta de investigador
**Como** investigador nuevo de AgroChaco,  
**quiero** crear una cuenta con mi nombre, correo y contraseña desde la pantalla de inicio de sesión,  
**para** acceder a un espacio privado propio donde gestionar mis simulaciones.

**Criterios de aceptación (5):**
1. El botón/enlace **Crear cuenta** en `/login` dirige a `/registro` fuera del menú lateral, conservando exactamente los 6 módulos principales del sistema.
2. El formulario valida nombre obligatorio (>= 2 caracteres), correo válido, contraseña (>= 8 caracteres) y coincidencia de confirmación, con botones para mostrar u ocultar ambas contraseñas.
3. `POST /api/auth/register` persiste al usuario activo por defecto con hash `$argon2id$` y responde `201 Created` sin exponer `password_hash`.
4. Los correos duplicados (incluyendo peticiones concurrentes) o intentos de enviar campos privilegiados (`role`, `id`, `is_active`) son rechazados con HTTP `409` o `422`.
5. Tras el registro exitoso se redirige a `/login` con mensaje de confirmación, y al iniciar sesión el usuario ve el Dashboard en cero, historial vacío, sin ejecuciones activas ni resultados propios, pero con los catálogos del Gran Chaco y benchmarks experimentales disponibles.

### HU-02: Aislamiento de simulaciones, trabajos, exportaciones y métricas HPC
**Como** usuario autenticado A,  
**quiero** que ningún otro usuario B pueda ver, ejecutar, cancelar, exportar ni usar como referencia mis simulaciones,  
**para** proteger la confidencialidad e integridad científica de mis experimentos.

**Criterios de aceptación (5):**
1. `POST /api/simulations` y `POST /api/simulations/{id}/recalibrate` asignan `usuario_id` desde `current_user.id`, rechazando cualquier `usuario_id` enviado en el payload (`422`).
2. `GET /api/simulations` devuelve únicamente las simulaciones cuyo `usuario_id` coincide con el usuario autenticado (un usuario B recién registrado obtiene `total: 0`).
3. Las consultas, eliminaciones, ejecuciones, recalibraciones y exportaciones CSV/JSON sobre un `simulation_id` perteneciente a otro usuario responden HTTP `404 Not Found`.
4. `GET /api/jobs/{job_id}` y `POST /api/jobs/{job_id}/cancel` verifican propiedad a través de `SimulationJob -> Simulacion.usuario_id`, respondiendo HTTP `404` si el trabajo pertenece a otro usuario.
5. `MotorService._buscar_referencia_secuencial` filtra `Simulacion.usuario_id == simulacion_actual.usuario_id`, garantizando que usuario B nunca calcule `speedup` ni `eficiencia` usando simulaciones privadas de usuario A, mientras el worker continúa procesando trabajos sin requerir token JWT.

### HU-03: Migración segura de bases nuevas y existentes con datos históricos
**Como** administrador de despliegue de AgroChaco,  
**quiero** agregar la propiedad `usuario_id` a `simulaciones` sin perder registros ni crear propietarios ficticios,  
**para** actualizar la base de producción o defensa académica de forma verificable y segura.

**Criterios de aceptación (5):**
1. En una instalación nueva sin filas en `simulaciones`, `alembic upgrade head` ejecuta `010_simulaciones_usuario_id` y `011_usuario_id_not_null` sin errores.
2. En una base existente con simulaciones previas, `010_simulaciones_usuario_id` añade la columna nullable, la clave foránea `fk_simulaciones_usuario_id` (`ON DELETE RESTRICT`) y el índice `idx_simulaciones_usuario_id` sin borrar datos ni incluir contraseñas.
3. Si existen simulaciones con `usuario_id IS NULL`, `011_usuario_id_not_null` detiene la migración con un mensaje explícito antes de intentar aplicar `NOT NULL`.
4. `python -m app.db.assign_historical_simulations` verifica la existencia de un usuario activo autorizado (`AUTH_SEED_EMAIL`) y se detiene con error claro si no existe; cuando existe, asigna únicamente las filas `NULL` preservando `parametros`, `resultados`, `rendimiento`, `simulation_jobs`, `eventos_ejecucion` y `parametros_historico`.
5. Al cerrar sesión o cambiar de cuenta en React se limpian el token JWT (`agrochaco_access_token`), el usuario activo y el caché local de trabajos (`agrochaco.activeJobs`), desmontando `SimulationProvider`.

---

## 3. Relación entre usuarios y simulaciones

Se estableció una relación **uno a muchos (`1:N`)** entre [`Usuario`](../backend/app/models/usuario.py) y [`Simulacion`](../backend/app/models/simulacion.py):

- `usuarios.id` (`BIGINT` / `INTEGER` en SQLite) $\rightarrow$ `simulaciones.usuario_id` (`BIGINT`, `NOT NULL`, `FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE RESTRICT`).
- Índice `idx_simulaciones_usuario_id` sobre `simulaciones(usuario_id)` para optimizar filtrados de historial y referencias secuenciales.
- Relaciones ORM bidireccionales: `Usuario.simulaciones` y `Simulacion.usuario`.
- Las entidades dependientes (`parametros`, `resultados`, `resultados_detalle`, `rendimiento`, `fuentes_datos`, `eventos_ejecucion`, `simulation_jobs`, `parametros_historico`, `simulaciones_recalibraciones`) heredan el aislamiento a través de su relación con `Simulacion`.

---

## 4. Estrategia de aislamiento

- **Capa API ([`simulations.py`](../backend/app/api/simulations.py)):** Todos los endpoints de `/api/simulations` y `/api/jobs` reciben `current_user: Usuario = Depends(get_current_user)` y pasan `usuario_id=current_user.id` al repositorio. Se devuelve HTTP `404` cuando un recurso no existe o pertenece a otro usuario para evitar enumeración de identificadores.
- **Capa Repositorio ([`repository.py`](../backend/app/db/repository.py)):** `obtener_por_id`, `listar_historial`, `eliminar_simulacion`, `crear_trabajo_unico`, `crear_recalibracion`, `obtener_trabajo` y `solicitar_cancelacion` aceptan `usuario_id` y filtran en SQL antes de cargar o mutar entidades.
- **Capa Motor/HPC ([`motor_service.py`](../backend/app/services/motor_service.py)):** `_buscar_referencia_secuencial` restringe las candidatas de tiempo secuencial $T_1$ a `Simulacion.usuario_id == simulacion_actual.usuario_id`.
- **Worker ([`simulation_worker.py`](../backend/app/workers/simulation_worker.py)):** Opera internamente sobre `SimulationJob` sin requerir tokens HTTP de usuario.
- **Frontend ([`AuthContext.tsx`](../frontend/src/context/AuthContext.tsx), [`App.tsx`](../frontend/src/App.tsx)):** `SimulationProvider` se monta únicamente cuando existe usuario autenticado y se desmonta al cerrar sesión; al cambiar de usuario o hacer logout se purgan `sessionStorage` y `localStorage` (`agrochaco.activeJobs`).

---

## 5. Procedimiento de migración y asignación histórica

### Caso A: Instalación nueva (sin simulaciones previas)
```bash
cd backend
./venv/bin/alembic upgrade head
./venv/bin/python -m app.db.seed_auth
```

### Caso B: Base existente con simulaciones históricas previas a 010
```bash
cd backend
# 1. Agregar columna usuario_id nullable, FK e índice sin perder datos
./venv/bin/alembic upgrade 010_simulaciones_usuario_id

# 2. Aprovisionar el usuario inicial autorizado (desde .env: AUTH_SEED_EMAIL/PASSWORD/NAME)
./venv/bin/python -m app.db.seed_auth

# 3. Asignar explícitamente las simulaciones históricas (WHERE usuario_id IS NULL)
./venv/bin/python -m app.db.assign_historical_simulations

# 4. Aplicar la restricción NOT NULL (revisión 011_usuario_id_not_null)
./venv/bin/alembic upgrade head
```

> **Nota sobre revisores Alembic:** Los identificadores de revisión cumplen el límite estándar de `alembic_version.version_num` (`VARCHAR(32)`): `009_usuarios_auth` (17), `010_simulaciones_usuario_id` (27) y `011_usuario_id_not_null` (23).

---

## 6. Resultados reales de las pruebas

Ejecución final tras todas las modificaciones:

- **Backend (`cd backend && ./venv/bin/pytest tests/ -q`):**
  - `205 passed, 3 warnings, 9 subtests passed` (`0` fallidas).
  - Incluye [`test_multiuser_fase38f2.py`](../backend/tests/test_multiuser_fase38f2.py) sin sobrescribir `get_current_user`: registro válido, validaciones, rechazo de escalado de privilegios, duplicados concurrentes (`409`), aislamiento completo entre usuarios A y B en todos los endpoints, aislamiento de referencias HPC secuenciales, ejecución del worker sin token JWT, instalación fresca y migración histórica `008 -> 010 -> seed -> assign -> 011` en bases PostgreSQL temporales aisladas.
- **Frontend (`cd frontend && npm test`):**
  - `9 test files passed (9)` y `39 passed (39)` (`0` fallidas).
  - Incluye [`fase38RegisterMultiuser.test.tsx`](../frontend/tests/fase38RegisterMultiuser.test.tsx) verificando validaciones de registro, manejo de errores backend, redirección al login, estado inicial en cero del usuario nuevo, disponibilidad de catálogos/benchmarks y limpieza de caché al cambiar de cuenta.
- **Compilación (`cd frontend && npm run build`):**
  - `tsc -b && vite build` exitoso (`0` errores).
- **Lint (`cd frontend && npm run lint`):**
  - `oxlint`: `Found 0 warnings and 0 errors.` sobre 43 archivos.
- **Integridad Git (`git diff --check`):**
  - Limpio (`0` errores).

---

## 7. Limitaciones existentes

- **Sin recuperación de contraseña ni gestión administrativa:** No se implementaron flujos de restablecimiento de clave por correo, edición/desactivación de usuarios vía UI ni roles jerárquicos avanzados.
- **Sin limitación de tasa en registro y login:** `/api/auth/register` y `/api/auth/login` dependen de reglas de red o proxy inverso para mitigar abuso automatizado en despliegues externos.
- **Propiedad única por simulación:** Cada simulación pertenece a un único usuario sin compartición colaborativa entre cuentas.
- **Estado de Docker:** La pila activa no ha sido reconstruida ni migrada en la base principal; requiere ejecutar la secuencia de despliegue posterior antes de la defensa académica.
