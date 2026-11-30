"""Migración 006: detalle de resultados compartido entre backend y worker.

Revision ID: 006_resultados_detalle
Revises: 005_trazabilidad_historica
Create Date: 2026-11-30 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "006_resultados_detalle"
down_revision: Union[str, None] = "005_trazabilidad_historica"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "resultados_detalle",
        sa.Column(
            "simulacion_id",
            sa.String(length=36),
            sa.ForeignKey("simulaciones.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("detalle_json", sa.JSON(), nullable=False),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("resultados_detalle")
