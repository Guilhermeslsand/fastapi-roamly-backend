from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field
from app.modules.auth.schemas import LoginRequest, RegisterRequest, RefreshRequest


class Cadastro(RegisterRequest):
    name: str = Field(alias='nome', min_length=2, max_length=150)
    password: str = Field(alias='senha', min_length=8, max_length=128)


class Entrar(LoginRequest):
    password: str = Field(alias='senha', min_length=1, max_length=128)


class Renovar(RefreshRequest):
    refresh_token: str = Field(alias='token_atualizacao', min_length=20, max_length=4096)


class UsuarioResposta(BaseModel):
    id: UUID
    nome: str
    email: str
    cpf: str
    papel: str
    ativo: bool
    criado_em: datetime


class Tokens(BaseModel):
    token_acesso: str
    token_atualizacao: str
    tipo_token: str
    expira_em: int
    atualizacao_expira_em: int
    usuario: UsuarioResposta


class Mensagem(BaseModel):
    mensagem: str


