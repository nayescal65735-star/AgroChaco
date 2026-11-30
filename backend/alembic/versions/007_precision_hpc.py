"""Amplia la precision de los tiempos HPC."""

from alembic import op
import sqlalchemy as sa

revision = "007_precision_hpc"
down_revision = "006_resultados_detalle"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "rendimiento",
        "tiempo_segundos",
        existing_type=sa.Numeric(12, 4),
        type_=sa.Numeric(17, 9),
        existing_nullable=False,
    )


def downgrade():
    op.alter_column(
        "rendimiento",
        "tiempo_segundos",
        existing_type=sa.Numeric(17, 9),
        type_=sa.Numeric(12, 4),
        existing_nullable=False,
    )
