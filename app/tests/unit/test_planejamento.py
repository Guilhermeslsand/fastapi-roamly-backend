"""Testes de regras e persistência do novo agregado (SQLite para teste isolado)."""
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.modules.planejamento.catalogo import catalogo, ofertas, reserva_inicial
from app.modules.planejamento.models import PlanejamentoModel
from app.modules.planejamento.schemas import AtualizarViagem, Passageiro, AdicionarDespesa, AtualizarOrcamento
from app.modules.planejamento.service import PlanejamentoService, calcular_reserva
from app.modules import models as _models  # register related ORM models


@pytest.fixture
def ambiente():
    engine = create_engine('sqlite+pysqlite:///:memory:')
    ids = [uuid4(), uuid4()]
    with engine.begin() as conn:
        # Apenas a chave é necessária para testar o agregado. A tabela original
        # contém constraints específicas de PostgreSQL, cobertas pelos testes legados.
        conn.execute(text('CREATE TABLE users (id CHAR(32) PRIMARY KEY)'))
        for uid in ids:
            conn.execute(text('INSERT INTO users (id) VALUES (:id)'), {'id': uid.hex})
        PlanejamentoModel.__table__.create(conn)
    yield engine, ids
    engine.dispose()


def test_catalogo_e_cotacao():
    assert len(catalogo().destinos) == 12
    assert ofertas('rio').voos[1].preco == 1425
    r = calcular_reserva(reserva_inicial())
    assert r.noites == 13
    assert r.total == 15870
    assert r.custos.model_dump() == {'voos': 10400, 'hotel': 3640, 'passeios': 1450, 'taxas': 380}
    assert set(r.model_dump()) >= {'viagem', 'destinos', 'destino', 'voos', 'voo', 'hoteis', 'hotel', 'passeios', 'passeios_selecionados', 'passageiros', 'metodo_pagamento', 'confirmada', 'codigo_reserva', 'noites', 'custos', 'total', 'valor_a_pagar'}


def test_reserva_persistida_e_isolada(ambiente):
    engine, (a, b) = ambiente
    with Session(engine) as db:
        s = PlanejamentoService(db, a)
        s.atualizar_viagem(AtualizarViagem(destino_id='rio', quantidade_passageiros=3, estilo='praia'))
        s.selecionar_voo('emirates')
        s.selecionar_hotel('eco')
        s.alternar_passeio('durbar')
        r = s.selecionar_pagamento('pix')
        assert r.valor_a_pagar == round(r.total * .95, 2)
    with Session(engine) as db:
        r2 = PlanejamentoService(db, a).obter_reserva()
        assert r2 == r
        assert PlanejamentoService(db, b).obter_reserva().destino.id == 'nepal'


def test_confirmacao_e_invalidacao(ambiente):
    engine, (a, _) = ambiente
    with Session(engine) as db:
        s = PlanejamentoService(db, a)
        with pytest.raises(HTTPException, match='passageiros'):
            s.confirmar(True)
        passageiros = [Passageiro(nome=f'Demo {i}', passaporte=f'DEMO{i}', data_nascimento='1995-08-14', email=f'demo{i}@example.com') for i in range(2)]
        s.salvar_passageiros(passageiros)
        with pytest.raises(HTTPException, match='Aceite'):
            s.confirmar(False)
        r = s.confirmar(True)
        assert r.confirmada and r.codigo_reserva
        assert s.confirmar(True).codigo_reserva == r.codigo_reserva
        r = s.atualizar_viagem(AtualizarViagem(quantidade_passageiros=1))
        assert not r.confirmada and r.codigo_reserva is None and len(r.passageiros) == 1


def test_rejeita_dados_invalidos_sem_salvar(ambiente):
    engine, (a, _) = ambiente
    with Session(engine) as db:
        s = PlanejamentoService(db, a)
        r = s.obter_reserva()
        for acao in [lambda: s.selecionar_voo('inexistente'), lambda: s.atualizar_viagem(AtualizarViagem(destino_id='inexistente')), lambda: s.atualizar_viagem(AtualizarViagem(data_volta='2020-01-01'))]:
            with pytest.raises(HTTPException):
                acao()
            db.rollback()
            assert s.obter_reserva() == r
    for cls, valores in [(AtualizarViagem, {'quantidade_passageiros': 7}), (AtualizarViagem, {'origem': None}), (AdicionarDespesa, {'descricao': 'Teste', 'valor': 0}), (AdicionarDespesa, {'descricao': 'Teste', 'valor': 1.001}), (AtualizarOrcamento, {'orcamento': 0})]:
        with pytest.raises(ValidationError):
            cls(**valores)


def test_financeiro_e_bagagem(ambiente):
    engine, (a, b) = ambiente
    with Session(engine) as db:
        s = PlanejamentoService(db, a)
        s.atualizar_orcamento(25000)
        dados = s.adicionar_despesa('Transfer', 125.50)
        id_ = dados.despesas[0].id
        itens = s.adicionar_item('Casaco')
        id_item = itens[-1].id
        assert s.alternar_item(id_item)[-1].concluido
    with Session(engine) as db:
        s = PlanejamentoService(db, a)
        assert s.obter_financeiro().orcamento == 25000
        assert s.obter_financeiro().despesas[0].valor == 125.50
        assert s.remover_despesa(id_).despesas == []
        assert s.obter_bagagem()[-1].concluido
        outro = PlanejamentoService(db, b)
        assert outro.obter_financeiro().orcamento == 20000
        assert len(outro.obter_bagagem()) == 6


def test_autenticacao_em_portugues_reutiliza_validadores_legados():
    from app.modules.planejamento.auth_schemas import Cadastro, Entrar, Renovar
    cadastro = Cadastro(nome='  Pessoa Demo ', cpf='529.982.247-25', email='TESTE@example.com', senha='SenhaTeste123')
    assert cadastro.name == 'Pessoa Demo'
    assert cadastro.cpf == '52998224725'
    assert cadastro.email == 'teste@example.com'
    assert Entrar(email='teste@example.com', senha='123').password == '123'
    assert Renovar(token_atualizacao='x'*30).refresh_token == 'x'*30
    assert 'nome' in Cadastro.model_json_schema()['properties']
    with pytest.raises(ValidationError):
        Cadastro(nome='Pessoa Demo', cpf='11111111111', email='teste@example.com', senha='SenhaTeste123')
    with pytest.raises(ValidationError):
        Cadastro(nome='Pessoa Demo', cpf='52998224725', email='teste@example.com', senha='SenhaTeste123', papel='admin')
