"""Serializa alterações de um usuário para impedir sobrescritas concorrentes."""
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.modules.users.models import UserModel
from app.modules.planejamento.models import PlanejamentoModel


class PlanejamentoRepository:
    def __init__(self, db: Session):
        self.db = db

    def obter_bloqueado(self, usuario_id: UUID) -> PlanejamentoModel | None:
        # Bloquear a linha de usuário também protege a primeira criação do estado.
        self.db.execute(select(UserModel.id).where(UserModel.id == usuario_id).with_for_update()).scalar_one()
        return self.db.get(PlanejamentoModel, usuario_id, populate_existing=True)

    def salvar(self, usuario_id: UUID, registro: PlanejamentoModel | None, estado: dict) -> None:
        if registro is None:
            registro = PlanejamentoModel(usuario_id=usuario_id, estado=estado)
        else:
            registro.estado = estado
        self.db.add(registro)
        self.db.commit()
