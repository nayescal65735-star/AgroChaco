"""Modelos SQLAlchemy para los catálogos agrícolas y geográficos en PostgreSQL."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)

from app.db.database import Base


class ZonaGeografica(Base):
    """Catálogo maestro de zonas geográficas soportadas por el motor AgroChaco."""

    __tablename__ = "zonas_geograficas"

    id = Column(String(32), primary_key=True)
    nombre = Column(String(100), nullable=False)
    departamento = Column(String(50), nullable=False)
    latitud = Column(Numeric(9, 6), nullable=False)
    longitud = Column(Numeric(9, 6), nullable=False)
    lluvia_anual_mm = Column(Numeric(8, 2), nullable=False)
    temperatura_media_c = Column(Numeric(5, 2), nullable=False)
    suelo_defecto = Column(String(50), nullable=False)
    riesgo_referencia = Column(String(20), nullable=False)
    superficie_referencia_ha = Column(Integer, nullable=False)
    descripcion = Column(Text, nullable=False)
    activo = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        onupdate=func.now(),
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint("lluvia_anual_mm > 0", name="chk_zonas_lluvia_positiva"),
        CheckConstraint(
            "superficie_referencia_ha > 0", name="chk_zonas_superficie_positiva"
        ),
        Index("idx_zonas_geograficas_departamento", departamento),
        Index("idx_zonas_geograficas_activo", activo),
    )


class TipoSuelo(Base):
    """Catálogo maestro de tipos de suelo y límites hidráulicos físicos."""

    __tablename__ = "tipos_suelo"

    id = Column(String(32), primary_key=True)
    nombre = Column(String(100), nullable=False)
    descripcion = Column(Text, nullable=False)
    capacidad_campo = Column(Numeric(5, 2), nullable=False)
    punto_marchitez = Column(Numeric(5, 2), nullable=False)
    agua_disponible_mm_m = Column(Numeric(7, 2), nullable=False)
    umbral_hidrico = Column(Numeric(7, 2), nullable=False)
    activo = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        onupdate=func.now(),
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint(
            "punto_marchitez > 0 AND capacidad_campo > punto_marchitez",
            name="chk_tipos_suelo_limites",
        ),
        CheckConstraint(
            "agua_disponible_mm_m > 0 AND umbral_hidrico > 0",
            name="chk_tipos_suelo_capacidad",
        ),
        Index("idx_tipos_suelo_activo", activo),
    )


class VariedadMaiz(Base):
    """Catálogo maestro de variedades de maíz soportadas por el motor."""

    __tablename__ = "variedades_maiz"

    id = Column(String(32), primary_key=True)
    nombre = Column(String(100), nullable=False)
    descripcion = Column(Text, nullable=False)
    dias_ciclo = Column(Integer, nullable=False)
    rendimiento_potencial_tn_ha = Column(Numeric(5, 2), nullable=False)
    resistencia_sequia = Column(String(50), nullable=False)
    etapa_critica = Column(String(120), nullable=False)
    activo = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        onupdate=func.now(),
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint(
            "dias_ciclo > 0 AND rendimiento_potencial_tn_ha > 0",
            name="chk_variedades_maiz_parametros",
        ),
        Index("idx_variedades_maiz_activo", activo),
    )


class EscenarioSequia(Base):
    """Catálogo maestro de escenarios sintéticos de sequía soportados por el motor."""

    __tablename__ = "escenarios_sequia"

    id = Column(String(32), primary_key=True)
    nombre = Column(String(120), nullable=False)
    descripcion = Column(Text, nullable=False)
    modificador_temperatura_c = Column(Numeric(5, 2), nullable=False)
    multiplicador_precipitacion = Column(Numeric(5, 2), nullable=False)
    multiplicador_et0 = Column(Numeric(5, 2), nullable=False)
    lluvia_forzada_dia60_mm = Column(Numeric(6, 2), nullable=True)
    activo = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        onupdate=func.now(),
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint(
            "multiplicador_precipitacion > 0 AND multiplicador_et0 > 0",
            name="chk_escenarios_sequia_factores",
        ),
        Index("idx_escenarios_sequia_activo", activo),
    )
