"""Agregar columna usuario_id nullable, FK e índice a simulaciones.

Revision ID: 010_simulaciones_usuario_id
Revises: 009_usuarios_auth
Create Date: 2026-12-01
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "010_simulaciones_usuario_id"
down_revision = "009_usuarios_auth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "simulaciones",
        sa.Column("usuario_id", sa.BigInteger(), nullable=True),
    )
    op.create_foreign_key(
        "fk_simulaciones_usuario_id",
        "simulaciones",
        "usuarios",
        ["usuario_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "idx_simulaciones_usuario_id",
        "simulaciones",
        ["usuario_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_simulaciones_usuario_id", table_name="simulaciones")
    op.drop_constraint(
        "fk_simulaciones_usuario_id", "simulaciones", type_="foreignkey"
    )
    op.drop_column("simulaciones", "usuario_id")
