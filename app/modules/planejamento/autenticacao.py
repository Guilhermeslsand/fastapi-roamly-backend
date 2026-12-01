"""Aliases em português: delegam toda a segurança aos serviços existentes."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError
from app.api.dependencies.authentication import get_current_user
from app.modules.auth.dependencies import get_auth_service
from app.modules.auth.schemas import LoginRequest, RegisterRequest, UserResponse
from app.modules.auth.service import AuthService
from app.modules.users.models import UserModel
from app.modules.users.dependencies import get_user_service
from app.modules.users.schemas import UserProfileUpdateRequest
from app.modules.users.service import UserService
from app.modules.planejamento import schemas as s

auth_router = APIRouter(prefix='/autenticacao', tags=['Autenticação (português)'])
perfil_router = APIRouter(prefix='/perfil', tags=['Planejamento de viagem'])


def usuario_resposta(usuario) -> s.UsuarioResposta:
    u = UserResponse.model_validate(usuario)
    return s.UsuarioResposta(id=u.id, nome=u.name, email=u.email, cpf=u.cpf,
        papel=u.role.value, ativo=u.is_active, criado_em=u.created_at)


def tokens_resposta(dados: dict) -> s.Tokens:
    return s.Tokens(token_acesso=dados['access_token'], token_atualizacao=dados['refresh_token'],
        tipo_token=dados['token_type'], expira_em=dados['expires_in'],
        atualizacao_expira_em=dados['refresh_expires_in'], usuario=usuario_resposta(dados['user']))


@auth_router.post('/cadastro', response_model=s.Tokens, status_code=201)
def cadastrar(dados: s.Cadastro, service: AuthService = Depends(get_auth_service)):
    try:
        cadastro = RegisterRequest(name=dados.nome, email=dados.email, cpf=dados.cpf, password=dados.senha)
    except ValidationError as exc:
        raise HTTPException(422, 'Dados de cadastro inválidos. Confira nome, e-mail e CPF.') from exc
    return tokens_resposta(service.register(cadastro))


@auth_router.post('/entrar', response_model=s.Tokens)
def entrar(dados: s.Entrar, service: AuthService = Depends(get_auth_service)):
    return tokens_resposta(service.login(LoginRequest(email=dados.email, password=dados.senha)))


@auth_router.post('/renovar', response_model=s.Tokens)
def renovar(dados: s.Renovar, service: AuthService = Depends(get_auth_service)):
    return tokens_resposta(service.refresh(dados.token_atualizacao))


@auth_router.post('/sair', response_model=s.Mensagem)
def sair(request: Request, usuario: UserModel = Depends(get_current_user), service: AuthService = Depends(get_auth_service)):
    service.revoke_current_session(session_id=request.state.auth_session_id, user_id=usuario.id)
    return s.Mensagem(mensagem='Sessão encerrada com sucesso.')


@auth_router.get('/meu-usuario', response_model=s.UsuarioResposta)
def meu_usuario(usuario: UserModel = Depends(get_current_user)):
    return usuario_resposta(usuario)


def perfil_resposta(usuario: UserModel) -> s.Perfil:
    return s.Perfil(nome=usuario.name, email=usuario.email, telefone=usuario.phone or '')


@perfil_router.get('', response_model=s.Perfil)
def consultar_perfil(usuario: UserModel = Depends(get_current_user)):
    return perfil_resposta(usuario)


@perfil_router.patch('', response_model=s.Perfil)
def atualizar_perfil(dados: s.AtualizarPerfil, usuario: UserModel = Depends(get_current_user), service: UserService = Depends(get_user_service)):
    if not dados.model_dump(exclude_none=True):
        raise HTTPException(422, 'Informe ao menos um campo para atualizar.')
    try:
        patch = UserProfileUpdateRequest(name=dados.nome, email=dados.email, phone=dados.telefone)
    except ValidationError as exc:
        raise HTTPException(422, 'Dados de perfil inválidos.') from exc
    return perfil_resposta(service.update_own_profile(user_id=usuario.id, data=patch))
