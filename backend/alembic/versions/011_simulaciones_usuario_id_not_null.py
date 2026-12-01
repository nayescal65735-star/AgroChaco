"""Aplicar restricción NOT NULL a simulaciones.usuario_id tras asignación histórica.

Revision ID: 011_simulaciones_usuario_id_not_null
Revises: 010_simulaciones_usuario_id
Create Date: 2026-12-01
"""

from alembic import context, op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "011_usuario_id_not_null"
down_revision = "010_simulaciones_usuario_id"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if not context.is_offline_mode():
        conn = op.get_bind()
        sin_propietario = conn.execute(
            sa.text("SELECT COUNT(*) FROM simulaciones WHERE usuario_id IS NULL")
        ).scalar_one()
        if sin_propietario > 0:
            raise RuntimeError(
                f"Existen {sin_propietario} simulaciones históricas sin usuario_id asignado. "
                "No se puede aplicar NOT NULL sin un propietario válido. "
                "Ejecute primero 'python -m app.db.seed_auth' y luego "
                "'python -m app.db.assign_historical_simulations' antes de completar "
                "'alembic upgrade head'."
            )

    op.alter_column(
        "simulaciones",
        "usuario_id",
        existing_type=sa.BigInteger(),
        nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "simulaciones",
        "usuario_id",
        existing_type=sa.BigInteger(),
        nullable=True,
    )
