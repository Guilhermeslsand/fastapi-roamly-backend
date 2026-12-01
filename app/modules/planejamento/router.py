from fastapi import APIRouter, Depends, Query

from app.api.dependencies.authentication import get_current_user
from app.modules.users.dependencies import get_user_service
from app.modules.users.models import UserModel
from app.modules.users.schemas import UserProfileUpdateRequest
from app.modules.users.service import UserService
from .catalogo import catalogo, obter_destino, ofertas
from .dependencies import get_planejamento_service
from .schemas import (
    AdicionarDespesa, AdicionarItem, AtualizarOrcamento, AtualizarPerfil, AtualizarViagem,
    Catalogo, ConfirmarReserva, DadosFinanceiros, Destino, DetalhesReserva, Estilo,
    Hotel, ItemBagagem, Ofertas, Passeio, Perfil, SalvarPassageiros, SelecionarHotel,
    SelecionarPagamento, SelecionarVoo, Voo,
)
from .service import PlanejamentoService
from typing import Annotated

router = APIRouter(tags=['Planejamento de viagem'])
Servico = Annotated[PlanejamentoService, Depends(get_planejamento_service)]
Usuario = Annotated[UserModel, Depends(get_current_user)]


@router.get('/catalogo', response_model=Catalogo, summary='Catálogo de demonstração (ofertas base do Nepal)')
def consultar_catalogo():
    return catalogo()


@router.get('/destinos', response_model=list[Destino], summary='Listar destinos da demonstração')
def listar_destinos(estilo: Estilo | None = None, busca: str | None = Query(None, max_length=100)):
    return [d for d in catalogo().destinos if (estilo is None or d.estilo == estilo) and
            (not busca or busca.casefold() in f'{d.cidade} {d.pais} {d.aeroporto}'.casefold())]


@router.get('/destinos/{destino_id}', response_model=Destino)
def consultar_destino(destino_id: str):
    return obter_destino(destino_id)


@router.get('/destinos/{destino_id}/ofertas', response_model=Ofertas)
def consultar_ofertas(destino_id: str):
    return ofertas(destino_id)


@router.get('/destinos/{destino_id}/voos', response_model=list[Voo])
def listar_voos(destino_id: str):
    return ofertas(destino_id).voos


@router.get('/destinos/{destino_id}/hoteis', response_model=list[Hotel])
def listar_hoteis(destino_id: str):
    return ofertas(destino_id).hoteis


@router.get('/destinos/{destino_id}/passeios', response_model=list[Passeio])
def listar_passeios(destino_id: str):
    return ofertas(destino_id).passeios


@router.get('/reserva', response_model=DetalhesReserva)
def consultar_reserva(servico: Servico):
    return servico.obter_reserva()


@router.patch('/reserva/viagem', response_model=DetalhesReserva)
def atualizar_viagem(dados: AtualizarViagem, servico: Servico):
    return servico.atualizar_viagem(dados)


@router.put('/reserva/voo', response_model=DetalhesReserva)
def selecionar_voo(dados: SelecionarVoo, servico: Servico):
    return servico.selecionar_voo(dados.voo_id)


@router.put('/reserva/hotel', response_model=DetalhesReserva)
def selecionar_hotel(dados: SelecionarHotel, servico: Servico):
    return servico.selecionar_hotel(dados.hotel_id)


@router.post('/reserva/passeios/{passeio_id}/alternar', response_model=DetalhesReserva)
def alternar_passeio(passeio_id: str, servico: Servico):
    return servico.alternar_passeio(passeio_id)


@router.put('/reserva/passageiros', response_model=DetalhesReserva)
def salvar_passageiros(dados: SalvarPassageiros, servico: Servico):
    return servico.salvar_passageiros(dados.passageiros)


@router.put('/reserva/pagamento', response_model=DetalhesReserva)
def selecionar_pagamento(dados: SelecionarPagamento, servico: Servico):
    return servico.selecionar_pagamento(dados.metodo_pagamento)


@router.post('/reserva/confirmar', response_model=DetalhesReserva)
def confirmar_reserva(dados: ConfirmarReserva, servico: Servico):
    return servico.confirmar(dados.aceitou_simulacao)


@router.get('/financeiro', response_model=DadosFinanceiros)
def consultar_financeiro(servico: Servico):
    return servico.obter_financeiro()


@router.patch('/financeiro/orcamento', response_model=DadosFinanceiros)
def atualizar_orcamento(dados: AtualizarOrcamento, servico: Servico):
    return servico.atualizar_orcamento(dados.orcamento)


@router.post('/financeiro/despesas', response_model=DadosFinanceiros, status_code=201)
def adicionar_despesa(dados: AdicionarDespesa, servico: Servico):
    return servico.adicionar_despesa(dados.descricao, dados.valor)


@router.delete('/financeiro/despesas/{despesa_id}', response_model=DadosFinanceiros)
def remover_despesa(despesa_id: str, servico: Servico):
    return servico.remover_despesa(despesa_id)


@router.get('/lista-bagagem', response_model=list[ItemBagagem])
def consultar_bagagem(servico: Servico):
    return servico.obter_bagagem()


@router.post('/lista-bagagem', response_model=list[ItemBagagem], status_code=201)
def adicionar_item(dados: AdicionarItem, servico: Servico):
    return servico.adicionar_item(dados.descricao)


@router.post('/lista-bagagem/{item_id}/alternar', response_model=list[ItemBagagem])
def alternar_item(item_id: str, servico: Servico):
    return servico.alternar_item(item_id)


def perfil(usuario: UserModel) -> Perfil:
    return Perfil(nome=usuario.name, email=usuario.email, telefone=usuario.phone or '')


@router.get('/perfil', response_model=Perfil)
def consultar_perfil(usuario: Usuario):
    return perfil(usuario)


@router.patch('/perfil', response_model=Perfil)
def atualizar_perfil(dados: AtualizarPerfil, usuario: Usuario, servico: UserService = Depends(get_user_service)):
    mapa = {'nome': 'name', 'email': 'email', 'telefone': 'phone'}
    alteracoes = {mapa[k]: v for k, v in dados.model_dump(exclude_unset=True).items()}
    return perfil(servico.update_own_profile(user_id=usuario.id, data=UserProfileUpdateRequest(**alteracoes)))
