"""Modelo SQLAlchemy para el detalle JSON compartido de cada simulación."""

from sqlalchemy import Column, DateTime, ForeignKey, JSON, String, func
from sqlalchemy.orm import relationship

from app.db.database import Base


class ResultadoDetalle(Base):
    """Detalle completo del motor, persistido en base para backend y worker."""

    __tablename__ = "resultados_detalle"

    simulacion_id = Column(
        String(36),
        ForeignKey("simulaciones.id", ondelete="CASCADE"),
        primary_key=True,
    )
    detalle_json = Column(JSON, nullable=False)
    actualizado_en = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    simulacion = relationship("Simulacion", back_populates="resultado_detalle")

    def __repr__(self) -> str:
        return f"<ResultadoDetalle(simulacion_id='{self.simulacion_id}')>"
