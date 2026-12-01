"""Crear tablas de catálogos agrícolas (38G) y carga inicial de 18 registros.

Revision ID: 012_catalogos_agricolas
Revises: 011_usuario_id_not_null
Create Date: 2026-12-01
"""

from alembic import context, op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from app.db.seed_catalogs import (
    ESCENARIOS_INICIALES,
    SUELOS_INICIALES,
    VARIEDADES_INICIALES,
    ZONAS_INICIALES,
)


# revision identifiers, used by Alembic.
revision = "012_catalogos_agricolas"
down_revision = "011_usuario_id_not_null"
branch_labels = None
depends_on = None


def _insert_seed_idempotent(table: sa.Table, rows: list[dict]) -> None:
    if context.is_offline_mode():
        op.bulk_insert(table, rows)
        return
    conn = op.get_bind()
    stmt = postgresql.insert(table).values(rows).on_conflict_do_nothing(index_elements=["id"])
    conn.execute(stmt)


def upgrade() -> None:
    zonas_table = op.create_table(
        "zonas_geograficas",
        sa.Column("id", sa.String(length=32), primary_key=True, nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.Column("departamento", sa.String(length=50), nullable=False),
        sa.Column("latitud", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("longitud", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("lluvia_anual_mm", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("temperatura_media_c", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("suelo_defecto", sa.String(length=50), nullable=False),
        sa.Column("riesgo_referencia", sa.String(length=20), nullable=False),
        sa.Column("superficie_referencia_ha", sa.Integer(), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("lluvia_anual_mm > 0", name="chk_zonas_lluvia_positiva"),
        sa.CheckConstraint("superficie_referencia_ha > 0", name="chk_zonas_superficie_positiva"),
    )
    op.create_index("idx_zonas_geograficas_departamento", "zonas_geograficas", ["departamento"], unique=False)
    op.create_index("idx_zonas_geograficas_activo", "zonas_geograficas", ["activo"], unique=False)

    suelos_table = op.create_table(
        "tipos_suelo",
        sa.Column("id", sa.String(length=32), primary_key=True, nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=False),
        sa.Column("capacidad_campo", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("punto_marchitez", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("agua_disponible_mm_m", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column("umbral_hidrico", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("punto_marchitez > 0 AND capacidad_campo > punto_marchitez", name="chk_tipos_suelo_limites"),
        sa.CheckConstraint("agua_disponible_mm_m > 0 AND umbral_hidrico > 0", name="chk_tipos_suelo_capacidad"),
    )
    op.create_index("idx_tipos_suelo_activo", "tipos_suelo", ["activo"], unique=False)

    variedades_table = op.create_table(
        "variedades_maiz",
        sa.Column("id", sa.String(length=32), primary_key=True, nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=False),
        sa.Column("dias_ciclo", sa.Integer(), nullable=False),
        sa.Column("rendimiento_potencial_tn_ha", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("resistencia_sequia", sa.String(length=50), nullable=False),
        sa.Column("etapa_critica", sa.String(length=120), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("dias_ciclo > 0 AND rendimiento_potencial_tn_ha > 0", name="chk_variedades_maiz_parametros"),
    )
    op.create_index("idx_variedades_maiz_activo", "variedades_maiz", ["activo"], unique=False)

    escenarios_table = op.create_table(
        "escenarios_sequia",
        sa.Column("id", sa.String(length=32), primary_key=True, nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=False),
        sa.Column("modificador_temperatura_c", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("multiplicador_precipitacion", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("multiplicador_et0", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("lluvia_forzada_dia60_mm", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("multiplicador_precipitacion > 0 AND multiplicador_et0 > 0", name="chk_escenarios_sequia_factores"),
    )
    op.create_index("idx_escenarios_sequia_activo", "escenarios_sequia", ["activo"], unique=False)

    _insert_seed_idempotent(zonas_table, ZONAS_INICIALES)
    _insert_seed_idempotent(suelos_table, SUELOS_INICIALES)
    _insert_seed_idempotent(variedades_table, VARIEDADES_INICIALES)
    _insert_seed_idempotent(escenarios_table, ESCENARIOS_INICIALES)


def downgrade() -> None:
    op.drop_index("idx_escenarios_sequia_activo", table_name="escenarios_sequia")
    op.drop_table("escenarios_sequia")
    op.drop_index("idx_variedades_maiz_activo", table_name="variedades_maiz")
    op.drop_table("variedades_maiz")
    op.drop_index("idx_tipos_suelo_activo", table_name="tipos_suelo")
    op.drop_table("tipos_suelo")
    op.drop_index("idx_zonas_geograficas_activo", table_name="zonas_geograficas")
    op.drop_index("idx_zonas_geograficas_departamento", table_name="zonas_geograficas")
    op.drop_table("zonas_geograficas")
