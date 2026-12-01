"""Modelo SQLAlchemy para métricas de rendimiento computacional (HPC)."""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    text,
)
from sqlalchemy.orm import relationship

from app.db.database import Base


class Rendimiento(Base):
    """Métricas de aceleración (Speedup), eficiencia y tiempos de cómputo paralelo.

    La eficiencia se persiste como fracción decimal (1.0 = 100%).
    """

    __tablename__ = "rendimiento"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    simulacion_id = Column(
        String(36),
        ForeignKey("simulaciones.id", ondelete="CASCADE"),
        nullable=False,
    )
    modalidad = Column(String(20), nullable=False)
    hilos = Column(Integer, nullable=False, default=1, server_default=text("1"))
    procesos = Column(Integer, nullable=False, default=1, server_default=text("1"))
    nodos = Column(Integer, nullable=False, default=1, server_default=text("1"))
    tiempo_segundos = Column(Numeric(17, 9), nullable=False)
    speedup = Column(Numeric(10, 4), nullable=True)
    eficiencia = Column(Numeric(8, 4), nullable=True)
    referencia_simulacion_id = Column(
        String(36),
        ForeignKey("simulaciones.id", ondelete="SET NULL"),
        nullable=True,
    )
    referencia_tiempo_segundos = Column(Numeric(17, 9), nullable=True)
    repeticion = Column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )

    __table_args__ = (
        CheckConstraint(
            "modalidad IN ('secuencial', 'openmp', 'mpi', 'hibrido')",
            name="chk_rendimiento_modalidad",
        ),
        CheckConstraint("hilos > 0", name="chk_rendimiento_hilos"),
        CheckConstraint("procesos > 0", name="chk_rendimiento_procesos"),
        CheckConstraint("nodos > 0", name="chk_rendimiento_nodos"),
        CheckConstraint(
            "tiempo_segundos >= 0",
            name="chk_rendimiento_tiempo_segundos",
        ),
        CheckConstraint("speedup >= 0", name="chk_rendimiento_speedup"),
        CheckConstraint("eficiencia >= 0", name="chk_rendimiento_eficiencia"),
        CheckConstraint(
            "referencia_tiempo_segundos IS NULL OR referencia_tiempo_segundos > 0",
            name="chk_rendimiento_referencia_tiempo",
        ),
        CheckConstraint("repeticion >= 1", name="chk_rendimiento_repeticion"),
        Index("idx_rendimiento_simulacion_id", simulacion_id),
        Index("idx_rendimiento_modalidad", modalidad),
        Index("idx_rendimiento_referencia_simulacion", referencia_simulacion_id),
    )

    simulacion = relationship(
        "Simulacion",
        foreign_keys=[simulacion_id],
        back_populates="rendimientos",
    )
    referencia_simulacion = relationship(
        "Simulacion",
        foreign_keys=[referencia_simulacion_id],
    )

    def __repr__(self) -> str:
        return (
            f"<Rendimiento(id={self.id}, simulacion_id='{self.simulacion_id}', "
            f"modalidad='{self.modalidad}', tiempo_segundos={self.tiempo_segundos})>"
        )

