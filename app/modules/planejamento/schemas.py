from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator, model_validator

Estilo = Literal['praia', 'neve', 'urbano', 'aventura']
Motivo = Literal['lazer', 'negocios']
MetodoPagamento = Literal['cartao', 'pix', 'boleto']
Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Identificador = Annotated[str, StringConstraints(min_length=1, max_length=100)]
Dinheiro = Annotated[float, Field(ge=0, le=100_000_000, allow_inf_nan=False)]
ValorPositivo = Annotated[float, Field(gt=0, le=100_000_000, allow_inf_nan=False)]
Quantidade = Annotated[int, Field(ge=1, le=6, strict=True)]


class Schema(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Destino(Schema):
    id: str
    cidade: str
    pais: str
    aeroporto: str
    imagem: str
    preco: Dinheiro
    descricao: str
    estilo: Estilo
    compatibilidade: int = Field(ge=0, le=100)


class Voo(Schema):
    id: str
    companhia_aerea: str
    codigo: str
    conexao: str
    duracao: str
    partida: str
    chegada: str
    preco: Dinheiro
    bagagens: int = Field(ge=0)
    avaliacao: float = Field(ge=0, le=5)


class Hotel(Schema):
    id: str
    nome: str
    avaliacao: float = Field(ge=0, le=5)
    valor_diaria: Dinheiro


class Passeio(Schema):
    id: str
    titulo: str
    duracao: str
    descricao: str
    preco: Dinheiro


class Viagem(Schema):
    origem: Texto
    destino_id: Identificador
    data_ida: date
    data_volta: date
    quantidade_passageiros: Quantidade
    motivo: Motivo
    estilo: Estilo

    @model_validator(mode='after')
    def validar_datas(self):
        if self.data_volta < self.data_ida:
            raise ValueError('A data de volta não pode ser anterior à ida.')
        return self


class AtualizarViagem(Schema):
    origem: Texto | None = None
    destino_id: Identificador | None = None
    data_ida: date | None = None
    data_volta: date | None = None
    quantidade_passageiros: Quantidade | None = None
    motivo: Motivo | None = None
    estilo: Estilo | None = None

    @model_validator(mode='after')
    def nao_aceitar_nulos(self):
        if any(getattr(self, k) is None for k in self.model_fields_set):
            raise ValueError('Campos enviados não podem ser nulos.')
        return self


class Passageiro(Schema):
    nome: Texto
    passaporte: Texto
    data_nascimento: date
    email: EmailStr | Literal[''] = ''

    @field_validator('data_nascimento')
    @classmethod
    def validar_nascimento(cls, valor):
        if valor > date.today():
            raise ValueError('Data de nascimento não pode ser futura.')
        return valor


class SalvarPassageiros(Schema):
    passageiros: list[Passageiro] = Field(min_length=1, max_length=6)


class SelecionarVoo(Schema):
    voo_id: Identificador


class SelecionarHotel(Schema):
    hotel_id: Identificador


class SelecionarPagamento(Schema):
    metodo_pagamento: MetodoPagamento


class ConfirmarReserva(Schema):
    aceitou_simulacao: bool = Field(strict=True)


class RascunhoReserva(Schema):
    viagem: Viagem
    voo_id: str
    hotel_id: str
    passeio_ids: list[str]
    passageiros: list[Passageiro] = Field(default_factory=list, max_length=6)
    metodo_pagamento: MetodoPagamento = 'cartao'
    confirmada: bool = False
    codigo_reserva: str | None = None


class Ofertas(Schema):
    voos: list[Voo]
    hoteis: list[Hotel]
    passeios: list[Passeio]


class Catalogo(Ofertas):
    destinos: list[Destino]


class Custos(Schema):
    voos: Dinheiro
    hotel: Dinheiro
    passeios: Dinheiro
    taxas: Dinheiro


class DetalhesReserva(Catalogo):
    viagem: Viagem
    destino: Destino
    voo: Voo
    hotel: Hotel
    passeios_selecionados: list[Passeio]
    passageiros: list[Passageiro]
    metodo_pagamento: MetodoPagamento
    confirmada: bool
    codigo_reserva: str | None
    noites: int
    custos: Custos
    total: Dinheiro
    valor_a_pagar: Dinheiro


class AtualizarOrcamento(Schema):
    orcamento: float = Field(ge=1, le=100_000_000, allow_inf_nan=False)


class AdicionarDespesa(Schema):
    descricao: Texto
    valor: ValorPositivo

    @field_validator('valor')
    @classmethod
    def validar_centavos(cls, valor):
        from decimal import Decimal
        if Decimal(str(valor)).as_tuple().exponent < -2:
            raise ValueError('Informe até duas casas decimais.')
        return valor


class Despesa(AdicionarDespesa):
    id: str


class DadosFinanceiros(Schema):
    orcamento: float = Field(ge=1, le=100_000_000, allow_inf_nan=False)
    despesas: list[Despesa] = Field(default_factory=list)


class AdicionarItem(Schema):
    descricao: Texto


class ItemBagagem(AdicionarItem):
    id: str
    concluido: bool = False


class Perfil(Schema):
    nome: str
    email: EmailStr
    telefone: str


class AtualizarPerfil(Schema):
    nome: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=150)] | None = None
    email: EmailStr | None = None
    telefone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None

    @model_validator(mode='after')
    def validar_campos(self):
        if not self.model_fields_set or any(getattr(self, k) is None for k in self.model_fields_set):
            raise ValueError('Informe ao menos um campo não nulo.')
        return self
