"""Regressão da edição de passageiros de reservas confirmadas, com SQLite."""
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.modules import models as _models  # registra os models relacionados
from app.modules.planejamento import schemas as s
from app.modules.planejamento.models import PlanejamentoModel, OfertaCatalogoModel
from app.modules.planejamento.repository import PlanejamentoRepository
from app.modules.planejamento.service import PlanejamentoService


@pytest.fixture
def ambiente():
    engine = create_engine('sqlite+pysqlite:///:memory:')
    ids = [uuid4(), uuid4()]
    with engine.begin() as conn:
        # A constraint de CPF da tabela original utiliza regex de PostgreSQL.
        conn.execute(text('CREATE TABLE users (id CHAR(32) PRIMARY KEY)'))
        for uid in ids:
            conn.execute(text('INSERT INTO users (id) VALUES (:id)'), {'id': uid.hex})
        PlanejamentoModel.__table__.create(conn)
        OfertaCatalogoModel.__table__.create(conn)
    yield engine, ids
    engine.dispose()


def servico(db, uid):
    return PlanejamentoService(PlanejamentoRepository(db), uid)


def passageiro(nome='Pessoa Demo', documento='DEMO001'):
    return s.Passageiro(nome=nome, passaporte=documento,
                        data_nascimento='1998-05-12', email='demo@example.com')


def confirmar(service):
    service.salvar_passageiros(s.SalvarPassageiros(passageiros=[
        passageiro(), passageiro('Outra Pessoa', 'DEMO002')]))
    return service.confirmar(s.ConfirmarReserva(aceitou_simulacao=True))


def test_edita_reserva_atual_e_preserva_valores(ambiente):
    engine, (uid, _) = ambiente
    with Session(engine) as db:
        service = servico(db, uid)
        original = confirmar(service)
        codigo = original.codigo_reserva
        service.adicionar_despesa(s.AdicionarDespesa(descricao='Transfer', valor=50), codigo)
        service.adicionar_item(s.AdicionarItem(descricao='Casaco'), codigo)
        financeiro = service.financeiro(codigo)
        bagagem = service.bagagem(codigo)
        novo = passageiro('Nome Corrigido', 'DEMO003')
        atualizado = service.atualizar_passageiro_historico(codigo, 0, novo)
        esperado = original.model_copy(deep=True)
        esperado.passageiros[0] = novo
        assert atualizado == esperado
        assert service.obter() == esperado
        assert service.confirmar(s.ConfirmarReserva(aceitou_simulacao=True)) == esperado
        assert service.financeiro(codigo) == financeiro
        assert service.bagagem(codigo) == bagagem
        assert len(service.listar_reservas()) == 1
    with Session(engine) as db:
        service = servico(db, uid)
        assert service.obter_reserva(codigo) == esperado
        assert service.obter() == esperado
        assert db.get(PlanejamentoModel, uid).estado['passageiros'][0]['nome'] == 'Nome Corrigido'


def test_edita_reserva_antiga_sem_mudar_rascunho_ou_outra_compra(ambiente):
    engine, (uid, _) = ambiente
    with Session(engine) as db:
        service = servico(db, uid)
        primeira = confirmar(service)
        service.iniciar()
        segunda = confirmar(service)
        service.iniciar()
        rascunho = service.atualizar_viagem(s.AtualizarViagem(destino_id='paris'))
        novo = passageiro('Nome Histórico', 'DEMO004')
        atualizado = service.atualizar_passageiro_historico(primeira.codigo_reserva, 1, novo)
        assert atualizado.passageiros[1] == novo
        assert atualizado.passageiros[0] == primeira.passageiros[0]
        assert service.obter() == rascunho
        assert service.obter_reserva(segunda.codigo_reserva) == segunda
        assert len(service.listar_reservas()) == 2
    with Session(engine) as db:
        assert servico(db, uid).obter_reserva(primeira.codigo_reserva) == atualizado


def test_isolamento_por_usuario(ambiente):
    engine, (a, b) = ambiente
    with Session(engine) as db:
        original = confirmar(servico(db, a))
        outro = servico(db, b)
        outro.obter()
        with pytest.raises(HTTPException) as exc:
            outro.atualizar_passageiro_historico(original.codigo_reserva, 0, passageiro('Inválido'))
        assert exc.value.status_code == 404
        db.rollback()
        assert servico(db, a).obter_reserva(original.codigo_reserva) == original


@pytest.mark.parametrize('indice', [-1, 2, 100])
def test_indice_invalido_nao_persiste(ambiente, indice):
    engine, (uid, _) = ambiente
    with Session(engine) as db:
        service = servico(db, uid)
        original = confirmar(service)
        with pytest.raises(HTTPException) as exc:
            service.atualizar_passageiro_historico(original.codigo_reserva, indice, passageiro('Inválido'))
        assert exc.value.status_code == 404
        db.rollback()
        assert service.obter_reserva(original.codigo_reserva) == original


def test_documento_duplicado_nao_persiste(ambiente):
    engine, (uid, _) = ambiente
    with Session(engine) as db:
        service = servico(db, uid)
        original = confirmar(service)
        with pytest.raises(HTTPException) as exc:
            service.atualizar_passageiro_historico(original.codigo_reserva, 0, passageiro('Novo', ' demo002 '))
        assert exc.value.status_code == 422
        db.rollback()
        assert service.obter_reserva(original.codigo_reserva) == original


def test_codigo_inexistente_e_rascunho_nao_sao_editados(ambiente):
    engine, (uid, _) = ambiente
    with Session(engine) as db:
        service = servico(db, uid)
        rascunho = service.obter()
        with pytest.raises(HTTPException) as exc:
            service.atualizar_passageiro_historico('ROAM-INEXISTENTE', 0, passageiro())
        assert exc.value.status_code == 404
        db.rollback()
        assert service.obter() == rascunho


def test_schema_rejeita_campos_extras_e_dados_invalidos():
    dados = passageiro().model_dump(mode='json')
    for campos in [{'total': 0}, {'nome': ''}, {'email': 'invalido'}, {'data_nascimento': '9999-01-01'}]:
        with pytest.raises(ValidationError):
            s.Passageiro.model_validate({**dados, **campos})
