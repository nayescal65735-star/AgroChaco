"""Modelo SQLAlchemy para la tabla de usuarios autenticados de AgroChaco."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.orm import relationship

from app.db.database import Base


class Usuario(Base):
    """Cuenta de usuario almacenada en PostgreSQL para autenticación JWT."""

    __tablename__ = "usuarios"

    id = Column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    email = Column(String(255), nullable=False, unique=True, index=True)
    nombre = Column(String(150), nullable=False, default="Investigador AgroChaco")
    password_hash = Column(String(255), nullable=False)
    is_active = Column(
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

    simulaciones = relationship(
        "Simulacion",
        back_populates="usuario",
    )

    def __repr__(self) -> str:
        return f"<Usuario(id={self.id}, email='{self.email}', is_active={self.is_active})>"
