from fastapi import Depends
from sqlalchemy.orm import Session

from app.api.dependencies.authentication import get_current_user
from app.database.connection_sync import get_db
from app.modules.users.models import UserModel
from .service import PlanejamentoService


def get_planejamento_service(db: Session = Depends(get_db), usuario: UserModel = Depends(get_current_user)) -> PlanejamentoService:
    return PlanejamentoService(db, usuario.id)
