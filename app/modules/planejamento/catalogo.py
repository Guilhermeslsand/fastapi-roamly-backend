"""Ofertas ilustrativas reproduzidas do mock React; sem integração comercial."""
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from fastapi import HTTPException

from .schemas import Catalogo, Destino, ItemBagagem, Ofertas, RascunhoReserva, Viagem

_dados = json.loads(Path(__file__).with_name('catalogo_demo.json').read_text(encoding='utf-8'))
_catalogo = Catalogo.model_validate({k: v for k, v in _dados.items() if k != 'lista_bagagem'})


def catalogo() -> Catalogo:
    return _catalogo.model_copy(deep=True)


def obter_destino(destino_id: str) -> Destino:
    for destino in _catalogo.destinos:
        if destino.id == destino_id:
            return destino.model_copy(deep=True)
    raise HTTPException(404, 'Destino indisponível.')


def ofertas(destino_id: str) -> Ofertas:
    destino = obter_destino(destino_id)
    dados = catalogo()
    if destino_id != 'nepal':
        for i, voo in enumerate(dados.voos):
            voo.companhia_aerea = f'Companhia {i+1} (demo)'
            voo.codigo = f'0{i+1}'
            voo.conexao = 'Conexão ilustrativa'
            voo.duracao = voo.partida = voo.chegada = 'A confirmar'
            voo.preco = float((Decimal(str(destino.preco)) * Decimal(('1', '.95', '.88')[i])).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        for i, hotel in enumerate(dados.hoteis):
            hotel.nome = f"{destino.cidade} — {('Hotel Boutique', 'Eco Hotel', 'Hotel Premium')[i]} (demo)"
        for i, passeio in enumerate(dados.passeios):
            passeio.titulo = ('Passeio panorâmico', 'Tour cultural', 'Experiência na natureza')[i]
            passeio.descricao = f'Experiência ilustrativa em {destino.cidade}.'
    return Ofertas(voos=dados.voos, hoteis=dados.hoteis, passeios=dados.passeios)


def reserva_inicial() -> RascunhoReserva:
    return RascunhoReserva(
        viagem=Viagem(origem='São Paulo (GRU)', destino_id='nepal', data_ida='2027-05-12',
                      data_volta='2027-05-25', quantidade_passageiros=2, motivo='lazer', estilo='neve'),
        voo_id='qatar', hotel_id='himalayan', passeio_ids=['everest'],
    )


def bagagem_inicial() -> list[ItemBagagem]:
    return [ItemBagagem.model_validate(item) for item in _dados['lista_bagagem']]
