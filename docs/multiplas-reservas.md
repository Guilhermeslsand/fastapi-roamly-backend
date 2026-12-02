# Gestão de reservas por código e catálogo persistido

## Modelo de persistência

A API de planejamento do frontend anteriormente armazenava uma única reserva por usuário em `planejamentos_roamly.estado` (JSONB). A atualização mantém o rascunho e adiciona a coleção `reservas`, indexada por código. Cada entrada contém `snapshot` (detalhes confirmados), `financeiro` (orçamento/despesas) e `bagagem` (checklist). A lógica `arquivar()` recupera a confirmação legada existente sem sobrescrever dados. Reservas que já foram sobrescritas na versão antiga não podem ser recuperadas por esta atualização.

`PlanejamentoRepository.obter_bloqueado()` bloqueia a linha do usuário, inclusive na primeira criação do estado. A gravação utiliza a mesma transação; falhas de validação não são persistidas. `PlanejamentoService._gerenciar()` busca somente na coleção do usuário da sessão autenticada; códigos inexistentes ou de outro usuário resultam em 404. O código de reserva não é um mecanismo de autenticação.

O modelo JSONB foi mantido para compatibilidade e simplicidade do MVP. Não é um modelo relacional normalizado; o tamanho do snapshot cresce com as ofertas armazenadas. O módulo comercial `purchases` é independente e não faz parte deste fluxo.

## Endpoints novos (prefixo `/api/v1`)

| Método | Rota | Retorno |
|---|---|---|
| POST | `/reserva/nova` | DetalhesReserva (novo rascunho) |
| GET | `/reservas` | ResumoReserva[] (código, destino, viagem, valor a pagar) |
| GET | `/reservas/{codigo}` | DetalhesReserva (snapshot) |
| PATCH | `/reservas/{codigo}/passageiros/{indice}` | DetalhesReserva (snapshot atualizado) |
| GET | `/reservas/{codigo}/financeiro` | DadosFinanceiros |
| PATCH | `/reservas/{codigo}/financeiro/orcamento` | DadosFinanceiros atualizado |
| POST | `/reservas/{codigo}/financeiro/despesas` | DadosFinanceiros atualizado |
| DELETE | `/reservas/{codigo}/financeiro/despesas/{despesa_id}` | DadosFinanceiros atualizado |
| GET | `/reservas/{codigo}/lista-bagagem` | ItemBagagem[] |
| POST | `/reservas/{codigo}/lista-bagagem` | ItemBagagem[] atualizado |
| POST | `/reservas/{codigo}/lista-bagagem/{item_id}/alternar` | ItemBagagem[] atualizado |

Corpos das mutações de financeiro e checklist são iguais aos contratos legados (`orcamento`; `descricao` e `valor`; ou `descricao`). O React atualizado não acessa as rotas financeiras e de bagagem sem código; estas continuam disponíveis para compatibilidade. As rotas de planejamento `/reserva`, `/reserva/viagem`, `/reserva/voo`, `/reserva/hotel`, `/reserva/passeios/...`, `/reserva/passageiros`, `/reserva/pagamento` e `/reserva/confirmar` permanecem. Confirmar cria uma reserva histórica, e confirmar novamente o mesmo rascunho é idempotente.

## Catálogo persistido

Migration `9b0c42d7e3f1` cria `catalogo_roamly`, com chave composta `tipo`, `destino_id`, `item_id`, e coluna JSONB `dados`. `catalogo.py` combina as ofertas originais do JSON com os registros do banco; IDs existentes são preservados. `GET /destinos` permite filtro `estilo` e `busca`. `/destinos/{destino_id}/ofertas` e as rotas específicas `/voos`, `/hoteis`, `/passeios` usam a mesma fonte. `GET /reserva` também utiliza essa fonte para exibir as ofertas do destino e calcular preços. A seleção de um voo com IATA de partida conhecido sincroniza a origem da viagem.

## Seed de desenvolvimento

`python -m app.scripts.seed_roamly` cria o catálogo e seis reservas com períodos futuros relativos à data de execução, gastos e itens de bagagem variados. Usa chaves de catálogo estáveis e códigos `ROAM-DEMO-001` a `ROAM-DEMO-006`, locais à coleção de cada usuário. Reexecução não altera entradas já existentes. O cliente padrão é `cliente1@roamly.example.com`. O script cria a conta se necessário; `--senha` só vale nessa criação. Não altera uma senha existente. Todos os dados de ofertas e viajantes são fictícios. O script não popula as tabelas do módulo comercial (`destinations`, `travel_packages`, `purchases`, `payments`).

## Validação

Os testes específicos verificam o modelo, regras de múltiplas reservas, preservação de snapshot, isolamento de financeiro/checklist e idempotência do catálogo em SQLite. PostgreSQL e Redis reais não estavam disponíveis no ambiente de entrega, nem as dependências `psycopg` e `pwdlib`; execute o seed completo e as migrations no ambiente local configurado. A suíte legada de compras administrativas possui três falhas preexistentes de mock de UserRepository; as dependências de autenticação precisam ser instaladas para a suíte geral.

## Edição de passageiros após a confirmação

`PATCH /api/v1/reservas/{codigo}/passageiros/{indice}` exige autenticação Bearer e recebe o schema `Passageiro` completo. O índice começa em zero. Exemplo para o primeiro passageiro:

```json
{
  "nome": "Pessoa Demo",
  "passaporte": "DEMO001",
  "data_nascimento": "1998-05-12",
  "email": "demo@example.com"
}
```

Retorna HTTP 200 com `DetalhesReserva`. Código inexistente ou de outro usuário e índice fora da lista retornam 404; índice negativo ou dados inválidos/documento duplicado retornam 422. Uma entrada histórica não confirmada retorna 409. A edição altera somente os dados pessoais, preservando quantidade de passageiros, valores, pagamento, financeiro, checklist e código da reserva. Se o código também corresponder à reserva atual confirmada, sincroniza seu snapshot e passageiros. Outra reserva ou rascunho permanece intacto. Não há migration nova.

O frontend `frontend-oficial-passageiros-filtros.zip` já envia esse contrato pelo método `servicos.reserva.atualizarPassageiro`. Basta publicar o backend atualizado (mantendo o `.env` e banco existentes).

Teste local: `python -m pytest app/tests/unit/test_passageiros_historicos.py -q`. Os nove testes de regressão usam SQLite e o repository real; não substituem testes de autenticação, bloqueio concorrente ou integração com PostgreSQL/Redis reais.
