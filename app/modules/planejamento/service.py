"""Regras de planejamento e cotação; o cliente não define preços nem descontos."""
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID, uuid4
import re

from fastapi import HTTPException

from app.modules.planejamento import schemas as s
from app.modules.planejamento.catalogo import catalogo, destino_por_id, ofertas

ORIGENS = {'GRU': 'São Paulo (GRU)', 'GIG': 'Rio de Janeiro (GIG)', 'BSB': 'Brasília (BSB)', 'CNF': 'Belo Horizonte (CNF)'}


def aeroporto_origem(origem: str) -> str | None:
    """Extrai o IATA informado entre parênteses ou no final da origem."""
    encontrado = re.search(r'\b([A-Z]{3})\)?$', origem.strip())
    return encontrado.group(1) if encontrado else None


CENTAVO = Decimal('0.01')
TAXA_PASSAGEIRO = Decimal('190.00')
DESCONTO_PIX = Decimal('0.05')
DESCONTO_CARTAO_AVISTA = Decimal('0.05')


def moeda(valor) -> Decimal:
    return Decimal(str(valor)).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def estado_inicial() -> dict:
    ida = max(date(2027, 5, 12), date.today() + timedelta(days=30))
    return {
        'viagem': s.Viagem(origem='São Paulo (GRU)', destino_id='nepal', data_ida=ida,
            data_volta=ida + timedelta(days=13), quantidade_passageiros=2,
            motivo='lazer', estilo='neve').model_dump(mode='json'),
        'voo_id': 'qatar', 'hotel_id': 'himalayan', 'passeio_ids': ['everest'],
        'passageiros': [], 'metodo_pagamento': 'cartao', 'quantidade_parcelas': 10,
        'confirmada': False, 'codigo_reserva': None,
        'financeiro': {'orcamento': 20000, 'despesas': []},
        'bagagem': [{'id': f'item-{i}', 'descricao': nome, 'concluido': False}
            for i, nome in enumerate(['Passaporte', 'Passagens aéreas', 'Seguro viagem', 'Carregador de celular', 'Roupas'], 1)],
        'snapshot': None,
    }


def localizar(itens, identificador: str):
    for item in itens:
        if item.id == identificador:
            return item
    raise HTTPException(404, 'Item não encontrado para o destino atual.')


def condicao(total: Decimal, metodo: s.Metodo, parcelas: int) -> s.CondicaoPagamento:
    if metodo != 'cartao' and parcelas != 1:
        raise HTTPException(422, 'Parcelamento disponível somente para cartão.')
    taxa = DESCONTO_PIX if metodo == 'pix' else DESCONTO_CARTAO_AVISTA if metodo == 'cartao' and parcelas == 1 else Decimal(0)
    desconto = moeda(total * taxa)
    liquido = total - desconto
    # A última parcela absorve a diferença de arredondamento.
    parcela = moeda(liquido / parcelas)
    ultima = liquido - parcela * (parcelas - 1)
    return s.CondicaoPagamento(metodo_pagamento=metodo, quantidade_parcelas=parcelas,
        subtotal=float(total), desconto=float(desconto), juros=0, valor_a_pagar=float(liquido),
        valor_parcela=float(parcela), valor_ultima_parcela=float(ultima))


def detalhes(estado: dict, db=None) -> s.DetalhesReserva:
    if estado.get('confirmada') and estado.get('snapshot'):
        return s.DetalhesReserva.model_validate(estado['snapshot'])
    viagem = s.Viagem.model_validate(estado['viagem'])
    noites = (viagem.data_volta - viagem.data_ida).days
    if not 1 <= noites <= 365:
        raise HTTPException(422, 'A volta deve ocorrer entre 1 e 365 dias após a ida.')
    destino = destino_por_id(viagem.destino_id, db)
    opcoes = ofertas(destino.id, db)
    voo = localizar(opcoes.voos, estado['voo_id'])
    hotel = localizar(opcoes.hoteis, estado['hotel_id'])
    selecionados = [localizar(opcoes.passeios, i) for i in estado['passeio_ids']]
    custos = {
        'voos': moeda(voo.preco) * viagem.quantidade_passageiros,
        'hotel': moeda(hotel.valor_diaria) * noites,
        'passeios': sum((moeda(p.preco) for p in selecionados), Decimal(0)),
        'taxas': TAXA_PASSAGEIRO * viagem.quantidade_passageiros,
    }
    total = sum(custos.values(), Decimal(0))
    metodo, parcelas = estado['metodo_pagamento'], estado.get('quantidade_parcelas', 1)
    pagamento = condicao(total, metodo, parcelas)
    condicoes = [condicao(total, 'cartao', i) for i in range(1, 11)] + [condicao(total, 'pix', 1), condicao(total, 'boleto', 1)]
    return s.DetalhesReserva(**opcoes.model_dump(), destinos=catalogo(db).destinos,
        viagem=viagem, destino=destino, voo=voo, hotel=hotel, passeios_selecionados=selecionados,
        passageiros=estado['passageiros'], metodo_pagamento=metodo,
        confirmada=estado['confirmada'], codigo_reserva=estado['codigo_reserva'], noites=noites,
        custos=s.Custos(**custos), total=float(total), valor_a_pagar=pagamento.valor_a_pagar,
        quantidade_parcelas=parcelas, pagamento=pagamento, condicoes_pagamento=condicoes)


def arquivar(estado: dict) -> None:
    """Preserva a reserva confirmada, inclusive os dados financeiros e de bagagem."""
    reservas = estado.setdefault('reservas', {})
    codigo = estado.get('codigo_reserva')
    if estado.get('confirmada') and codigo and estado.get('snapshot') and codigo not in reservas:
        reservas[codigo] = {chave: deepcopy(estado[chave]) for chave in ('snapshot', 'financeiro', 'bagagem')}


def invalidar(estado: dict) -> None:
    if estado.get('confirmada'):
        arquivar(estado)
        inicial = estado_inicial()
        estado.update(financeiro=inicial['financeiro'], bagagem=inicial['bagagem'])
    estado.update(confirmada=False, codigo_reserva=None, snapshot=None)


class PlanejamentoService:
    """Todas as alterações são persistidas somente após validação da resposta."""
    def __init__(self, repository, usuario_id: UUID):
        self.repository = repository
        self.usuario_id = usuario_id
        self.db = getattr(repository, "db", None)

    def _executar(self, operacao):
        registro = self.repository.obter_bloqueado(self.usuario_id)
        estado = deepcopy(registro.estado) if registro is not None else estado_inicial()
        arquivar(estado)  # incorpora reservas antigas sem descartar dados
        resultado = operacao(estado)
        self.repository.salvar(self.usuario_id, registro, estado)
        return resultado

    def obter(self):
        return self._executar(lambda e: detalhes(e, self.db))

    def iniciar(self):
        """Inicia novo rascunho sem alterar as reservas já confirmadas."""
        def criar(estado):
            reservas = estado['reservas']
            estado.clear()
            estado.update(estado_inicial(), reservas=reservas)
            return detalhes(estado, self.db)
        return self._executar(criar)

    def atualizar_viagem(self, dados: s.AtualizarViagem):
        def alterar(estado):
            anterior = s.Viagem.model_validate(estado['viagem'])
            nova = s.Viagem.model_validate({**anterior.model_dump(), **dados.model_dump(exclude_none=True)})
            destino_por_id(nova.destino_id, self.db)
            if nova == anterior:
                return detalhes(estado, self.db)
            if nova.destino_id != anterior.destino_id:
                opcoes = ofertas(nova.destino_id, self.db)
                estado.update(voo_id=opcoes.voos[0].id, hotel_id=opcoes.hoteis[0].id, passeio_ids=[])
            if nova.origem != anterior.origem or nova.destino_id != anterior.destino_id:
                # Prioriza uma opção com aeroporto de partida correspondente, quando disponível.
                opcoes = ofertas(nova.destino_id, self.db)
                iata = aeroporto_origem(nova.origem)
                compativeis = [v for v in opcoes.voos if v.aeroporto_partida == iata] if iata else []
                if compativeis and estado['voo_id'] not in {v.id for v in compativeis}:
                    estado['voo_id'] = compativeis[0].id
            if nova.quantidade_passageiros != anterior.quantidade_passageiros:
                estado['passageiros'] = []
            estado['viagem'] = nova.model_dump(mode='json')
            invalidar(estado)
            return detalhes(estado, self.db)
        return self._executar(alterar)

    def selecionar(self, campo, identificador):
        def alterar(estado):
            if estado[campo] != identificador:
                if campo == 'voo_id':
                    voo = localizar(ofertas(estado['viagem']['destino_id'], self.db).voos, identificador)
                    iata = voo.aeroporto_partida
                    if iata and aeroporto_origem(estado['viagem']['origem']) != iata:
                        estado['viagem']['origem'] = ORIGENS.get(iata, iata)
                estado[campo] = identificador
                invalidar(estado)
            return detalhes(estado, self.db)
        return self._executar(alterar)

    def alternar_passeio(self, identificador):
        def alterar(estado):
            localizar(ofertas(estado['viagem']['destino_id'], self.db).passeios, identificador)
            ids = estado['passeio_ids']
            if identificador in ids:
                ids.remove(identificador)
            else:
                ids.append(identificador)
            invalidar(estado)
            return detalhes(estado, self.db)
        return self._executar(alterar)

    def salvar_passageiros(self, dados: s.SalvarPassageiros):
        def alterar(estado):
            if len(dados.passageiros) != estado['viagem']['quantidade_passageiros']:
                raise HTTPException(422, 'Informe os dados de todos os passageiros.')
            documentos = [p.passaporte.upper() for p in dados.passageiros]
            if len(set(documentos)) != len(documentos):
                raise HTTPException(422, 'Documentos de passageiros duplicados.')
            passageiros = [p.model_dump(mode='json') for p in dados.passageiros]
            if passageiros != estado['passageiros']:
                estado['passageiros'] = passageiros
                invalidar(estado)
            return detalhes(estado, self.db)
        return self._executar(alterar)

    def selecionar_pagamento(self, dados: s.SelecionarPagamento):
        def alterar(estado):
            parcelas = dados.quantidade_parcelas
            if parcelas is None:
                parcelas = 10 if dados.metodo_pagamento == 'cartao' else 1
            condicao(Decimal('0'), dados.metodo_pagamento, parcelas)
            if (estado['metodo_pagamento'], estado.get('quantidade_parcelas')) != (dados.metodo_pagamento, parcelas):
                estado.update(metodo_pagamento=dados.metodo_pagamento, quantidade_parcelas=parcelas)
                invalidar(estado)
            return detalhes(estado, self.db)
        return self._executar(alterar)

    def confirmar(self, dados: s.ConfirmarReserva):
        def alterar(estado):
            if not dados.aceitou_simulacao:
                raise HTTPException(422, 'Aceite a simulação antes de confirmar.')
            reserva = detalhes(estado, self.db)
            if dados.valor_esperado is not None and moeda(dados.valor_esperado) != moeda(reserva.valor_a_pagar):
                raise HTTPException(409, 'A cotação mudou. Revise o valor da reserva.')
            if reserva.confirmada:
                return reserva
            if reserva.viagem.data_ida < date.today():
                raise HTTPException(422, 'A data de ida não pode estar no passado.')
            if len(reserva.passageiros) != reserva.viagem.quantidade_passageiros:
                raise HTTPException(422, 'Preencha os dados dos passageiros.')
            estado.update(confirmada=True, codigo_reserva=f'ROAM-{uuid4().hex.upper()}')
            resposta = detalhes(estado, self.db)
            estado['snapshot'] = resposta.model_dump(mode='json')
            arquivar(estado)
            return resposta
        return self._executar(alterar)

    def roteiro(self):
        r = self.obter()
        v = r.viagem
        atividades = [s.AtividadeRoteiro(tipo='voo', titulo='Voo de ida', descricao=r.voo.companhia_aerea, data_inicio=v.data_ida,
            horario_inicio=None if r.voo.partida == 'A definir' else r.voo.partida),
            s.AtividadeRoteiro(tipo='hotel', titulo=r.hotel.nome, descricao='Período da hospedagem (estimado)', data_inicio=v.data_ida, data_fim=v.data_volta)]
        atividades.extend(s.AtividadeRoteiro(tipo='passeio', titulo=p.titulo, descricao=p.descricao) for p in r.passeios_selecionados)
        atividades.append(s.AtividadeRoteiro(tipo='voo', titulo='Retorno', descricao='Trecho de volta a definir', data_inicio=v.data_volta))
        return s.Roteiro(destino=r.destino, viagem=v, confirmada=r.confirmada, codigo_reserva=r.codigo_reserva, atividades=atividades)

    def listar_reservas(self):
        """Retorna somente reservas confirmadas do usuário, sem repetir o catálogo."""
        def listar(e):
            return [s.ResumoReserva(codigo_reserva=codigo, destino=snapshot['destino'],
                viagem=snapshot['viagem'], valor_a_pagar=snapshot['valor_a_pagar'])
                for codigo, reserva in e['reservas'].items()
                for snapshot in [reserva['snapshot']]]
        return self._executar(listar)

    def obter_reserva(self, codigo: str):
        return self._gerenciar(codigo, lambda r: s.DetalhesReserva.model_validate(r['snapshot']))

    def atualizar_passageiro_historico(self, codigo: str, indice: int, dados: s.Passageiro):
        """Edita os dados de um passageiro sem alterar a cotação confirmada."""
        def alterar(reserva):
            snapshot = reserva['snapshot']
            if not snapshot.get('confirmada'):
                raise HTTPException(409, 'A reserva ainda não foi confirmada.')
            passageiros = snapshot['passageiros']
            if not 0 <= indice < len(passageiros):
                raise HTTPException(404, 'Passageiro não encontrado.')
            if any(i != indice and p['passaporte'].strip().upper() == dados.passaporte.upper()
                   for i, p in enumerate(passageiros)):
                raise HTTPException(422, 'Documentos de passageiros duplicados.')
            passageiros[indice] = dados.model_dump(mode='json')
            return s.DetalhesReserva.model_validate(snapshot)

        return self._gerenciar(codigo, alterar)

    def _gerenciar(self, codigo, operacao):
        """Consulta/altera a reserva pelo código dentro do estado do usuário autenticado."""
        def executar(e):
            escolhido = codigo or (e.get('codigo_reserva') if e.get('confirmada') else None)
            if escolhido is None:
                return operacao(e)  # compatibilidade com endpoints legados do rascunho
            reserva = e['reservas'].get(escolhido)
            if reserva is None:
                raise HTTPException(404, 'Reserva não encontrada.')
            resultado = operacao(reserva)
            if e.get('confirmada') and e.get('codigo_reserva') == escolhido:
                # Mantém a reserva atual coerente com o registro histórico.
                # Uma edição histórica nunca altera o rascunho de outra viagem.
                e.update(financeiro=deepcopy(reserva['financeiro']),
                         bagagem=deepcopy(reserva['bagagem']),
                         snapshot=deepcopy(reserva['snapshot']),
                         passageiros=deepcopy(reserva['snapshot']['passageiros']))
            return resultado
        return self._executar(executar)

    @staticmethod
    def _dados_financeiros(estado: dict) -> s.DadosFinanceiros:
        """Combina o financeiro editável com o preço congelado na confirmação."""
        financeiro = estado['financeiro']
        snapshot = estado.get('snapshot')
        if snapshot is not None:
            return s.DadosFinanceirosReserva.model_validate({
                **financeiro, 'valor_pacote': snapshot['valor_a_pagar'],
            })
        return s.DadosFinanceiros.model_validate(financeiro)

    def financeiro(self, codigo: str | None = None):
        return self._gerenciar(codigo, self._dados_financeiros)

    def atualizar_orcamento(self, dados: s.AtualizarOrcamento, codigo: str | None = None):
        def alterar(e):
            e['financeiro']['orcamento'] = float(moeda(dados.orcamento))
            return self._dados_financeiros(e)
        return self._gerenciar(codigo, alterar)

    def adicionar_despesa(self, dados: s.AdicionarDespesa, codigo: str | None = None):
        def alterar(e):
            valor = moeda(dados.valor)
            if valor <= 0:
                raise HTTPException(422, 'Valor deve ser de pelo menos um centavo.')
            e['financeiro']['despesas'].append(s.Despesa(id=str(uuid4()), descricao=dados.descricao, valor=float(valor)).model_dump())
            return self._dados_financeiros(e)
        return self._gerenciar(codigo, alterar)

    def remover_despesa(self, identificador, codigo: str | None = None):
        def alterar(e):
            despesas = e['financeiro']['despesas']
            if not any(d['id'] == identificador for d in despesas):
                raise HTTPException(404, 'Despesa não encontrada.')
            e['financeiro']['despesas'] = [d for d in despesas if d['id'] != identificador]
            return self._dados_financeiros(e)
        return self._gerenciar(codigo, alterar)

    def bagagem(self, codigo: str | None = None):
        return self._gerenciar(codigo, lambda e: [s.ItemBagagem.model_validate(i) for i in e['bagagem']])

    def adicionar_item(self, dados: s.AdicionarItem, codigo: str | None = None):
        def alterar(e):
            e['bagagem'].append(s.ItemBagagem(id=str(uuid4()), descricao=dados.descricao).model_dump())
            return [s.ItemBagagem.model_validate(i) for i in e['bagagem']]
        return self._gerenciar(codigo, alterar)

    def alternar_item(self, identificador, codigo: str | None = None):
        def alterar(e):
            for item in e['bagagem']:
                if item['id'] == identificador:
                    item['concluido'] = not item['concluido']
                    return [s.ItemBagagem.model_validate(i) for i in e['bagagem']]
            raise HTTPException(404, 'Item não encontrado.')
        return self._gerenciar(codigo, alterar)
