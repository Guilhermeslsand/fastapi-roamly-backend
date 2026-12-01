"""Popula o catálogo usado pelo React e cria reservas de demonstração.

Execute após alembic upgrade head. Não apaga dados nem modifica reservas existentes.
"""
import argparse
from datetime import date, timedelta
from secrets import token_urlsafe
from uuid import uuid4
from sqlalchemy import select, func
from app.domains.shared.enums import UserRole
import app.modules.models  # registra os relacionamentos ORM
from app.modules.users.models import UserModel
from app.modules.planejamento.models import OfertaCatalogoModel
from app.modules.planejamento.catalogo import catalogo, ofertas_base, ofertas
from app.modules.planejamento.repository import PlanejamentoRepository
from app.modules.planejamento.service import estado_inicial, detalhes, arquivar
from app.modules.planejamento import schemas as s

# Dados inteiramente ilustrativos: não representam inventário ou tarifas reais.
NOVOS_DESTINOS = [
    ('salvador', 'Salvador', 'Brasil', 'SSA', 'praia', 950),
    ('recife', 'Recife', 'Brasil', 'REC', 'praia', 1050),
    ('maceio', 'Maceió', 'Brasil', 'MCZ', 'praia', 1200),
    ('fortaleza', 'Fortaleza', 'Brasil', 'FOR', 'praia', 1250),
    ('florianopolis', 'Florianópolis', 'Brasil', 'FLN', 'praia', 780),
    ('natal', 'Natal', 'Brasil', 'NAT', 'praia', 1100),
    ('foz', 'Foz do Iguaçu', 'Brasil', 'IGU', 'aventura', 850),
    ('manaus', 'Manaus', 'Brasil', 'MAO', 'aventura', 1350),
    ('brasilia', 'Brasília', 'Brasil', 'BSB', 'urbano', 680),
    ('curitiba', 'Curitiba', 'Brasil', 'CWB', 'urbano', 620),
    ('lisboa', 'Lisboa', 'Portugal', 'LIS', 'urbano', 4100),
    ('roma', 'Roma', 'Itália', 'FCO', 'urbano', 4900),
    ('londres', 'Londres', 'Reino Unido', 'LHR', 'urbano', 5400),
    ('madri', 'Madri', 'Espanha', 'MAD', 'urbano', 4500),
    ('santiago', 'Santiago', 'Chile', 'SCL', 'neve', 1800),
    ('buenos-aires', 'Buenos Aires', 'Argentina', 'EZE', 'urbano', 1450),
    ('toronto', 'Toronto', 'Canadá', 'YYZ', 'neve', 5500),
    ('vancouver', 'Vancouver', 'Canadá', 'YVR', 'aventura', 6200),
    ('tokyo', 'Tóquio', 'Japão', 'HND', 'urbano', 7800),
    ('cancun', 'Cancún', 'México', 'CUN', 'praia', 3300),
]


def inserir(db, tipo, destino_id, item):
    """Insere somente quando a chave ainda não existe (seed idempotente)."""
    chave = (tipo, destino_id, item.id)
    if db.get(OfertaCatalogoModel, chave) is None:
        db.add(OfertaCatalogoModel(tipo=tipo, destino_id=destino_id, item_id=item.id,
            dados=item.model_dump(mode='json')))


def popular_catalogo(db):
    destinos = catalogo().destinos + [s.Destino(id=i, cidade=c, pais=p, aeroporto=a,
        imagem='destino-demo.svg', preco=v, descricao=f'Explore cultura e experiências em {c}.',
        estilo=e, compatibilidade=85) for i,c,p,a,e,v in NOVOS_DESTINOS]
    for d in destinos:
        inserir(db, 'destino', d.id, d)
        base = ofertas_base(d)
        for tipo, itens in [('voo', base.voos), ('hotel', base.hoteis), ('passeio', base.passeios)]:
            for item in itens:
                inserir(db, tipo, d.id, item)
        # Companhias reais são apenas nomes ilustrativos; não há horários reais.
        companhias = ['LATAM', 'GOL', 'Azul', 'Avianca', 'TAP', 'Air France'] if d.pais != 'Brasil' else ['LATAM', 'GOL', 'Azul', 'LATAM', 'GOL', 'Azul']
        for n, (cia, origem) in enumerate(zip(companhias, ['GRU','GIG','BSB','GRU','GIG','CNF']), 1):
            if origem == d.aeroporto:
                origem = 'GRU' if d.aeroporto != 'GRU' else 'GIG'
            inserir(db, 'voo', d.id, s.Voo(id=f'{d.id}-seed-voo-{n}', companhia_aerea=cia,
                codigo=f'DEMO-{n}', conexao='Itinerário a definir (demo)', duracao='A definir',
                partida=f'A definir ({origem})', chegada=f'A definir ({d.aeroporto})',
                preco=round(d.preco*(0.75+n*0.08),2), bagagens=1, avaliacao=4.1+n*0.1,
                aeroporto_partida=origem, aeroporto_chegada=d.aeroporto, peso_bagagem_kg=23,
                bagagem_mao_inclusa=True, quantidade_escalas=(n-1)%3))
        for n, (nome, quarto, fator) in enumerate([('Hostel Central','Individual',.025),('Pousada Jardim','Duplo',.04),('Hotel Executivo','Duplo',.06),('Resort Vista','Suíte',.10),('Apart Hotel','Apartamento',.05)], 1):
            inserir(db,'hotel',d.id,s.Hotel(id=f'{d.id}-seed-hotel-{n}', nome=f'{nome} — {d.cidade} (demo)',
                avaliacao=4+n*.15, valor_diaria=round(max(85,d.preco*fator),2), tipo_quarto=quarto,
                comodidades=['Wi-Fi', 'Recepção', 'Café da manhã'], descricao='Hospedagem ilustrativa.'))
        for n, (titulo,duracao,valor) in enumerate([('Tour gastronômico','3h',150),('Museus e história','4h',95),('Trilha guiada','5h',180),('Tour fotográfico','2h',110),('City tour','4h',120),('Extra: traslado aeroporto','1h',90),('Extra: seguro viagem','Por viagem',160),('Extra: chip de internet','Por viagem',70)],1):
            inserir(db,'passeio',d.id,s.Passeio(id=f'{d.id}-seed-passeio-{n}',titulo=titulo,duracao=duracao,
                descricao=f'Opção de demonstração em {d.cidade}. Disponibilidade a definir.',preco=valor))
    db.commit()
    return len(destinos)


def popular_reservas(db, email, senha):
    usuario = db.scalar(select(UserModel).where(func.lower(UserModel.email)==email.lower()))
    if usuario is None:
        from app.core.security import hash_password
        gerada = senha or token_urlsafe(16)
        # CPF fictício exclusivo para o banco de desenvolvimento.
        cpf = str(uuid4().int % 10**11).zfill(11)
        usuario = UserModel(name='Cliente Demonstração',email=email,cpf=cpf,
            password_hash=hash_password(gerada),role=UserRole.CLIENT,is_active=True)
        db.add(usuario); db.commit()
        print(f'Conta de teste criada: {email} | senha: {gerada}')
    elif usuario.role != UserRole.CLIENT or not usuario.is_active:
        raise SystemExit('A conta informada precisa ser um cliente ativo.')
    repo = PlanejamentoRepository(db)
    registro = repo.obter_bloqueado(usuario.id)
    from copy import deepcopy
    estado = deepcopy(registro.estado) if registro else estado_inicial()
    arquivar(estado)
    for n, destino in enumerate(['rio','paris','bariloche','salvador','lisboa','tokyo'],1):
        codigo = f'ROAM-DEMO-{n:03d}'
        if codigo in estado['reservas']:
            continue
        e = estado_inicial()
        opcoes = ofertas(destino,db)
        ida = date.today()+timedelta(days=30+n*25)
        d = next(d for d in catalogo(db).destinos if d.id == destino)
        e.update(viagem=s.Viagem(origem='São Paulo (GRU)',destino_id=destino,data_ida=ida,
            data_volta=ida+timedelta(days=4+n),quantidade_passageiros=1,motivo='lazer',estilo=d.estilo).model_dump(mode='json'),
            voo_id=opcoes.voos[0].id,hotel_id=opcoes.hoteis[0].id,
            passeio_ids=[p.id for p in opcoes.passeios[:2]],
            passageiros=[s.Passageiro(nome='Cliente Demonstração',passaporte=f'DEMO{n:04d}',data_nascimento=date(1990,1,1)).model_dump(mode='json')],
            confirmada=True,codigo_reserva=codigo)
        e['snapshot'] = detalhes(e,db).model_dump(mode='json')
        e['financeiro']={'orcamento': round(e['snapshot']['valor_a_pagar']*1.25,2),'despesas':[{'id':f'demo-{n}','descricao':'Transporte local','valor':float(80+n*15)}]}
        e['bagagem'][0]['concluido']=n%2==0
        estado['reservas'][codigo]={chave:e[chave] for chave in ('snapshot','financeiro','bagagem')}
    repo.salvar(usuario.id,registro,estado)
    print(f'{len(estado["reservas"])} reservas confirmadas para {email}.')


def main():
    from app.database.connection_sync import SessionLocal
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--email',default='cliente1@roamly.example.com')
    parser.add_argument('--senha',help='Senha somente se a conta ainda não existir; omitida, gera senha aleatória.')
    args=parser.parse_args()
    with SessionLocal() as db:
        print(f'{popular_catalogo(db)} destinos processados.')
        popular_reservas(db,args.email,args.senha)
        print('Registros por tipo:', db.execute(select(OfertaCatalogoModel.tipo,func.count()).group_by(OfertaCatalogoModel.tipo)).all())


if __name__=='__main__':
    main()
