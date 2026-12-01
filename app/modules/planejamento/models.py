"""Estado de planejamento demonstrativo, isolado por usuário autenticado."""
from uuid import UUID
from sqlalchemy import ForeignKey, JSON, Uuid, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.database.base import Base
from app.database.mixins import TimestampMixin


class PlanejamentoModel(TimestampMixin, Base):
    __tablename__ = 'planejamentos_roamly'
    usuario_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    estado: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, 'postgresql'), nullable=False)


class OfertaCatalogoModel(Base):
    """Um registro por destino, voo, hospedagem ou passeio/extra de demonstração."""
    __tablename__ = 'catalogo_roamly'
    tipo: Mapped[str] = mapped_column(String(20), primary_key=True)
    destino_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    item_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    dados: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, 'postgresql'), nullable=False)
