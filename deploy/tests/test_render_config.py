import os
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
RENDER_YAML = ROOT / "render.yaml"
BACKEND = ROOT / "backend"


class ConfiguracionRenderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.render = RENDER_YAML.read_text(encoding="utf-8")

    def test_recursos_principales(self) -> None:
        self.assertEqual(len(re.findall(r"^\s+- type: web$", self.render, re.M)), 2)
        self.assertEqual(len(re.findall(r"^\s+- type: worker$", self.render, re.M)), 1)
        self.assertIn("name: agrochaco-db", self.render)
        self.assertIn("ipAllowList: []", self.render)
        self.assertEqual(self.render.count("plan: 1c-2g"), 2)
        self.assertIn("plan: 0.5c-512mb", self.render)
        self.assertIn("plan: 0.1c-256mb", self.render)

    def test_variables_y_secretos(self) -> None:
        self.assertEqual(self.render.count("fromDatabase:"), 2)
        self.assertEqual(self.render.count("sync: false"), 3)
        self.assertIn("property: connectionString", self.render)
        self.assertIn("key: CORS_ALLOW_ORIGINS", self.render)
        self.assertIn("key: VITE_API_URL", self.render)
        self.assertIn("key: PORT", self.render)
        self.assertNotRegex(self.render, r"(?i)(password|secret|token):\s+\S+")

    def test_health_checks_y_puerto(self) -> None:
        self.assertIn("healthCheckPath: /api/health", self.render)
        self.assertIn("healthCheckPath: /", self.render)
        self.assertEqual(len(re.findall(r"value: 10000", self.render)), 2)
        self.assertIn("cd /app/backend && alembic upgrade head", self.render)
        self.assertIn("python -m app.deploy.wait_for_schema", self.render)
        self.assertIn(
            'dockerCommand: sh -c \'exec uvicorn app.main:app --host 0.0.0.0 --port "$PORT"\'',
            self.render,
        )
        self.assertIn("dockerCommand: nginx -g 'daemon off;'", self.render)

    def test_sin_cluster_ni_ssh_publico(self) -> None:
        self.assertEqual(self.render.count("AGROCHACO_MPI_EXECUTION"), 2)
        self.assertIn("value: local", self.render)
        self.assertNotIn("value: cluster", self.render)
        self.assertNotIn("AGROCHACO_HPC_PRIVATE_KEY", self.render)
        self.assertNotIn("id_ed25519", self.render)
        self.assertNotIn("StrictHostKeyChecking=no", self.render)
        self.assertEqual(
            len(
                re.findall(
                    r"AGROCHACO_HPC_MAX_PROCESSES\n\s+value: '1'",
                    self.render,
                )
            ),
            2,
        )
        self.assertEqual(
            len(
                re.findall(
                    r"AGROCHACO_HPC_MAX_THREADS\n\s+value: '1'",
                    self.render,
                )
            ),
            2,
        )

    def test_migracion_no_modifica_004_ni_005(self) -> None:
        migracion = (
            BACKEND / "alembic" / "versions" / "006_resultados_detalle.py"
        )
        contenido = migracion.read_text(encoding="utf-8")
        self.assertIn('revision: str = "006_resultados_detalle"', contenido)
        self.assertLessEqual(len("006_resultados_detalle"), 32)
        self.assertIn(
            'down_revision: Union[str, None] = "005_trazabilidad_historica"', contenido
        )
        self.assertIn("op.create_table(", contenido)
        self.assertIn('"resultados_detalle"', contenido)
        for columna in ("simulacion_id", "detalle_json", "actualizado_en"):
            self.assertIn(f'"{columna}"', contenido)

    def test_detalle_compartido_por_base(self) -> None:
        repositorio = (BACKEND / "app" / "db" / "repository.py").read_text(
            encoding="utf-8"
        )
        motor = (BACKEND / "app" / "services" / "motor_service.py").read_text(
            encoding="utf-8"
        )
        api = (BACKEND / "app" / "api" / "simulations.py").read_text(
            encoding="utf-8"
        )
        modelo = (BACKEND / "app" / "models" / "resultado_detalle.py").read_text(
            encoding="utf-8"
        )
        exportacion = (BACKEND / "app" / "services" / "export_service.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("def guardar_detalle_resultado(", repositorio)
        self.assertIn("def obtener_detalle_resultado(", repositorio)
        self.assertIn("commit=False", repositorio)
        self.assertIn("db.rollback()", repositorio)
        self.assertIn('__tablename__ = "resultados_detalle"', modelo)
        self.assertIn("detalle_json=output_data", motor)
        self.assertIn("SimulationRepository.obtener_detalle_resultado", api)
        self.assertIn("SimulationRepository.obtener_detalle_resultado", exportacion)

    def test_frontend_usa_puerto_de_render(self) -> None:
        dockerfile = (ROOT / "frontend" / "Dockerfile").read_text(encoding="utf-8")
        plantilla = (ROOT / "frontend" / "nginx.conf.template").read_text(
            encoding="utf-8"
        )
        self.assertIn("ENV PORT=80", dockerfile)
        self.assertIn("ENV NGINX_ENVSUBST_FILTER=PORT", dockerfile)
        self.assertLess(
            dockerfile.index("ARG VITE_API_URL"),
            dockerfile.index("ENV VITE_API_URL=$VITE_API_URL"),
        )
        self.assertLess(
            dockerfile.index("ENV VITE_API_URL=$VITE_API_URL"),
            dockerfile.index("RUN npm run build"),
        )
        self.assertIn("nginx.conf.template", dockerfile)
        self.assertIn("listen ${PORT};", plantilla)
        self.assertIn("try_files $uri $uri/ /index.html;", plantilla)

    def test_normalizacion_database_url(self) -> None:
        if str(BACKEND) not in sys.path:
            sys.path.insert(0, str(BACKEND))
        os.environ["DATABASE_URL"] = "sqlite://"
        from app.db.database import normalizar_database_url

        self.assertEqual(
            normalizar_database_url("postgres://u:p@host:5432/db"),
            "postgresql+psycopg://u:p@host:5432/db",
        )
        self.assertEqual(
            normalizar_database_url("postgresql://u:p@host:5432/db"),
            "postgresql+psycopg://u:p@host:5432/db",
        )
        self.assertEqual(
            normalizar_database_url("postgresql+psycopg://u:p@host:5432/db"),
            "postgresql+psycopg://u:p@host:5432/db",
        )
        self.assertIsNone(normalizar_database_url(None))
        entorno = (BACKEND / "alembic" / "env.py").read_text(encoding="utf-8")
        self.assertIn("normalizar_database_url", entorno)


if __name__ == "__main__":
    unittest.main()
