"""Rotas compatíveis com o frontend React, preservando a API comercial em inglês."""
from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session
from app.database.connection_sync import get_db
from app.modules.planejamento import schemas as s
from app.modules.planejamento.catalogo import catalogo, destino_por_id, ofertas
from app.modules.planejamento.dependencies import get_planejamento_service
from app.modules.planejamento.service import PlanejamentoService

router = APIRouter(tags=['Planejamento de viagem'])


@router.get('/catalogo', response_model=s.Catalogo)
def consultar_catalogo(db: Session = Depends(get_db)):
    return catalogo(db)


@router.get('/destinos', response_model=list[s.Destino])
def listar_destinos(estilo: s.Estilo | None = None, busca: str | None = Query(None, max_length=100), db: Session = Depends(get_db)):
    termo = (busca or '').strip().casefold()
    return [d for d in catalogo(db).destinos if (estilo is None or d.estilo == estilo)
            and termo in f'{d.cidade} {d.pais} {d.descricao}'.casefold()]


@router.get('/destinos/{destino_id}', response_model=s.Destino)
def consultar_destino(destino_id: str, db: Session = Depends(get_db)):
    return destino_por_id(destino_id, db)


@router.get('/destinos/{destino_id}/ofertas', response_model=s.Ofertas)
def consultar_ofertas(destino_id: str, db: Session = Depends(get_db)):
    return ofertas(destino_id, db)


@router.get('/destinos/{destino_id}/voos', response_model=list[s.Voo])
def listar_voos(destino_id: str, db: Session = Depends(get_db)):
    return ofertas(destino_id, db).voos


@router.get('/destinos/{destino_id}/hoteis', response_model=list[s.Hotel])
def listar_hoteis(destino_id: str, db: Session = Depends(get_db)):
    return ofertas(destino_id, db).hoteis


@router.get('/destinos/{destino_id}/passeios', response_model=list[s.Passeio])
def listar_passeios(destino_id: str, db: Session = Depends(get_db)):
    return ofertas(destino_id, db).passeios


@router.get('/reserva', response_model=s.DetalhesReserva)
def consultar_reserva(service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.obter()


@router.post('/reserva/nova', response_model=s.DetalhesReserva)
def iniciar_reserva(service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.iniciar()


@router.patch('/reserva/viagem', response_model=s.DetalhesReserva)
def atualizar_viagem(dados: s.AtualizarViagem, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.atualizar_viagem(dados)


@router.put('/reserva/voo', response_model=s.DetalhesReserva)
def selecionar_voo(dados: s.SelecionarVoo, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.selecionar('voo_id', dados.voo_id)


@router.put('/reserva/hotel', response_model=s.DetalhesReserva)
def selecionar_hotel(dados: s.SelecionarHotel, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.selecionar('hotel_id', dados.hotel_id)


@router.post('/reserva/passeios/{passeio_id}/alternar', response_model=s.DetalhesReserva)
def alternar_passeio(passeio_id: str, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.alternar_passeio(passeio_id)


@router.put('/reserva/passageiros', response_model=s.DetalhesReserva)
def salvar_passageiros(dados: s.SalvarPassageiros, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.salvar_passageiros(dados)


@router.put('/reserva/pagamento', response_model=s.DetalhesReserva)
def selecionar_pagamento(dados: s.SelecionarPagamento, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.selecionar_pagamento(dados)


@router.post('/reserva/confirmar', response_model=s.DetalhesReserva)
def confirmar_reserva(dados: s.ConfirmarReserva, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.confirmar(dados)


@router.get('/reserva/roteiro', response_model=s.Roteiro)
def consultar_roteiro(service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.roteiro()


@router.get('/financeiro', response_model=s.DadosFinanceiros)
def consultar_financeiro(service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.financeiro()


@router.patch('/financeiro/orcamento', response_model=s.DadosFinanceiros)
def atualizar_orcamento(dados: s.AtualizarOrcamento, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.atualizar_orcamento(dados)


@router.post('/financeiro/despesas', response_model=s.DadosFinanceiros, status_code=201)
def adicionar_despesa(dados: s.AdicionarDespesa, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.adicionar_despesa(dados)


@router.delete('/financeiro/despesas/{despesa_id}', response_model=s.DadosFinanceiros)
def remover_despesa(despesa_id: str, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.remover_despesa(despesa_id)


@router.get('/lista-bagagem', response_model=list[s.ItemBagagem])
def consultar_bagagem(service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.bagagem()


@router.post('/lista-bagagem', response_model=list[s.ItemBagagem], status_code=201)
def adicionar_item(dados: s.AdicionarItem, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.adicionar_item(dados)


@router.post('/lista-bagagem/{item_id}/alternar', response_model=list[s.ItemBagagem])
def alternar_item(item_id: str, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.alternar_item(item_id)


@router.get('/reservas', response_model=list[s.ResumoReserva])
def listar_reservas(service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.listar_reservas()


@router.get('/reservas/{codigo}', response_model=s.DetalhesReserva)
def consultar_reserva_especifica(codigo: str, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.obter_reserva(codigo)


@router.patch('/reservas/{codigo}/passageiros/{indice}', response_model=s.DetalhesReserva)
def atualizar_passageiro_historico(
    codigo: str,
    dados: s.Passageiro,
    indice: int = Path(ge=0, description='Índice do passageiro, começando em zero.'),
    service: PlanejamentoService = Depends(get_planejamento_service),
):
    return service.atualizar_passageiro_historico(codigo, indice, dados)


@router.get('/reservas/{codigo}/financeiro', response_model=s.DadosFinanceirosReserva)
def financeiro_reserva(codigo: str, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.financeiro(codigo=codigo)


@router.patch('/reservas/{codigo}/financeiro/orcamento', response_model=s.DadosFinanceirosReserva)
def orcamento_reserva(codigo: str, dados: s.AtualizarOrcamento, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.atualizar_orcamento(dados, codigo=codigo)


@router.post('/reservas/{codigo}/financeiro/despesas', response_model=s.DadosFinanceirosReserva)
def despesa_reserva(codigo: str, dados: s.AdicionarDespesa, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.adicionar_despesa(dados, codigo=codigo)


@router.delete('/reservas/{codigo}/financeiro/despesas/{despesa_id}', response_model=s.DadosFinanceirosReserva)
def remover_despesa_reserva(codigo: str, despesa_id: str, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.remover_despesa(despesa_id, codigo=codigo)


@router.get('/reservas/{codigo}/lista-bagagem', response_model=list[s.ItemBagagem])
def bagagem_reserva(codigo: str, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.bagagem(codigo=codigo)


@router.post('/reservas/{codigo}/lista-bagagem', response_model=list[s.ItemBagagem])
def adicionar_item_reserva(codigo: str, dados: s.AdicionarItem, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.adicionar_item(dados, codigo=codigo)


@router.post('/reservas/{codigo}/lista-bagagem/{item_id}/alternar', response_model=list[s.ItemBagagem])
def alternar_item_reserva(codigo: str, item_id: str, service: PlanejamentoService = Depends(get_planejamento_service)):
    return service.alternar_item(item_id, codigo=codigo)
