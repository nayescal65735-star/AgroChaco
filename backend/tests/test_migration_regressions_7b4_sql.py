"""Regresiones estáticas de las migraciones 004 y 005 de la Fase 7B.4."""

import importlib.util
import inspect
import re
import sys
import types
import unittest
from pathlib import Path

try:
    from alembic import context as _context, op as _op

    del _context, _op
except ImportError:
    modulo_alembic = types.ModuleType("alembic")
    modulo_alembic.op = types.SimpleNamespace(execute=lambda _sql: None)
    modulo_alembic.context = types.SimpleNamespace(is_offline_mode=lambda: False)
    sys.modules["alembic"] = modulo_alembic

if importlib.util.find_spec("sqlalchemy") is None:
    modulo_sqlalchemy = types.ModuleType("sqlalchemy")
    modulo_sqlalchemy.inspect = lambda _bind: None
    sys.modules["sqlalchemy"] = modulo_sqlalchemy

VERSIONES = Path(__file__).resolve().parents[1] / "alembic" / "versions"
CANDIDATAS_RE = re.compile(
    r"(?:FROM parametros p|UPDATE parametros p\b.*?)\s+WHERE\s+(.*?)"
    r"(?=\s+AND NOT EXISTS\s*\(|\s+AND EXISTS\s*\(|\Z)",
    re.DOTALL | re.IGNORECASE,
)


def _cargar(nombre):
    ruta = VERSIONES / nombre
    nombre_modulo = f"regresion_{ruta.stem}"
    especificacion = importlib.util.spec_from_file_location(nombre_modulo, ruta)
    modulo = importlib.util.module_from_spec(especificacion)
    sys.modules[nombre_modulo] = modulo
    especificacion.loader.exec_module(modulo)
    return modulo


MIGRACION_004 = _cargar("004_humedad_inicial_pmp_cc.py")
MIGRACION_005 = _cargar("005_trazabilidad_historica.py")


def _normalizar(sql):
    return " ".join(sql.split())


def _candidatas(sql):
    coincidencia = CANDIDATAS_RE.search(sql)
    if coincidencia is None:
        raise AssertionError("No se pudo extraer el predicado de parametros")
    return _normalizar(coincidencia.group(1))


class RegresionesMigracionesHistoricas(unittest.TestCase):
    def test_mark_post_004_marca_las_filas_snapshotadas(self):
        sql = _normalizar(MIGRACION_005.MARK_POST_004_SQL)
        self.assertNotIn("NOT EXISTS", sql)
        self.assertIn(
            "AND EXISTS ( SELECT 1 FROM parametros_historico h "
            "WHERE h.parametro_id = p.id AND h.simulacion_id = p.simulacion_id )",
            sql,
        )
        self.assertEqual(
            _candidatas(MIGRACION_005.SNAPSHOT_POST_004_SQL),
            _candidatas(MIGRACION_005.MARK_POST_004_SQL),
        )

    def test_base_de_004_original_se_traza_como_irrecuperable(self):
        codigo = inspect.getsource(MIGRACION_005.upgrade)
        self.assertLess(
            codigo.index("legado_004 = not _configuracion_heredada_existe()"),
            codigo.index("ADD COLUMN IF NOT EXISTS configuracion_heredada"),
        )
        self.assertIn("if legado_004:", codigo)
        self.assertIn("op.execute(SNAPSHOT_LEGACY_004_SQL)", codigo)
        self.assertIn("op.execute(MARK_LEGACY_004_SQL)", codigo)
        instantanea = _normalizar(MIGRACION_005.SNAPSHOT_LEGACY_004_SQL)
        self.assertIn("'configuracion_bajo_modelo_anterior'", instantanea)
        self.assertIn("'005_post_004_irrecuperable'", instantanea)
        marcado = _normalizar(MIGRACION_005.MARK_LEGACY_004_SQL)
        self.assertIn("SET configuracion_heredada = true", marcado)
        self.assertNotIn("resultados", marcado)

    def test_snapshot_post_004_se_ejecuta_antes_del_marcado(self):
        codigo = inspect.getsource(MIGRACION_005.upgrade)
        self.assertLess(
            codigo.index("op.execute(SNAPSHOT_POST_004_SQL)"),
            codigo.index("op.execute(MARK_POST_004_SQL)"),
        )

    def test_sync_config_no_modifica_configuraciones_con_resultado(self):
        sql = _normalizar(MIGRACION_004.SYNC_CONFIG_SQL)
        self.assertIn(
            "NOT EXISTS ( SELECT 1 FROM resultados r "
            "WHERE r.simulacion_id = p.simulacion_id )",
            sql,
        )
        self.assertIn("p.configuracion_json ? 'initialMoisturePercent'", sql)

    def test_004_downgrade_restaura_solo_configuraciones_ambiguas(self):
        sql = _normalizar(MIGRACION_004.RESTORE_CONFIG_SQL)
        self.assertIn("h.motivo = 'configuracion_fuera_de_rango'", sql)
        self.assertNotIn("h.motivo = 'resultado_historico'", sql)

    def test_flag_heredado_no_queda_nullable(self):
        for migracion in (MIGRACION_004, MIGRACION_005):
            codigo = inspect.getsource(migracion.upgrade)
            self.assertIn(
                "ALTER TABLE parametros ALTER COLUMN configuracion_heredada SET NOT NULL",
                codigo,
            )

    def test_null_y_suelo_ausente_se_trata_como_fuera_de_rango(self):
        sql = _normalizar(MIGRACION_005.OUT_OF_RANGE_SQL)
        self.assertTrue(sql.startswith("NOT ("))
        self.assertIn("configuracion_json->>'soilType' IS NOT NULL", sql)
        self.assertEqual(MIGRACION_004.CHECK_SQL, MIGRACION_005.CHECK_SQL)

    def test_trigger_de_validacion_cubre_toda_actualizacion(self):
        codigo = inspect.getsource(MIGRACION_005.upgrade)
        self.assertIn("BEFORE INSERT OR UPDATE ON parametros", codigo)
        funcion = _normalizar(MIGRACION_005.VALIDAR_HEREDADO_FN)
        self.assertIn("NEW.configuracion_heredada IS TRUE", funcion)
        self.assertIn("configuracion_heredada requiere una instantánea", funcion)

    def test_reconciliacion_de_running_huerfanos(self):
        codigo = inspect.getsource(MIGRACION_005.upgrade)
        self.assertIn("DROP TABLE IF EXISTS running_huerfanos_005", codigo)
        seleccion = _normalizar(MIGRACION_005.SELECCIONAR_RUNNING_HUERFANOS_SQL)
        self.assertIn("s.estado = 'running'", seleccion)
        self.assertIn("j.estado IN ('queued', 'running')", seleccion)
        self.assertIn("estado = 'paused'", _normalizar(MIGRACION_005.RECONCILIAR_RUNNING_SQL))
        registro = _normalizar(MIGRACION_005.REGISTRAR_RUNNING_SQL)
        self.assertIn("eventos_ejecucion", registro)
        self.assertIn("'WARNING'", registro)

    def test_downgrades_restauran_restriccion_validada(self):
        for migracion in (MIGRACION_004, MIGRACION_005):
            codigo = inspect.getsource(migracion.downgrade)
            self.assertIn(
                "ALTER TABLE parametros VALIDATE CONSTRAINT chk_parametros_agua_inicial",
                codigo,
            )
            self.assertRegex(
                codigo,
                r"CHECK \(agua_inicial >= (?:\(0\)::numeric|0)\)",
            )


if __name__ == "__main__":
    unittest.main()
