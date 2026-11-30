# FASE 10 — Preparación del despliegue de producción en Render

## Alcance

Esta fase prepara el despliegue público de AgroChaco sin ejecutar despliegues reales, sin contratar servicios y sin modificar el modelo matemático, las migraciones 004 y 005, Docker Compose local ni la infraestructura HPC del laboratorio.

La arquitectura de Render define cuatro recursos:

- `agrochaco-web`: frontend React servido por nginx en un web service Docker.
- `agrochaco-api`: backend FastAPI en un web service Docker.
- `agrochaco-worker`: worker asíncrono de simulaciones en un background worker Docker.
- `agrochaco-db`: Render Postgres con acceso público bloqueado.

El clúster HPC del laboratorio queda fuera de Render. No se publica SSH, no se crean túneles y no se reutilizan claves del laboratorio en el blueprint.

## Archivos añadidos o modificados

- `render.yaml`: define los cuatro recursos, variables, health checks, pre-despliegue y planes.
- `frontend/Dockerfile`: mantiene `PORT=80` para Compose local, declara `ARG VITE_API_URL`/`ENV VITE_API_URL=$VITE_API_URL` antes de `npm run build` y copia la plantilla nginx para Render.
- `frontend/nginx.conf.template`: plantilla nginx que escucha en `${PORT}` y conserva el fallback SPA.
- `backend/app/db/database.py`: normaliza `postgres://` y `postgresql://` a `postgresql+psycopg://`, requerido por SQLAlchemy con `psycopg`.
- `backend/app/main.py`: health check con consulta real a PostgreSQL y respuesta 503 si la base falla; manejador global que no expone trazas.
- `backend/app/models/resultado_detalle.py`: modelo para la tabla `resultados_detalle`.
- `backend/app/models/simulacion.py`: relación con el detalle persistido.
- `backend/app/models/__init__.py`: exporta el nuevo modelo.
- `backend/app/db/repository.py`: guarda y lee el detalle JSON en la misma transacción que el resultado.
- `backend/app/services/motor_service.py`: persiste el JSON detallado en PostgreSQL además del archivo local.
- `backend/app/api/simulations.py`: lee primero el detalle desde PostgreSQL y conserva el archivo como fallback local.
- `backend/app/services/export_service.py`: exporta usando el detalle de PostgreSQL cuando está disponible.
- `backend/app/deploy/wait_for_schema.py`: espera a que Alembic alcance la cabeza antes de iniciar el worker.
- `backend/alembic/versions/006_resultados_detalle.py`: crea `resultados_detalle`; identificador de 22 caracteres, dentro de `VARCHAR(32)` de Alembic; no toca 004 ni 005.
- `deploy/tests/test_render_config.py`: pruebas estáticas de la configuración.
- `docs/FASE_10.md`: esta guía.

## Almacenamiento compartido

Render no permite compartir discos persistentes entre servicios independientes. Por eso el detalle completo de cada simulación se guarda en la tabla `resultados_detalle` de Render Postgres, dentro de la misma transacción en que se guardan métricas, rendimiento, estado y evento.

El worker escribe el detalle en PostgreSQL y el backend lo lee desde PostgreSQL. El archivo `results/simulations/{id}.json` se mantiene para Docker Compose local y como fallback de compatibilidad; en Render el filesystem es efímero y no se depende de él.

## Migraciones

La secuencia controlada es:

1. Render ejecuta `cd /app/backend && alembic upgrade head` como `preDeployCommand` del servicio `agrochaco-api`, antes de arrancar FastAPI.
2. El servicio `agrochaco-worker` ejecuta `python -m app.deploy.wait_for_schema` antes de iniciar el bucle.
3. El script consulta la cabeza real de `backend/alembic/versions` y espera a que `alembic_version.version_num` coincida.
4. Si no alcanza la revisión en `AGROCHACO_SCHEMA_WAIT_SECONDS` (180 por defecto), el worker termina con error y Render lo reinicia.

`preDeployCommand` sólo está disponible en planes de cómputo de pago. Por eso `agrochaco-api` y `agrochaco-worker` usan `1c-2g`.

## Variables de entorno

| Servicio | Variable | Origen |
| --- | --- | --- |
| `agrochaco-api` | `DATABASE_URL` | `fromDatabase` → `agrochaco-db.connectionString` |
| `agrochaco-api` | `CORS_ALLOW_ORIGINS` | Prompt de Blueprint (`sync: false`) |
| `agrochaco-api` | `PORT` | `10000`, valor por defecto esperado por Render |
| `agrochaco-api` | `AGROCHACO_MPI_EXECUTION` | `local` |
| `agrochaco-api` | `AGROCHACO_HPC_MAX_PROCESSES` | `1` |
| `agrochaco-api` | `AGROCHACO_HPC_MAX_THREADS` | `1` |
| `agrochaco-api` | `AGROCHACO_HPC_MAX_NODES` | `1` |
| `agrochaco-api` | `AGROCHACO_HPC_CPU_UNITS_PER_NODE` | `1` |
| `agrochaco-worker` | `DATABASE_URL` | `fromDatabase` → `agrochaco-db.connectionString` |
| `agrochaco-worker` | `CORS_ALLOW_ORIGINS` | Prompt de Blueprint (`sync: false`) |
| `agrochaco-worker` | `WORKER_IDLE_WAIT_SECONDS` | `2` |
| `agrochaco-web` | `VITE_API_URL` | Prompt de Blueprint (`sync: false`) |
| `agrochaco-web` | `PORT` | `10000` |

No hay contraseñas ni URLs secretas escritas en `render.yaml`. La contraseña de Postgres es generada y gestionada por Render.

Render inyecta las variables de entorno del servicio como build args del mismo nombre al construir imágenes Docker. Por eso `VITE_API_URL` configurado con `sync: false` llega a `ARG VITE_API_URL` y queda incorporado al bundle de Vite durante `npm run build`. El valor también queda disponible en tiempo de ejecución, pero el frontend no lo consume en caliente: si cambia la URL pública hay que reconstruir o sincronizar el Blueprint para que Render vuelva a compilar la imagen.

## Modalidades en Render

Con el plan `1c-2g`, una CPU por instancia y los límites declarados:

- `secuencial`: disponible y recomendada para la demostración pública.
- `openmp`: no ofrecida en este blueprint. La API exige al menos 2 hilos y `AGROCHACO_HPC_MAX_THREADS=1`, por lo que la validación falla antes de ejecutar. Para ofrecerla con dos hilos reales hay que cambiar el plan a `2c-4g` y ajustar el límite a `2`.
- `mpi`: no ofrecida. La API exige al menos 2 procesos y `AGROCHACO_HPC_MAX_PROCESSES=1`, por lo que la petición falla con error explícito antes de ejecutar.
- `hibrido`: no ofrecida por las dos razones anteriores.

Render no ejecuta el modo `cluster`. El laboratorio HPC sigue siendo una infraestructura independiente y no se expone SSH públicamente.

## Planes y costes potenciales

| Recurso | Plan en `render.yaml` | Coste |
| --- | --- | --- |
| `agrochaco-web` | `0.5c-512mb` | De pago, prorrateado por segundo |
| `agrochaco-api` | `1c-2g` | De pago, prorrateado por segundo |
| `agrochaco-worker` | `1c-2g` | De pago, prorrateado por segundo |
| `agrochaco-db` | `0.1c-256mb`, 15 GB | De pago, prorrateado por segundo |

No asumir que el despliegue es gratuito:

- Los web services gratuitos no soportan `preDeployCommand`, se duermen por inactividad y pierden cambios de filesystem.
- Free Postgres expira a los 30 días, no tiene backups y sólo permite una instancia por workspace.
- Los discos persistentes son por servicio y no se comparten.
- El tráfico saliente y los minutos de pipeline pueden generar coste adicional según el plan del workspace.
- Consultar los precios vigentes en la página de precios de Render antes de desplegar.

## Procedimiento exacto de despliegue desde GitHub

1. Verificar que la rama de GitHub contiene `render.yaml`, `frontend/nginx.conf.template` y la migración `006_resultados_detalle.py`.
2. Iniciar sesión en Render y abrir `Dashboard` → `New` → `Blueprint`.
3. Conectar el repositorio de GitHub y seleccionar la rama correspondiente.
4. Asignar un nombre al Blueprint y aplicar.
5. En el formulario de variables secretas, completar:
   - `CORS_ALLOW_ORIGINS`: la URL pública del frontend, por ejemplo `https://agrochaco-web.onrender.com`. Si se usan dominios propios, usar esos dominios con esquema `https://`.
   - `VITE_API_URL`: la URL pública del backend, por ejemplo `https://agrochaco-api.onrender.com`.
   - Repetir `CORS_ALLOW_ORIGINS` para el worker con la misma URL del frontend.
6. Aplicar el Blueprint y esperar a que los cuatro recursos estén disponibles.
7. Revisar los logs de `agrochaco-api`: debe aparecer la ejecución de `alembic upgrade head` antes del arranque de Uvicorn.
8. Revisar los logs de `agrochaco-worker`: no debe iniciar el bucle hasta que `alembic_version` esté en la cabeza `006_resultados_detalle`.

Si los nombres `agrochaco-web` o `agrochaco-api` ya están ocupados en Render, usar las URLs reales asignadas por Render en los tres prompts anteriores y volver a sincronizar el Blueprint.

## Comprobación desde Internet

1. Abrir `https://agrochaco-api.onrender.com/api/health`. Debe responder `200` con `"database": "ok"`.
2. Abrir `https://agrochaco-web.onrender.com`. Debe cargar la interfaz React.
3. En la pantalla de configuración, confirmar que la URL del backend es la pública configurada en `VITE_API_URL`.
4. Crear una simulación de demostración con `secuencial` y, si se desea, con `openmp`.
5. Esperar a que el trabajo pase a `completed`.
6. Verificar que el detalle (línea temporal, balance hídrico y métricas) aparece aunque el filesystem de Render sea efímero; proviene de `resultados_detalle`.
7. Intentar una simulación `mpi` o `hibrido`: debe fallar con validación clara, sin inventar ejecución distribuida.
8. Confirmar que la base de datos no acepta conexiones públicas y que no existe servicio SSH expuesto.

## Pruebas ejecutadas en este entorno

- `python -m unittest discover -s deploy/tests -p 'test_render_config.py' -v`
- `python -m py_compile` sobre los módulos Python modificados.
- `git diff --check`

No se ejecutó Docker, no se desplegó en Render y no se generaron resultados reales.
