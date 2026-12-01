from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import Session

from .catalogo import catalogo, obter_destino, ofertas
from .repository import PlanejamentoRepository
from .schemas import (
    AtualizarViagem, Custos, DadosFinanceiros, Despesa, DetalhesReserva,
    ItemBagagem, MetodoPagamento, Passageiro, RascunhoReserva, Viagem,
)

TAXA_POR_PASSAGEIRO = Decimal('190')
DESCONTO_PIX = Decimal('.05')


def localizar(itens, identificador):
    for item in itens:
        if item.id == identificador:
            return item
    raise HTTPException(404, 'Oferta ou item indisponível.')


def calcular_reserva(rascunho: RascunhoReserva) -> DetalhesReserva:
    viagem = rascunho.viagem
    destino = obter_destino(viagem.destino_id)
    opcoes = ofertas(destino.id)
    voo = localizar(opcoes.voos, rascunho.voo_id)
    hotel = localizar(opcoes.hoteis, rascunho.hotel_id)
    for id_ in rascunho.passeio_ids:
        localizar(opcoes.passeios, id_)
    selecionados = [p for p in opcoes.passeios if p.id in rascunho.passeio_ids]
    noites = max(1, (viagem.data_volta - viagem.data_ida).days)
    valores = {
        'voos': Decimal(str(voo.preco)) * viagem.quantidade_passageiros,
        'hotel': Decimal(str(hotel.valor_diaria)) * noites,
        'passeios': sum((Decimal(str(p.preco)) for p in selecionados), Decimal(0)),
        'taxas': TAXA_POR_PASSAGEIRO * viagem.quantidade_passageiros,
    }
    total = sum(valores.values())
    pagar = total * (1 - DESCONTO_PIX) if rascunho.metodo_pagamento == 'pix' else total
    return DetalhesReserva(
        viagem=viagem, destinos=catalogo().destinos, destino=destino,
        **opcoes.model_dump(), voo=voo, hotel=hotel, passeios_selecionados=selecionados,
        passageiros=rascunho.passageiros, metodo_pagamento=rascunho.metodo_pagamento,
        confirmada=rascunho.confirmada, codigo_reserva=rascunho.codigo_reserva,
        noites=noites, custos=Custos(**valores), total=total,
        valor_a_pagar=pagar.quantize(Decimal('.01'), rounding=ROUND_HALF_UP),
    )


class PlanejamentoService:
    def __init__(self, db: Session, usuario_id: UUID):
        self.db = db
        self.usuario_id = usuario_id
        self.repository = PlanejamentoRepository(db)

    def _reserva(self):
        registro = self.repository.obter(self.usuario_id)
        return registro, RascunhoReserva.model_validate(registro.reserva)

    def _salvar(self, registro, rascunho):
        resultado = calcular_reserva(rascunho)
        registro.reserva = rascunho.model_dump(mode='json')
        self.db.commit()
        return resultado

    @staticmethod
    def _invalidar(rascunho):
        rascunho.confirmada = False
        rascunho.codigo_reserva = None

    def obter_reserva(self):
        registro, rascunho = self._reserva()
        return self._salvar(registro, rascunho)

    def atualizar_viagem(self, dados: AtualizarViagem):
        registro, rascunho = self._reserva()
        try:
            nova = Viagem.model_validate({**rascunho.viagem.model_dump(), **dados.model_dump(exclude_unset=True)})
        except ValidationError as exc:
            raise HTTPException(422, 'Revise os dados e as datas da viagem.') from exc
        if nova != rascunho.viagem:
            self._invalidar(rascunho)
        rascunho.viagem = nova
        rascunho.passageiros = rascunho.passageiros[:nova.quantidade_passageiros]
        return self._salvar(registro, rascunho)

    def selecionar_voo(self, id_: str):
        registro, rascunho = self._reserva()
        localizar(ofertas(rascunho.viagem.destino_id).voos, id_)
        if rascunho.voo_id != id_:
            self._invalidar(rascunho)
        rascunho.voo_id = id_
        return self._salvar(registro, rascunho)

    def selecionar_hotel(self, id_: str):
        registro, rascunho = self._reserva()
        localizar(ofertas(rascunho.viagem.destino_id).hoteis, id_)
        if rascunho.hotel_id != id_:
            self._invalidar(rascunho)
        rascunho.hotel_id = id_
        return self._salvar(registro, rascunho)

    def alternar_passeio(self, id_: str):
        registro, rascunho = self._reserva()
        localizar(ofertas(rascunho.viagem.destino_id).passeios, id_)
        if id_ in rascunho.passeio_ids:
            rascunho.passeio_ids.remove(id_)
        else:
            rascunho.passeio_ids.append(id_)
        self._invalidar(rascunho)
        return self._salvar(registro, rascunho)

    def salvar_passageiros(self, passageiros: list[Passageiro]):
        registro, rascunho = self._reserva()
        if len(passageiros) != rascunho.viagem.quantidade_passageiros or not passageiros[0].email:
            raise HTTPException(422, 'Informe todos os passageiros e o e-mail do titular.')
        rascunho.passageiros = passageiros
        self._invalidar(rascunho)
        return self._salvar(registro, rascunho)

    def selecionar_pagamento(self, metodo: MetodoPagamento):
        registro, rascunho = self._reserva()
        if rascunho.metodo_pagamento != metodo:
            self._invalidar(rascunho)
        rascunho.metodo_pagamento = metodo
        return self._salvar(registro, rascunho)

    def confirmar(self, aceitou_simulacao: bool):
        registro, rascunho = self._reserva()
        if not aceitou_simulacao:
            raise HTTPException(422, 'Aceite a simulação antes de confirmar.')
        if len(rascunho.passageiros) != rascunho.viagem.quantidade_passageiros or not rascunho.passageiros[0].email:
            raise HTTPException(422, 'Preencha os dados de todos os passageiros.')
        if not rascunho.confirmada:
            rascunho.codigo_reserva = f'ROAMLY-{uuid4().hex.upper()}'
            rascunho.confirmada = True
        return self._salvar(registro, rascunho)

    def _financeiro(self, alterar=None):
        registro = self.repository.obter(self.usuario_id)
        dados = DadosFinanceiros.model_validate(registro.financeiro)
        if alterar:
            alterar(dados)
        registro.financeiro = dados.model_dump(mode='json')
        self.db.commit()
        return dados

    def obter_financeiro(self):
        return self._financeiro()

    def atualizar_orcamento(self, valor):
        return self._financeiro(lambda dados: setattr(dados, 'orcamento', valor))

    def adicionar_despesa(self, descricao, valor):
        return self._financeiro(lambda dados: dados.despesas.append(Despesa(id=str(uuid4()), descricao=descricao, valor=valor)))

    def remover_despesa(self, id_):
        def alterar(dados):
            dados.despesas = [d for d in dados.despesas if d.id != id_]
        return self._financeiro(alterar)

    def _bagagem(self, alterar=None):
        registro = self.repository.obter(self.usuario_id)
        itens = [ItemBagagem.model_validate(item) for item in registro.lista_bagagem]
        if alterar:
            alterar(itens)
        registro.lista_bagagem = [item.model_dump(mode='json') for item in itens]
        self.db.commit()
        return itens

    def obter_bagagem(self):
        return self._bagagem()

    def adicionar_item(self, descricao):
        return self._bagagem(lambda itens: itens.append(ItemBagagem(id=str(uuid4()), descricao=descricao)))

    def alternar_item(self, id_):
        def alterar(itens):
            item = localizar(itens, id_)
            item.concluido = not item.concluido
        return self._bagagem(alterar)
