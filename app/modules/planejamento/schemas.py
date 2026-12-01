"""Contratos em português do planejamento demonstrativo do Roamly."""
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, FiniteFloat, field_validator

Estilo = Literal['praia', 'neve', 'urbano', 'aventura']
Motivo = Literal['lazer', 'negocios']
Metodo = Literal['cartao', 'pix', 'boleto']
Dinheiro = FiniteFloat


class Entrada(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class Destino(BaseModel):
    id: str
    cidade: str
    pais: str
    aeroporto: str
    imagem: str
    preco: Dinheiro = Field(ge=0, le=100_000_000)
    descricao: str
    estilo: Estilo
    compatibilidade: int = Field(ge=0, le=100)


class Conexao(BaseModel):
    cidade: str
    aeroporto: str | None = None
    duracao_minutos: int | None = Field(default=None, ge=0)


class Voo(BaseModel):
    id: str
    companhia_aerea: str
    codigo: str
    conexao: str
    duracao: str
    partida: str
    chegada: str
    preco: Dinheiro = Field(ge=0, le=100_000_000)
    bagagens: int = Field(ge=0)
    avaliacao: float = Field(ge=0, le=5)
    quantidade_escalas: int | None = Field(default=None, ge=0)
    cidade_conexao: str | None = None
    conexoes: list[Conexao] = Field(default_factory=list)
    duracao_minutos: int | None = Field(default=None, ge=0)
    peso_bagagem_kg: int | None = Field(default=None, ge=0)
    bagagem_mao_inclusa: bool | None = None
    aeroporto_partida: str | None = None
    aeroporto_chegada: str | None = None


class Hotel(BaseModel):
    id: str
    nome: str
    avaliacao: float = Field(ge=0, le=5)
    valor_diaria: Dinheiro = Field(ge=0, le=100_000_000)
    descricao: str | None = None
    imagem: str | None = None
    tipo_quarto: str | None = None
    comodidades: list[str] = Field(default_factory=list)


class Passeio(BaseModel):
    id: str
    titulo: str
    duracao: str
    descricao: str
    preco: Dinheiro = Field(ge=0, le=100_000_000)


class Ofertas(BaseModel):
    voos: list[Voo]
    hoteis: list[Hotel]
    passeios: list[Passeio]
    demonstracao: Literal[True] = True


class Catalogo(Ofertas):
    destinos: list[Destino]


class Viagem(Entrada):
    origem: str = Field(min_length=1, max_length=200)
    destino_id: str = Field(min_length=1, max_length=100)
    data_ida: date
    data_volta: date
    quantidade_passageiros: int = Field(ge=1, le=6)
    motivo: Motivo
    estilo: Estilo


class AtualizarViagem(Entrada):
    origem: str | None = Field(default=None, min_length=1, max_length=200)
    destino_id: str | None = Field(default=None, min_length=1, max_length=100)
    data_ida: date | None = None
    data_volta: date | None = None
    quantidade_passageiros: int | None = Field(default=None, ge=1, le=6)
    motivo: Motivo | None = None
    estilo: Estilo | None = None


class Passageiro(Entrada):
    nome: str = Field(min_length=1, max_length=200)
    passaporte: str = Field(min_length=1, max_length=200)
    data_nascimento: date
    email: EmailStr | Literal[''] = ''

    @field_validator('data_nascimento')
    @classmethod
    def validar_nascimento(cls, valor: date) -> date:
        if valor > date.today() or valor.year < 1900:
            raise ValueError('Data de nascimento inválida.')
        return valor


class SelecionarVoo(Entrada):
    voo_id: str = Field(min_length=1, max_length=100)


class SelecionarHotel(Entrada):
    hotel_id: str = Field(min_length=1, max_length=100)


class SalvarPassageiros(Entrada):
    passageiros: list[Passageiro] = Field(min_length=1, max_length=6)


class SelecionarPagamento(Entrada):
    metodo_pagamento: Metodo
    quantidade_parcelas: int | None = Field(default=None, ge=1, le=10)


class ConfirmarReserva(Entrada):
    aceitou_simulacao: bool
    valor_esperado: Dinheiro | None = Field(default=None, ge=0, le=100_000_000)


class Custos(BaseModel):
    voos: Dinheiro
    hotel: Dinheiro
    passeios: Dinheiro
    taxas: Dinheiro


class CondicaoPagamento(BaseModel):
    metodo_pagamento: Metodo
    quantidade_parcelas: int
    subtotal: Dinheiro
    desconto: Dinheiro
    juros: Dinheiro
    valor_a_pagar: Dinheiro
    valor_parcela: Dinheiro
    valor_ultima_parcela: Dinheiro


class DetalhesReserva(Catalogo):
    viagem: Viagem
    destino: Destino
    voo: Voo
    hotel: Hotel
    passeios_selecionados: list[Passeio]
    passageiros: list[Passageiro]
    metodo_pagamento: Metodo
    confirmada: bool
    codigo_reserva: str | None
    noites: int
    custos: Custos
    total: Dinheiro
    valor_a_pagar: Dinheiro
    quantidade_parcelas: int
    pagamento: CondicaoPagamento
    condicoes_pagamento: list[CondicaoPagamento]


class AtividadeRoteiro(BaseModel):
    tipo: Literal['voo', 'hotel', 'passeio']
    titulo: str
    descricao: str
    data_inicio: date | None = None
    data_fim: date | None = None
    horario_inicio: str | None = None
    horario_fim: str | None = None


class Roteiro(BaseModel):
    destino: Destino
    viagem: Viagem
    confirmada: bool
    codigo_reserva: str | None
    atividades: list[AtividadeRoteiro]
    demonstracao: Literal[True] = True


class AtualizarOrcamento(Entrada):
    orcamento: Dinheiro = Field(ge=1, le=100_000_000)


class AdicionarDespesa(Entrada):
    descricao: str = Field(min_length=1, max_length=200)
    valor: Dinheiro = Field(gt=0, le=100_000_000)


class Despesa(AdicionarDespesa):
    id: str


class DadosFinanceiros(BaseModel):
    orcamento: Dinheiro = Field(ge=1, le=100_000_000)
    despesas: list[Despesa] = Field(default_factory=list)


class DadosFinanceirosReserva(DadosFinanceiros):
    """Inclui o valor confirmado do pacote, sem depender de outra consulta."""
    valor_pacote: Dinheiro = Field(ge=0)


class AdicionarItem(Entrada):
    descricao: str = Field(min_length=1, max_length=200)


class ItemBagagem(AdicionarItem):
    id: str
    concluido: bool = False


class Perfil(BaseModel):
    nome: str
    email: EmailStr
    telefone: str


class AtualizarPerfil(Entrada):
    nome: str | None = Field(default=None, min_length=2, max_length=150)
    email: EmailStr | None = None
    telefone: str | None = Field(default=None, max_length=40)


class Cadastro(Entrada):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    nome: str = Field(min_length=2, max_length=150)
    email: EmailStr
    cpf: str = Field(min_length=11, max_length=18)
    senha: str = Field(min_length=8, max_length=128)


class Entrar(Entrada):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    email: EmailStr
    senha: str = Field(min_length=1, max_length=128)


class UsuarioResposta(BaseModel):
    id: UUID
    nome: str
    email: EmailStr
    cpf: str
    papel: str
    ativo: bool
    criado_em: datetime


class Tokens(BaseModel):
    """Resposta do navegador: o refresh fica exclusivamente no cookie HttpOnly."""
    token_acesso: str
    tipo_token: str
    expira_em: int
    atualizacao_expira_em: int
    usuario: UsuarioResposta


class Mensagem(BaseModel):
    mensagem: str


class ResumoReserva(BaseModel):
    """Dados mínimos para a tabela de reservas confirmadas."""
    codigo_reserva: str
    destino: Destino
    viagem: Viagem
    valor_a_pagar: Dinheiro
