from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.users.models import UserModel
from .catalogo import reserva_inicial, bagagem_inicial
from .models import PlanejamentoModel
from .schemas import DadosFinanceiros


class PlanejamentoRepository:
    def __init__(self, db: Session):
        self.db = db

    def obter(self, usuario_id: UUID) -> PlanejamentoModel:
        """Bloqueia a linha do titular, inclusive na criação inicial concorrente."""
        self.db.execute(select(UserModel.id).where(UserModel.id == usuario_id).with_for_update()).scalar_one()
        registro = self.db.get(PlanejamentoModel, usuario_id)
        if registro is None:
            registro = PlanejamentoModel(
                usuario_id=usuario_id,
                reserva=reserva_inicial().model_dump(mode='json'),
                financeiro=DadosFinanceiros(orcamento=20000).model_dump(mode='json'),
                lista_bagagem=[i.model_dump(mode='json') for i in bagagem_inicial()],
            )
            self.db.add(registro)
            self.db.flush()
        return registro
