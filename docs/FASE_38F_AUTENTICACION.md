# Fase 38F: Autenticación Real con Argon2id y JWT

**Proyecto:** AgroChaco  
**Rama:** `audit/integracion-final`  
**Fecha:** 2026-12-01  

---

## 1. Arquitectura de autenticación

La Fase 38F reemplaza el acceso académico temporal por autenticación real respaldada por PostgreSQL, hashing **Argon2id** (`argon2-cffi`) y tokens **JWT** (`PyJWT`).

### Backend (FastAPI + PostgreSQL + SQLAlchemy + Alembic)
- **Modelo [`Usuario`](../backend/app/models/usuario.py):** tabla `usuarios` con columnas `id`, `email` (único e indexado), `nombre`, `password_hash`, `is_active`, `created_at` y `updated_at`.
- **Migración [`009_usuarios_auth.py`](../backend/alembic/versions/009_usuarios_auth.py):** crea la tabla `usuarios`, la restricción `uq_usuarios_email` y el índice único `ix_usuarios_email` sobre `008_referencia_hpc`.
- **Servicio de seguridad [`auth_service.py`](../backend/app/services/auth_service.py):**
  - Hashing y verificación con `argon2.PasswordHasher()` (variante Argon2id).
  - Normalización de correo (`strip().lower()`).
  - Emisión y validación de JWT firmados (`HS256`/`HS384`/`HS512`) con claims obligatorios `sub`, `email`, `type="access"`, `iat` y `exp`, exigiendo `JWT_SECRET_KEY` de al menos 32 caracteres.
- **Router y dependencia [`auth.py`](../backend/app/api/auth.py):**
  - `POST /api/auth/login`: valida credenciales, rechaza contraseña incorrecta o usuario inexistente (`401`), rechaza cuenta inactiva con contraseña válida (`403`) y retorna `access_token`, `token_type="bearer"`, `expires_in` y `user`.
  - `GET /api/auth/me`: retorna el perfil del usuario autenticado mediante `get_current_user`.
  - `get_current_user`: extrae el token `Bearer`, decodifica el JWT y verifica en PostgreSQL que el usuario exista y esté activo (`is_active=True`).
- **Protección de endpoints:**
  - `/api/simulations` y `/api/jobs` (incluyendo exportaciones CSV/JSON) protegidos con `dependencies=[Depends(get_current_user)]`.
  - `/api/database/test` protegido con `dependencies=[Depends(get_current_user)]` y sin exposición del rol de PostgreSQL ni de trazas de error internas.
  - `/api/health` y `/` permanecen públicos para el `healthcheck` de Docker y verificación básica de servicio.
- **Usuario semilla [`seed_auth.py`](../backend/app/db/seed_auth.py):** aprovisionamiento idempotente mediante variables de entorno sin sobrescribir contraseñas existentes.

### Frontend (React + TypeScript + Axios)
- **Eliminación del acceso académico temporal:** removido de [`Login.tsx`](../frontend/src/pages/Login.tsx), [`AuthContext.tsx`](../frontend/src/context/AuthContext.tsx) y [`authContextDef.ts`](../frontend/src/context/authContextDef.ts), junto con el almacenamiento heredado `agrochaco_auth_user`.
- **Cliente HTTP [`api.ts`](../frontend/src/services/api.ts):**
  - Interceptor de petición que adjunta `Authorization: Bearer <token>` desde `sessionStorage` (`agrochaco_access_token`) en todas las llamadas protegidas, incluidas `exportCsv`, `exportJson`, `/api/simulations`, `/api/jobs`, `/api/database/test` y `/api/auth/me`.
  - Interceptor de respuesta que ante `401` (excepto `/api/auth/login`) limpia el token solo si coincide con el token enviado en la petición fallida y emite `agrochaco:unauthorized`, evitando que respuestas `401` concurrentes o rezagadas cierren una sesión recién iniciada.
- **Contexto [`AuthContext.tsx`](../frontend/src/context/AuthContext.tsx):**
  - Restaura sesión al recargar mediante `GET /api/auth/me` solo si existe token en `sessionStorage`.
  - Protege contra condiciones de carrera entre restauración, login y eventos `401` mediante contador de época (`sessionEpochRef`) y referencia de montaje.
  - Al cerrar sesión (`logout`) limpia `agrochaco_access_token` en `sessionStorage` y estado privado residual (`agrochaco_auth_user`, `agrochaco.activeJobs`).
- **Aislamiento de proveedores [`App.tsx`](../frontend/src/App.tsx):** `SimulationProvider` se monta únicamente cuando `isAuthenticated` es verdadero y `!isLoading`, impidiendo consultas privadas antes del inicio de sesión y deteniendo temporizadores de polling al desmontarse en logout/`401`.

---

## 2. Requisitos funcionales

1. **RF-01 (Inicio de sesión real):** El usuario debe autenticarse con correo electrónico y contraseña validados contra PostgreSQL y Argon2id mediante `POST /api/auth/login`.
2. **RF-02 (Protección de rutas y recursos):** Todo endpoint de simulaciones, trabajos, exportaciones CSV/JSON, diagnóstico de base de datos y perfil (`/api/auth/me`) debe exigir un JWT `Bearer` válido de usuario activo.
3. **RF-03 (Restauración de sesión):** Al recargar la aplicación, si existe un token en `sessionStorage`, el frontend debe validar su vigencia contra `GET /api/auth/me` antes de montar los módulos privados.
4. **RF-04 (Cierre de sesión y expiración):** El cierre de sesión manual o una respuesta `401` deben invalidar la sesión en el navegador, limpiar el almacenamiento privado y redirigir a `/login`.
5. **RF-05 (Aprovisionamiento inicial idempotente):** El administrador debe poder crear el usuario semilla desde variables de entorno sin exponer credenciales en el código y sin alterar contraseñas existentes en ejecuciones repetidas.

---

## 3. Cinco criterios de aceptación

1. **CA-01 (Autenticación y rechazo de credenciales):** `POST /api/auth/login` emite JWT con credenciales válidas (`200`), rechaza contraseña incorrecta o usuario inexistente (`401`) y rechaza cuentas inactivas (`403` con clave válida / `401` en acceso Bearer).
2. **CA-02 (Cierre total de superficie sin token):** Peticiones sin token, con token malformado, firma inválida o expirado reciben `401` en `/api/auth/me`, `/api/simulations`, `/api/jobs/{id}`, `/api/simulations/{id}/export/{csv|json}` y `/api/database/test`, manteniendo `/api/health` accesible (`200`).
3. **CA-03 (Seguridad de contraseñas y seed idempotente):** Las contraseñas se persisten exclusivamente como hashes `$argon2id$` y `python -m app.db.seed_auth` no sobrescribe el hash de un usuario ya registrado.
4. **CA-04 (Flujo completo en frontend sin consultas previas):** La pantalla de login no contiene acceso académico temporal, no ejecuta consultas privadas antes de autenticar, adjunta `Bearer` en exportaciones CSV/JSON y limpia token y estado privado al cerrar sesión.
5. **CA-05 (Migración aislada y suite verde):** La migración `009_usuarios_auth` aplica y revierte limpiamente en una base PostgreSQL temporal aislada y todas las pruebas backend, frontend, compilación y lint finalizan sin errores.

---

## 4. Configuración mediante variables de entorno

Definir en `.env` (referencia en `.env.example`, sin incluir valores reales en el repositorio):

| Variable | Propósito | Ejemplo / Valor por defecto |
| --- | --- | --- |
| `JWT_SECRET_KEY` | Clave secreta HMAC para firmar JWT (mínimo 32 caracteres) | *(obligatoria en entorno)* |
| `JWT_ALGORITHM` | Algoritmo de firma JWT (`HS256`, `HS384` o `HS512`) | `HS256` |
| `JWT_EXPIRE_MINUTES` | Vigencia del token de acceso en minutos | `480` |
| `AUTH_SEED_EMAIL` | Correo del usuario semilla inicial | `investigador@agrochaco.edu.bo` |
| `AUTH_SEED_PASSWORD` | Contraseña inicial del usuario semilla (mínimo 8 caracteres) | *(obligatoria al ejecutar seed)* |
| `AUTH_SEED_NAME` | Nombre visible del usuario semilla | `Investigador AgroChaco` |

---

## 5. Procedimiento para crear el usuario inicial

1. Asegurar que `.env` define `JWT_SECRET_KEY`, `AUTH_SEED_EMAIL`, `AUTH_SEED_PASSWORD` y `AUTH_SEED_NAME`, y que la migración `009_usuarios_auth` fue aplicada.
2. En entorno local (desde `backend/`):
   ```bash
   ./venv/bin/python -m app.db.seed_auth
   ```
3. En entorno Docker (con la pila levantada):
   ```bash
   docker compose exec backend python -m app.db.seed_auth
   ```
4. El script es idempotente: si el correo ya existe en `usuarios`, conserva su `password_hash` actual y no lo sobrescribe.

---

## 6. Resultados reales de las pruebas

Validaciones ejecutadas tras los últimos cambios:

- **Backend (`cd backend && ./venv/bin/pytest tests/ -q`):**
  - `201 passed, 3 warnings, 9 subtests passed` (incluye 15 nuevas pruebas reales de autenticación en `tests/test_auth_fase38f.py` sin sobrescribir `get_current_user`).
- **Frontend (`cd frontend && npm test`):**
  - `8 test files passed (8)` y `37 passed (37)` (incluye actualización de `tests/apiJobs.test.ts`, `tests/fase37LayoutAuth.test.tsx` y nuevas pruebas en `tests/fase38AuthReal.test.tsx`).
- **Compilación frontend (`cd frontend && npm run build`):**
  - `tsc -b && vite build` exitoso (`0` errores).
- **Lint frontend (`cd frontend && npm run lint`):**
  - `oxlint`: `Found 0 warnings and 0 errors.` sobre 41 archivos.
- **Integridad de diff (`git diff --check`):**
  - Sin errores de espacios en blanco ni marcadores de conflicto.
- **Migración Alembic `009_usuarios_auth` en base temporal aislada:**
  - `alembic upgrade head` desde cero hasta `009_usuarios_auth (head)` exitoso en base PostgreSQL temporal aislada.
  - Verificación de tabla `usuarios`, columnas e índice `ix_usuarios_email`, ejecución idempotente de `python -m app.db.seed_auth` (creación + preservación), `alembic downgrade 008_referencia_hpc` y re-aplicación `alembic upgrade 009_usuarios_auth` exitosos. Base principal intacta.

---

## 7. Limitaciones de seguridad

- **Alcance académico controlado:** No incluye registro público, recuperación de contraseña, rotación de refresh tokens ni gestión multi-rol/RBAC avanzada; todos los usuarios autenticados comparten acceso al espacio de simulaciones.
- **Sin revocación inmediata en servidor (JWT stateless):** Un JWT válido sigue aceptándose hasta expirar salvo que el usuario sea marcado como `is_active=false` en PostgreSQL.
- **Sin limitación de tasa (rate limiting) en `/api/auth/login`:** Se asume operación en red local/académica o detrás de un proxy inverso que aplique control de intentos.
- **Transporte local HTTP:** Para exposición fuera de entorno local es obligatorio terminar TLS (HTTPS) en un proxy inverso.

---

## 8. Comandos necesarios para desplegar posteriormente en Docker

> Nota: no reconstruir ni reiniciar contenedores hasta concluir la revisión final y confirmar las variables en `.env`.

```bash
# 1. Reconstruir imágenes con dependencias nuevas (argon2-cffi, PyJWT) y frontend compilado
docker compose build

# 2. Aplicar migraciones (incluye 009_usuarios_auth) e iniciar servicios
docker compose up -d

# 3. Verificar estado y salud del backend
docker compose ps
curl -f http://localhost:8001/api/health

# 4. Crear el usuario semilla inicial (idempotente)
docker compose exec backend python -m app.db.seed_auth
```
