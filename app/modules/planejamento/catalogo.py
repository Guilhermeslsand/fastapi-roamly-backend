"""Ofertas ilustrativas, sem consultar disponibilidade real de fornecedores."""
import json
from pathlib import Path
from fastapi import HTTPException
from sqlalchemy import select
from app.modules.planejamento.models import OfertaCatalogoModel
from app.modules.planejamento.schemas import Catalogo, Destino, Ofertas, Voo, Hotel, Passeio

_BASE = Catalogo.model_validate_json(Path(__file__).with_name('catalogo_demo.json').read_text())


def registros(db, tipo, destino_id=None):
    """Lê registros persistidos; sem sessão, usa apenas o catálogo original."""
    if db is None:
        return []
    consulta = select(OfertaCatalogoModel).where(OfertaCatalogoModel.tipo == tipo)
    if destino_id is not None:
        consulta = consulta.where(OfertaCatalogoModel.destino_id == destino_id)
    return db.scalars(consulta.order_by(OfertaCatalogoModel.item_id)).all()


def combinar(base, linhas, schema):
    itens = {item.id: item for item in base}
    for linha in linhas:
        itens[linha.item_id] = schema.model_validate(linha.dados)
    return list(itens.values())


def catalogo(db=None) -> Catalogo:
    base = _BASE.model_copy(deep=True)
    base.destinos = combinar(base.destinos, registros(db, 'destino'), Destino)
    if db is not None:
        opcoes = ofertas('nepal', db)
        base.voos, base.hoteis, base.passeios = opcoes.voos, opcoes.hoteis, opcoes.passeios
    return base


def destino_por_id(destino_id: str, db=None) -> Destino:
    for destino in combinar(_BASE.destinos, registros(db, 'destino', destino_id), Destino):
        if destino.id == destino_id:
            return destino.model_copy(deep=True)
    raise HTTPException(404, 'Destino não encontrado.')


def ofertas_base(destino: Destino) -> Ofertas:
    destino_id = destino.id
    if destino_id == 'nepal':
        return Ofertas(voos=_BASE.voos, hoteis=_BASE.hoteis, passeios=_BASE.passeios).model_copy(deep=True)
    # Ofertas determinísticas de demonstração; não atribuem horários ou conexões reais.
    voos = [Voo(id=f'{destino_id}-voo-{i}', companhia_aerea=f'Companhia Demo {i}',
        codigo=f'DEMO{i}', conexao='Direto (demo)' if i == 1 else f'{i-1} parada(s) (demo)',
        duracao='A definir', partida='A definir', chegada='A definir',
        preco=round(destino.preco * fator, 2), bagagens=1, avaliacao=avaliacao,
        quantidade_escalas=i-1, aeroporto_chegada=destino.aeroporto)
        for i, (fator, avaliacao) in enumerate([(1, 4.8), (.95, 4.6), (.88, 4.4)], 1)]
    hoteis = [Hotel(id=f'{destino_id}-hotel-{i}', nome=f'{destino.cidade} — {nome} (demo)',
        avaliacao=avaliacao, valor_diaria=round(max(120, destino.preco * fator), 2),
        tipo_quarto='Quarto duplo', comodidades=['Wi-Fi grátis', 'Café da manhã incluso'])
        for i, (nome, fator, avaliacao) in enumerate([('Boutique', .055, 4.9), ('Eco Hotel', .037, 4.7), ('Premium', .087, 5)], 1)]
    passeios = [Passeio(id=f'{destino_id}-passeio-{i}', titulo=titulo, duracao='A definir',
        descricao=f'Atividade ilustrativa em {destino.cidade}.', preco=round(destino.preco * fator, 2))
        for i, (titulo, fator) in enumerate([('Tour cultural', .05), ('Passeio panorâmico', .08), ('Experiência local', .12)], 1)]
    return Ofertas(voos=voos, hoteis=hoteis, passeios=passeios)


def ofertas(destino_id: str, db=None) -> Ofertas:
    base = ofertas_base(destino_por_id(destino_id, db))
    return Ofertas(
        voos=combinar(base.voos, registros(db, 'voo', destino_id), Voo),
        hoteis=combinar(base.hoteis, registros(db, 'hotel', destino_id), Hotel),
        passeios=combinar(base.passeios, registros(db, 'passeio', destino_id), Passeio))
