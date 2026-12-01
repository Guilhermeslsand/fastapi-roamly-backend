# Adequação do backend ao frontend React — versão de referência

## Base e limites

Esta entrega parte de `fastapi-roamly-backend-main.zip` (head Alembic `6fa38f5cc78a`), não do checkout atual do GitHub. O OpenAPI enviado em `Markdown colado.md` já continha as rotas em português, ausentes nessa cópia antiga. Portanto este módulo é uma implementação de referência compatível com o contrato, **não uma atualização in-place da aplicação publicada**. Não substituir o repositório atual inteiro, não aplicar a migration deste ZIP diretamente em produção e não substituir tabelas/estado do módulo de planejamento sem comparar os dados existentes. Antes de migrar, obter o checkout atual, executar `alembic current` e `alembic heads`, fazer backup e revisar os models e a migration de telefone. Se o módulo atual já persistir os dados, aproveitar essa persistência e portar somente os campos, catálogo e cálculos adicionais. A nova tabela não importa reservas antigas.

Mantidos os módulos comerciais `auth`, `users`, `destinations`, `packages`, `purchases`, `calendar` e `dashboard`. A ordem de registro do calendário foi corrigida para que `/purchases/me/calendar` não seja interpretado como UUID de compra. Os aliases de autenticação delegam ao AuthService, sem nova implementação de tokens ou senhas, e utilizam o rate limit específico existente. O telefone é salvo na tabela users, incluindo no perfil comercial. A persistência demonstrativa proposta usa um JSONB por usuário com chave estrangeira e bloqueio de linha do usuário para serializar atualizações. O frontend continua usando os endpoints em português.

## Contratos compatíveis

Prefixo `/api/v1`. Campos antigos preservados; respostas de planejamento continuam usando números JSON para preços. Adições:

- `Voo`: `quantidade_escalas`, `cidade_conexao`, `conexoes` (cidade, aeroporto, duracao_minutos), `duracao_minutos`, `peso_bagagem_kg`, `bagagem_mao_inclusa`, `aeroporto_partida`, `aeroporto_chegada`. Campos desconhecidos são nulos.
- `Hotel`: `descricao`, `imagem`, `tipo_quarto`, `comodidades`. A imagem é opcional.
- `DetalhesReserva`: `quantidade_parcelas`, `pagamento`, `condicoes_pagamento`; os campos `total`, `valor_a_pagar`, `custos`, `codigo_reserva` e os demais continuam presentes.
- `PUT /reserva/pagamento`: recebe `metodo_pagamento` e opcionalmente `quantidade_parcelas` (1 a 10 no cartão; PIX e boleto somente uma). Para cliente anterior sem parcelas, cartão usa 10x; PIX e boleto uma parcela.
- `POST /reserva/confirmar`: aceita `aceitou_simulacao` e opcionalmente `valor_esperado`. Retorna 409 quando a cotação divergir, 422 se passageiros/aceite/datas inválidos. Repetir a mesma confirmação retorna o mesmo código, com snapshot. Editar escolhas invalida confirmação (modelo de uma reserva demonstrativa).
- `GET /reserva/roteiro`: atividades com datas/horários opcionais. Passeios sem agendamento e voo de retorno sem horário permanecem a definir. Não é calendário comercial.
- `GET /catalogo`, `GET /destinos` e `GET /destinos/{id}/ofertas`, `/voos`, `/hoteis`, `/passeios` fornecem o catálogo de 12 destinos do mock React. Ofertas, preços, companhias e horários são ilustrativos, não inventário real. Para outros destinos as ofertas são geradas de forma determinística e têm horários não definidos. O catálogo demo está em JSON e pode ser editado pelo desenvolvedor, não por CRUD comercial.

## Política de cálculo escolhida para a demonstração

- Taxa por passageiro: R$ 190.
- PIX: 5% de desconto; cartão à vista: 5% (decisão nova para representar opção existente no protótipo); cartão parcelado sem juros até 10x; boleto sem desconto.
- Valores arredondados com Decimal e ROUND_HALF_UP; última parcela compensa diferença em centavos.
- Voo por passageiro, hotel por noite, passeio por pacote (mesma regra demonstrativa do utilitário anterior). O servidor calcula a cotação, não confia nos valores da interface.
- Nenhum número de cartão/CVV é recebido ou salvo pelo fluxo personalizado. É simulação.
- `confirmar` **não cria uma compra comercial** em `purchases`, não reduz vagas dos pacotes comerciais, nem alimenta o dashboard/calendário comercial. Os catálogos têm IDs e modelos diferentes. Integrar esses fluxos exige decisão e código atual de compras/reservas; não fabricar um pacote UUID nem misturar registros. Não há histórico de múltiplas reservas personalizadas nesta versão.

## Como consumir no React

| Página | Endpoint | Campos principais |
|---|---|---|
| Login/Cadastro | POST `/autenticacao/entrar`, `/autenticacao/cadastro` | tokens e usuario |
| Início, Destinos | GET `/destinos?estilo=praia` | id, cidade, pais, preco, imagem, estilo, compatibilidade |
| DadosViagem, Preferencias | GET `/reserva`, PATCH `/reserva/viagem` | viagem, destino_id, datas, quantidade_passageiros, motivo, estilo |
| PesquisaVoos, CompararVoos | GET `/reserva` ou `/destinos/{id}/voos`, PUT `/reserva/voo` | voos, voo, escalas, conexoes, bagagens, precos |
| Hospedagem | GET `/reserva`, PUT `/reserva/hotel` | hoteis, hotel, noites, comodidades, tipo_quarto |
| Passeios | GET `/reserva`, POST `/reserva/passeios/{id}/alternar` | passeios, passeios_selecionados |
| ResumoReserva | GET `/reserva` | voo, hotel, passeios, custos, total, valor_a_pagar |
| Passageiros | GET `/reserva`, PUT `/reserva/passageiros` | quantidade_passageiros, passageiros |
| Pagamento | GET `/reserva`, PUT `/reserva/pagamento` | pagamento, condicoes_pagamento, quantidade_parcelas, valor_a_pagar |
| Confirmacao | POST `/reserva/confirmar`, GET `/reserva` | confirmada, codigo_reserva |
| MeuRoteiro | GET `/reserva` ou `/reserva/roteiro` | datas, atividades, voo, hotel, passeios |
| ControleFinanceiro | GET `/reserva`, GET `/financeiro`, PATCH `/financeiro/orcamento`, POST/DELETE `/financeiro/despesas` | valor_a_pagar, orcamento, despesas |
| ListaBagagem | GET/POST `/lista-bagagem`, POST `/lista-bagagem/{id}/alternar` | id, descricao, concluido |
| MinhaConta | GET/PATCH `/perfil`, GET `/reserva` | nome, email, telefone, confirmada |

O frontend atual ainda deve ser modificado: estender `types/viagem.ts`, `services/contratos.ts`, `services/http/mapeadores.ts` e `services/http/index.ts` para consumir os atributos novos e enviar as parcelas. Conectar as páginas estáticas a esses serviços. A extensão do backend, sozinha, não substitui os mocks ou valores fixos da interface. Os nomes antigos continuam sendo mapeados como antes.

## Testes

Executados: `python -m pytest app/tests/unit/test_planejamento.py app/tests/unit/test_user_schemas.py app/tests/unit/test_database_metadata.py -o addopts='' -q` (31 aprovados, 20 novos). Compilação Python, geração SQL offline da migration e comparação estática de contratos também verificadas. Não houve teste integrado com PostgreSQL/Redis reais nem instalação completa das dependências fixadas no ambiente desta entrega (redis, pwdlib e drivers PostgreSQL indisponíveis). O conjunto de testes original completo não foi executado.

## Executar isoladamente em desenvolvimento

Use uma base nova de teste, nunca a base publicada. `cp .env.example .env`, altere as credenciais e JWT, `docker compose up -d`, instale `requirements.txt` no venv, `alembic upgrade head`, `uvicorn app.main:app --reload`. O PostgreSQL/Redis no compose usam volumes com nomes fixos do projeto; confirme que não está reutilizando volumes de produção. Se sua instalação existente já tem coluna `phone` ou migrations após a base indicada, não aplique a migration deste pacote sem adaptação.
