from fastapi import APIRouter, Depends, Request

from app.api.dependencies.authentication import get_current_user
from app.modules.auth.dependencies import get_auth_service
from app.modules.auth.service import AuthService
from app.modules.users.models import UserModel

from .auth_schemas import Cadastro, Entrar, Renovar, UsuarioResposta, Tokens, Mensagem

router = APIRouter(prefix='/autenticacao', tags=['Autenticação (português)'])


def usuario_resposta(usuario: UserModel):
    return UsuarioResposta(id=usuario.id, nome=usuario.name, email=usuario.email, cpf=usuario.cpf,
                           papel=usuario.role.value, ativo=usuario.is_active, criado_em=usuario.created_at)


def tokens(dados):
    return Tokens(token_acesso=dados['access_token'], token_atualizacao=dados['refresh_token'],
                  tipo_token=dados['token_type'], expira_em=dados['expires_in'],
                  atualizacao_expira_em=dados['refresh_expires_in'], usuario=usuario_resposta(dados['user']))


@router.post('/cadastro', response_model=Tokens, status_code=201)
def cadastrar(dados: Cadastro, servico: AuthService = Depends(get_auth_service)):
    return tokens(servico.register(dados))


@router.post('/entrar', response_model=Tokens)
def entrar(dados: Entrar, servico: AuthService = Depends(get_auth_service)):
    return tokens(servico.login(dados))


@router.post('/renovar', response_model=Tokens)
def renovar(dados: Renovar, servico: AuthService = Depends(get_auth_service)):
    return tokens(servico.refresh(dados.refresh_token))


@router.post('/sair', response_model=Mensagem)
def sair(request: Request, usuario: UserModel = Depends(get_current_user), servico: AuthService = Depends(get_auth_service)):
    servico.revoke_current_session(session_id=request.state.auth_session_id, user_id=usuario.id)
    return Mensagem(mensagem='Sessão encerrada com sucesso.')


@router.get('/meu-usuario', response_model=UsuarioResposta)
def meu_usuario(usuario: UserModel = Depends(get_current_user)):
    return usuario_resposta(usuario)
