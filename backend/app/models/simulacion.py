"""Modelo SQLAlchemy para la tabla de simulaciones (entidad raíz)."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.orm import relationship

from app.db.database import Base


class Simulacion(Base):
    """Representa una corrida o experimento de simulación biofísica en AgroChaco."""

    __tablename__ = "simulaciones"

    id = Column(
        String(36),
        primary_key=True,
        doc="Identificador alfanumérico único de simulación (ej. SIM-XXXXXXXXXXXX o UUID)",
    )
    usuario_id = Column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey("usuarios.id", ondelete="RESTRICT"),
        nullable=False,
    )
    nombre = Column(String(150), nullable=False)
    fuente_datos = Column(String(100), nullable=False)
    escenario = Column(String(50), nullable=False)
    cantidad_escenarios = Column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    dias = Column(Integer, nullable=False)
    fecha_creacion = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        server_default=func.now(),
    )
    estado = Column(
        String(20),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
    )
    semilla = Column(BigInteger, nullable=True)
    es_demo = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    __table_args__ = (
        CheckConstraint(
            "cantidad_escenarios > 0",
            name="chk_simulaciones_cantidad_escenarios",
        ),
        CheckConstraint(
            "dias >= 1 AND dias <= 365",
            name="chk_simulaciones_dias",
        ),
        CheckConstraint(
            "estado IN ('pending', 'running', 'completed', 'failed', 'paused')",
            name="chk_simulaciones_estado",
        ),
        Index("idx_simulaciones_fecha_creacion", fecha_creacion.desc()),
        Index("idx_simulaciones_estado", estado),
        Index("idx_simulaciones_escenario", escenario),
        Index("idx_simulaciones_usuario_id", usuario_id),
    )

    usuario = relationship("Usuario", back_populates="simulaciones")
    escenario_catalogo = relationship(
        "EscenarioSequia",
        primaryjoin="foreign(Simulacion.escenario) == EscenarioSequia.id",
        viewonly=True,
        uselist=False,
    )

    # Relaciones con eliminación en cascada (ON DELETE CASCADE)
    parametro = relationship(
        "Parametro",
        back_populates="simulacion",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    resultado = relationship(
        "Resultado",
        back_populates="simulacion",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    resultado_detalle = relationship(
        "ResultadoDetalle",
        back_populates="simulacion",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    rendimientos = relationship(
        "Rendimiento",
        foreign_keys="Rendimiento.simulacion_id",
        back_populates="simulacion",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    fuentes_datos = relationship(
        "FuenteDatos",
        back_populates="simulacion",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    eventos = relationship(
        "EventoEjecucion",
        back_populates="simulacion",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    trabajos = relationship(
        "SimulationJob",
        back_populates="simulacion",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    historial_parametros = relationship(
        "ParametroHistorico",
        back_populates="simulacion",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    recalibraciones_origen = relationship(
        "RecalibracionSimulacion",
        foreign_keys="RecalibracionSimulacion.simulacion_origen_id",
        back_populates="origen",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    recalibracion_destino = relationship(
        "RecalibracionSimulacion",
        foreign_keys="RecalibracionSimulacion.simulacion_destino_id",
        back_populates="destino",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<Simulacion(id='{self.id}', nombre='{self.nombre}', estado='{self.estado}')>"

