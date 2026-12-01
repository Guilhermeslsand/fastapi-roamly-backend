"""Seed completo do Roamly (somente ambientes de desenvolvimento/teste).

Copie para app/scripts/seed_all.py e execute da raiz do backend:
    python -m app.scripts.seed_all --dry-run
    python -m app.scripts.seed_all

A senha dos novos usuários é solicitada sem eco, ou lida de SEED_PASSWORD.
Não apaga dados, não redefine senhas e não altera registros existentes,
exceto a baixa de vagas ao inserir uma nova compra em pacote do próprio seed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from getpass import getpass
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.database.connection_sync import SessionLocal
from app.domains.shared.enums import PaymentMethod, PaymentStatus, PurchaseStatus, UserRole
from app.modules.models import (
    DestinationModel, PaymentModel, PlanejamentoModel, PurchaseModel,
    TravelPackageModel, UserModel,
)
from app.modules.planejamento.catalogo import bagagem_inicial, catalogo, ofertas
from app.modules.planejamento.schemas import DadosFinanceiros, Despesa, Passageiro, RascunhoReserva, Viagem
from app.modules.planejamento.service import calcular_reserva
from app.scripts.seed_catalog import _get_or_create_destinations, _get_or_create_packages, _invalidate_catalog_cache

LOG = logging.getLogger(__name__)

# Um cenário por cliente, evitando sobreposição de períodos por usuário.
CENARIOS = (
    ('Ana Demo', 'nepal', 'Kathmandu', 30, 13, 2, PurchaseStatus.CONFIRMED, PaymentStatus.APPROVED, 'pix'),
    ('Bruno Demo', 'bariloche', 'Bariloche', 60, 7, 1, PurchaseStatus.CONFIRMED, PaymentStatus.APPROVED, 'cartao'),
    ('Carla Demo', 'rio', 'Rio de Janeiro', -35, 5, 2, PurchaseStatus.COMPLETED, PaymentStatus.APPROVED, 'cartao'),
    ('Diego Demo', 'innsbruck', 'Innsbruck', 90, 8, 1, PurchaseStatus.PENDING, PaymentStatus.PENDING, 'boleto'),
    ('Elisa Demo', 'phuket', 'Phuket', 120, 10, 2, PurchaseStatus.CANCELLED, PaymentStatus.REFUNDED, 'pix'),
    ('Felipe Demo', 'machu-picchu', 'Machu Picchu', 150, 6, 1, PurchaseStatus.CANCELLED, PaymentStatus.DECLINED, 'cartao'),
)


def id_seed(chave: str):
    return uuid5(NAMESPACE_URL, f'roamly.example/seed-completo/v1/{chave}')


def cpf_demo(indice: int) -> str:
    # CPF sintético com dígitos verificadores válidos, nunca obtido de pessoas reais.
    digitos = [int(c) for c in f'{970001230 + indice:09d}']
    for peso in (10, 11):
        resto = sum(n * p for n, p in zip(digitos, range(peso, 1, -1))) * 10 % 11
        digitos.append(0 if resto == 10 else resto)
    return ''.join(map(str, digitos))


def usuario(db: Session, chave: str, nome: str, indice: int, senha: str, papel: UserRole, contagem: dict):
    identificador = id_seed(f'usuario/{chave}')
    existente = db.get(UserModel, identificador)
    if existente is not None:
        if existente.role != papel or not existente.is_active:
            raise ValueError(f'Usuário seed {chave} foi desativado ou teve seu papel alterado. Não será sobrescrito.')
        return existente
    email = f'{chave}@roamly.example.com'
    cpf = cpf_demo(indice)
    if db.scalar(select(UserModel.id).where((func.lower(UserModel.email) == email) | (UserModel.cpf == cpf)).limit(1)):
        raise ValueError(f'Email ou CPF de demonstração já existe para outro usuário: {email}. Nada será sobrescrito.')
    registro = UserModel(id=identificador, name=nome, email=email, cpf=cpf,
                           password_hash=hash_password(senha), role=papel, is_active=True, phone='')
    db.add(registro)
    db.flush()
    contagem['users'] += 1
    return registro


def destinos_front(db: Session, contagem: dict):
    # Reaproveita os destinos nacionais existentes do seed original, evitando duplicar Rio/Bonito etc.
    resultado = {}
    for item in catalogo().destinos:
        registro = db.get(DestinationModel, id_seed(f'destino/{item.id}'))
        if registro is None:
            registro = db.scalar(select(DestinationModel).where(
                func.lower(DestinationModel.name) == func.lower(item.cidade),
                func.lower(DestinationModel.country) == func.lower(item.pais),
            ).order_by(DestinationModel.id).limit(1))
        if registro is None:
            registro = DestinationModel(id=id_seed(f'destino/{item.id}'), name=item.cidade,
                                        country=item.pais, description=item.descricao, is_active=True)
            db.add(registro)
            db.flush()
            contagem['destinations'] += 1
        resultado[item.id] = registro
    return resultado


def pacote_demo(db, indice, cenario, origem, destino, admin, hoje, contagem):
    _, _, cidade, deslocamento, noites, _, _, _, _ = cenario
    identificador = id_seed(f'pacote/{indice}')
    registro = db.scalar(select(TravelPackageModel).where(TravelPackageModel.id == identificador).with_for_update())
    if registro is None:
        if not origem.is_active or not destino.is_active:
            raise ValueError(f'Destino ou origem desativado para o cenário {cidade}.')
        ida = hoje + timedelta(days=deslocamento)
        preco = Decimal(str(ofertas(cenario[1]).voos[0].preco)) + Decimal('1200.00')
        registro = TravelPackageModel(id=identificador, title=f'[DEMO] {cidade} — cenário {indice}',
            description='Pacote fictício para testar compras e dashboard.', origin_id=origem.id,
            destination_id=destino.id, departure_date=ida, return_date=ida + timedelta(days=noites),
            price=preco, cost_price=(preco * Decimal('.70')).quantize(Decimal('.01')),
            total_seats=20, available_seats=20, is_active=True, created_by=admin.id)
        db.add(registro)
        db.flush()
        contagem['travel_packages'] += 1
    return registro


def compra_demo(db, indice, cenario, cliente, pacote, agora, contagem):
    quantidade, status, status_pagamento = cenario[5:8]
    identificador = id_seed(f'compra/{indice}')
    if db.get(PurchaseModel, identificador) is not None:
        return  # Não altera compra/pagamento/vagas já existentes.
    ocupa_vagas = status in (PurchaseStatus.CONFIRMED, PurchaseStatus.COMPLETED)
    if not pacote.is_active or (ocupa_vagas and pacote.available_seats < quantidade):
        raise ValueError(f'Pacote {pacote.title} indisponível ou sem vagas.')
    if ocupa_vagas and db.scalar(select(PurchaseModel.id).where(
        PurchaseModel.user_id == cliente.id,
        PurchaseModel.status.in_([PurchaseStatus.CONFIRMED, PurchaseStatus.COMPLETED]),
        PurchaseModel.departure_date <= pacote.return_date,
        PurchaseModel.return_date >= pacote.departure_date,
    ).limit(1)):
        raise ValueError(f'Cliente {cliente.email} possui viagem em período sobreposto.')
    valor = pacote.price * quantidade
    # Mesmo fingerprint usado pelo checkout original (pagamentos legados só aceitam cartão).
    payload = {'package_id': str(pacote.id), 'quantity': quantidade, 'payment_method': PaymentMethod.CREDIT_CARD.value}
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    antecedencia = 45 if status == PurchaseStatus.COMPLETED else indice
    comprado_em = min(agora - timedelta(days=antecedencia),
                      datetime.combine(pacote.departure_date, datetime.min.time(), tzinfo=timezone.utc) - timedelta(days=1))
    compra = PurchaseModel(id=identificador, user_id=cliente.id, package_id=pacote.id,
        quantity=quantidade, total_amount=valor, cost_amount=pacote.cost_price * quantidade if pacote.cost_price is not None else None,
        departure_date=pacote.departure_date, return_date=pacote.return_date,
        idempotency_key=f'seed-completo-v1-{indice}', idempotency_fingerprint=fingerprint,
        status=status, purchased_at=comprado_em, created_at=comprado_em, updated_at=comprado_em)
    db.add(compra)
    db.flush()
    pago = status_pagamento in (PaymentStatus.APPROVED, PaymentStatus.REFUNDED)
    db.add(PaymentModel(id=id_seed(f'pagamento/{indice}'), purchase_id=compra.id, amount=valor,
        method=PaymentMethod.CREDIT_CARD, status=status_pagamento,
        transaction_reference=f'SIM-SEED-{id_seed(f"pagamento/{indice}").hex.upper()}',
        paid_at=comprado_em if pago else None, created_at=comprado_em, updated_at=comprado_em))
    if ocupa_vagas:
        pacote.available_seats -= quantidade
    db.flush()
    contagem['purchases'] += 1
    contagem['payments'] += 1


def planejamento_demo(db, indice, cenario, cliente, hoje, contagem):
    if db.get(PlanejamentoModel, cliente.id) is not None:
        return
    _, destino_id, _, deslocamento, noites, quantidade, status, _, metodo = cenario
    destino = next(d for d in catalogo().destinos if d.id == destino_id)
    opcoes = ofertas(destino_id)
    ida = hoje + timedelta(days=deslocamento)
    confirmada = status in (PurchaseStatus.CONFIRMED, PurchaseStatus.COMPLETED)
    reserva = RascunhoReserva(
        viagem=Viagem(origem='São Paulo (GRU)', destino_id=destino_id, data_ida=ida,
            data_volta=ida + timedelta(days=noites), quantidade_passageiros=quantidade,
            motivo='lazer', estilo=destino.estilo),
        voo_id=opcoes.voos[0].id, hotel_id=opcoes.hoteis[0].id,
        passeio_ids=[opcoes.passeios[0].id], metodo_pagamento=metodo,
        passageiros=[Passageiro(nome=cliente.name if i == 0 else f'Acompanhante Demo {indice}-{i}',
            passaporte=f'DEMO{indice:03d}{i:03d}', data_nascimento=date(1990+i, 5, 15),
            email=cliente.email if i == 0 else '') for i in range(quantidade)],
        confirmada=confirmada, codigo_reserva=f'ROAMLY-{id_seed(f"reserva/{indice}").hex.upper()}' if confirmada else None)
    detalhes = calcular_reserva(reserva)
    financeiro = DadosFinanceiros(orcamento=max(20000, detalhes.valor_a_pagar + 3000), despesas=[
        Despesa(id=str(id_seed(f'despesa/{indice}/1')), descricao='Seguro viagem (demo)', valor=250),
        Despesa(id=str(id_seed(f'despesa/{indice}/2')), descricao='Transporte até aeroporto (demo)', valor=120),
        Despesa(id=str(id_seed(f'despesa/{indice}/3')), descricao='Alimentação (demo)', valor=350),
    ])
    bagagem = bagagem_inicial()
    for i, item in enumerate(bagagem):
        item.concluido = i < indice % (len(bagagem) + 1)
    db.add(PlanejamentoModel(usuario_id=cliente.id, reserva=reserva.model_dump(mode='json'),
        financeiro=financeiro.model_dump(mode='json'), lista_bagagem=[i.model_dump(mode='json') for i in bagagem]))
    db.flush()
    contagem['planejamentos'] += 1


def povoar(db: Session, senha: str, agora: datetime) -> dict:
    hoje = agora.astimezone(ZoneInfo(settings.app_timezone)).date()
    contagem = dict.fromkeys(('users', 'destinations', 'travel_packages', 'purchases', 'payments', 'planejamentos'), 0)
    # Serializa execuções concorrentes deste seed no PostgreSQL durante a transação.
    if db.get_bind().dialect.name == 'postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(72618031)'))
    admin = usuario(db, 'admin', 'Administrador Demo', 0, senha, UserRole.ADMIN, contagem)
    nacionais, criados = _get_or_create_destinations(db)
    contagem['destinations'] += criados
    pacotes, _, ignorados = _get_or_create_packages(db, destinations=nacionais, admin_id=admin.id, today=hoje)
    contagem['travel_packages'] += pacotes
    if ignorados:
        LOG.warning('%s pacotes nacionais ignorados por destino inativo.', ignorados)
    destinos = destinos_front(db, contagem)
    for indice, cenario in enumerate(CENARIOS, 1):
        cliente = usuario(db, f'cliente{indice}', cenario[0], indice, senha, UserRole.CLIENT, contagem)
        pacote = pacote_demo(db, indice, cenario, nacionais['sao-paulo'], destinos[cenario[1]], admin, hoje, contagem)
        compra_demo(db, indice, cenario, cliente, pacote, agora, contagem)
        planejamento_demo(db, indice, cenario, cliente, hoje, contagem)
    db.flush()
    return contagem


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true', help='Valida as inserções e faz rollback.')
    args = parser.parse_args()
    # if settings.app_env.strip().lower() not in {'local', 'dev', 'development', 'test', 'testing'}:
    #     parser.error('Seed permitido apenas com APP_ENV local/dev/development/test/testing.')
    senha = os.getenv('SEED_PASSWORD') or getpass('Senha para novos usuários demo (mín. 8 caracteres): ')
    if not 8 <= len(senha) <= 128:
        parser.error('A senha deve ter entre 8 e 128 caracteres.')
    with SessionLocal() as db:
        try:
            contagem = povoar(db, senha, datetime.now(timezone.utc))
            if args.dry_run:
                db.rollback()
            else:
                db.commit()
        except Exception:
            db.rollback()
            raise
    print('\nDRY RUN — alterações revertidas.' if args.dry_run else '\nSeed concluído.')
    for tabela, numero in contagem.items():
        print(f'{tabela:20s}: {numero} novos registros')
    print('\nContas demo: admin@roamly.example.com e cliente1@roamly.example.com até cliente6@roamly.example.com')
    print('A senha informada se aplica apenas às contas novas; contas existentes mantêm a senha anterior.')
    if not args.dry_run:
        try:
            _invalidate_catalog_cache()
        except Exception as exc:
            LOG.warning('Seed persistido, mas não foi possível invalidar o cache: %s', type(exc).__name__)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    main()
