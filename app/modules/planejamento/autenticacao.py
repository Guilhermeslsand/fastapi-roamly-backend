"""Aliases em português: delegam toda a segurança aos serviços existentes."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from app.core.config import settings
from app.core.security import TokenType, TokenValidationError, decode_token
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


# Cookie host-only, limitado aos endpoints de autenticação. Sem Max-Age: sessão do navegador.
COOKIE_SESSAO = 'roamly_refresh_token'


def caminho_cookie() -> str:
    return f"{settings.api_v1_prefix.rstrip('/')}/autenticacao"


def validar_origem(request: Request) -> None:
    """Bloqueia CSRF (inclusive login CSRF) em operações baseadas em cookie.

    CORS sozinho não impede que um site externo envie uma requisição.
    Clientes de navegador devem enviar Origin explicitamente autorizado.
    """
    origem = request.headers.get('origin')
    if not origem or origem == 'null' or origem == '*' or origem not in settings.cors_origins:
        raise HTTPException(403, 'Origem não autorizada para autenticação. Verifique CORS_ORIGINS.')


def definir_cookie(response: Response, refresh: str) -> None:
    response.set_cookie(key=COOKIE_SESSAO, value=refresh, httponly=True,
        secure=settings.auth_cookie_secure, samesite=settings.auth_cookie_samesite,
        path=caminho_cookie())
    response.headers['Cache-Control'] = 'no-store'


def excluir_cookie(response: Response) -> None:
    response.delete_cookie(key=COOKIE_SESSAO, path=caminho_cookie(), httponly=True,
        secure=settings.auth_cookie_secure, samesite=settings.auth_cookie_samesite)
    response.headers['Cache-Control'] = 'no-store'


def tokens_resposta(dados: dict, response: Response) -> s.Tokens:
    resultado = s.Tokens(token_acesso=dados['access_token'],
        tipo_token=dados['token_type'], expira_em=dados['expires_in'],
        atualizacao_expira_em=dados['refresh_expires_in'], usuario=usuario_resposta(dados['user']))
    definir_cookie(response, dados['refresh_token'])
    return resultado


@auth_router.post('/cadastro', response_model=s.Tokens, status_code=201, dependencies=[Depends(validar_origem)])
def cadastrar(dados: s.Cadastro, response: Response, service: AuthService = Depends(get_auth_service)):
    try:
        cadastro = RegisterRequest(name=dados.nome, email=dados.email, cpf=dados.cpf, password=dados.senha)
    except ValidationError as exc:
        raise HTTPException(422, 'Dados de cadastro inválidos. Confira nome, e-mail e CPF.') from exc
    return tokens_resposta(service.register(cadastro), response)


@auth_router.post('/entrar', response_model=s.Tokens, dependencies=[Depends(validar_origem)])
def entrar(dados: s.Entrar, response: Response, service: AuthService = Depends(get_auth_service)):
    return tokens_resposta(service.login(LoginRequest(email=dados.email, password=dados.senha)), response)


@auth_router.post('/renovar', response_model=s.Tokens, dependencies=[Depends(validar_origem)])
def renovar(request: Request, response: Response, service: AuthService = Depends(get_auth_service)):
    """Restaura a sessão mesmo quando o JavaScript perdeu o access token (F5)."""
    refresh = request.cookies.get(COOKIE_SESSAO)
    if not refresh:
        raise HTTPException(401, 'Nenhuma sessão ativa.', headers={'Cache-Control': 'no-store'})
    try:
        return tokens_resposta(service.refresh(refresh), response)
    except HTTPException as exc:
        if exc.status_code != 401:
            raise  # indisponibilidade temporária não apaga a sessão
        erro = JSONResponse(status_code=401, content={'detail': exc.detail}, headers=exc.headers)
        excluir_cookie(erro)
        return erro


@auth_router.post('/sair', response_model=s.Mensagem, dependencies=[Depends(validar_origem)])
def sair(request: Request, response: Response, service: AuthService = Depends(get_auth_service)):
    """Revoga a sessão pelo JWT assinado, mesmo se o access token já expirou."""
    refresh = request.cookies.get(COOKIE_SESSAO)
    candidatos = [(refresh, TokenType.REFRESH)] if refresh else []
    # Se o navegador bloqueou o cookie, ainda permite revogar o access token ativo.
    esquema, _, access = request.headers.get('authorization', '').partition(' ')
    if esquema.lower() == 'bearer' and access:
        candidatos.append((access, TokenType.ACCESS))
    for token, tipo in candidatos:
        try:
            payload = decode_token(token, tipo)
            session_id = UUID(str(payload['sid']))
            user_id = UUID(str(payload['sub']))
        except (TokenValidationError, ValueError, KeyError, TypeError):
            continue
        service.revoke_current_session(session_id=session_id, user_id=user_id)
        break
    excluir_cookie(response)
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
