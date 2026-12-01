"""Agregar referencia secuencial para metricas HPC.

Revision ID: 008_referencia_hpc
Revises: 007_precision_hpc
Create Date: 2026-11-30
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "008_referencia_hpc"
down_revision = "007_precision_hpc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "rendimiento",
        sa.Column("referencia_simulacion_id", sa.String(length=36), nullable=True),
    )
    op.add_column(
        "rendimiento",
        sa.Column("referencia_tiempo_segundos", sa.Numeric(17, 9), nullable=True),
    )
    op.create_foreign_key(
        "fk_rendimiento_referencia_simulacion",
        "rendimiento",
        "simulaciones",
        ["referencia_simulacion_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "chk_rendimiento_referencia_tiempo",
        "rendimiento",
        "referencia_tiempo_segundos IS NULL OR referencia_tiempo_segundos > 0",
    )
    op.create_index(
        "idx_rendimiento_referencia_simulacion",
        "rendimiento",
        ["referencia_simulacion_id"],
    )


def downgrade() -> None:
    op.drop_index("idx_rendimiento_referencia_simulacion", table_name="rendimiento")
    op.drop_constraint(
        "chk_rendimiento_referencia_tiempo", "rendimiento", type_="check"
    )
    op.drop_constraint(
        "fk_rendimiento_referencia_simulacion", "rendimiento", type_="foreignkey"
    )
    op.drop_column("rendimiento", "referencia_tiempo_segundos")
    op.drop_column("rendimiento", "referencia_simulacion_id")
