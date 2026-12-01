# Design: orquestrador como API (`POST /v1/responder`)

**Issue:** ArtemisHubApp/artemishub_agents#36. Contrato no backend: issue própria no `artemishub_backend`.
**Data:** 01/12/2026. **Aprovado pela Amanda em 01/12.** Tamanho S2, risco R3 (texto da usuária e token de serviço).
Completa o desenho de 24/11 (`artemishub_backend/docs/superpowers/specs/2026-11-19-historico-e-memoria-curta-design.md`).

## Por que e objetivos

O frontend precisa conversar com a Artemis. O backend já chama `POST /v1/responder`, mas só existem agentes simulados. Demonstração em 04/12.

1. Servidor HTTP na frente do grafo, sem banco e sem estado entre pedidos.
2. Contrato fechado, com teste de contrato nos dois lados.
3. Observabilidade por pergunta, por conversa e **por usuária**.

**Fora desta entrega:** usar o `historico` na resposta, chamar a usuária pelo nome, currículo, `competencias`, `X-Request-Id`, deploy e imagem.

**Falha, mesmo funcionando:** texto da pergunta, token ou `usuaria_ref` em log; id ou e-mail da usuária no Langfuse ou no LLM; erro que repete o corpo recebido; resposta que o backend recusa por estar fora do contrato.

## Abordagens

| Abordagem | Troca | Escolha |
|---|---|---|
| FastAPI fino na frente do grafo; memória pelo estado do pedido | um serviço a mais; o grafo continua testável sem HTTP | **escolhida** (24/11 e 01/12) |
| Memória por um adaptador `MemoriaDaConversa` criado a cada pedido | exigiria montar o grafo a cada pedido | descartada |
| Backend importa os agents como biblioteca | já descartada em 24/11 | descartada |

## Contrato

`contratos/responder.v1.schema.json`, igual nos dois repos.

- **Pedido:** `pergunta` (1 a 1.000), `sessao` (1 a 200), `historico` (até 3), `lembranca` ou nulo. Opcionais: `nome` (até 80 ou nulo) e `usuaria_ref` (64 caracteres hexadecimais ou nulo). Campo desconhecido: 422.
- **Resposta:** os mesmos campos de hoje. `trace_id` passa a aceitar nulo. `lembranca` é nula quando o pedido não muda a memória (bloqueado ou fora de escopo).
- `historico` e `nome` são validados e **não usados**.

## Usuária no rastreio

- O backend calcula `usuaria_ref` como HMAC-SHA256 do id da usuária, com chave derivada de `ARTEMIS_JWT_SEGREDO` e separação de domínio. Não exige configuração nova; trocar o segredo troca o pseudônimo.
- Os agents só repassam o valor como `user_id` do trace. Ele não entra no LLM, na lembrança, na resposta nem em log.
- Muda o objetivo de 24/11 ("nenhum identificador"): continua sendo dado pessoal (pseudonimizado). O consentimento passa a dizer isso. Retenção e exclusão ficam na artemishub_docs#51.

## Servidor

- `src/agentes/adapters/api.py`, no formato do leitor (agents#72): `criar_app(...)` recebe as dependências; a app de verdade só é montada quando o uvicorn pede.
- `ARTEMIS_AGENTS_TOKEN` obrigatório, com 16 caracteres ou mais; comparação em tempo constante. Porta local: 8011.
- O token é conferido antes de ler o corpo. Corpo acima de 256 KB: 413.
- Grafo montado uma vez; cada pedido roda fora do laço de eventos. Até 4 ao mesmo tempo; acima disso, 503 com `Retry-After`.
- Erros: 401, 413, 422 (sem repetir o corpo), 503, 500 genérico. O log leva só o tipo do erro.
- Ao subir, faz uma busca no RAG para não cobrar os 23 s da primeira pergunta. Se falhar, sobe assim mesmo.
- `GET /health` (sem token): `{"status": "ok", "rag": bool, "llm": bool, "rastreio": bool}`.
- Tempo: LLM com 20 s por chamada e sem nova tentativa, só na API (backend desiste em 60 s). Chat e demo não mudam.

## Grafo e rastreio

- `Estado` ganha `lembranca` (entrada) e `lembranca_nova` (saída). Sem `lembranca` no pedido, o chat segue usando a porta `MemoriaDaConversa`.
- `trace_id` é o id do trace (não o link), nulo só sem Langfuse.
- A API aceita o ambiente `production`; chat e demo continuam só com `development` e `demo`.
- A API não faz `flush` por pedido; faz ao desligar.

## Testes e verificação

Testes antes do código, sem LLM, RAG nem Langfuse reais. Depois, ponta a ponta local com RAG, Gemini e Langfuse reais, dentro do limite de **30 chamadas** ao Gemini até 04/12.

Revisão reforçada (R3), de preferência com outra integrante. Rollback: o serviço é novo; desligá-lo volta o backend à mensagem de indisponível.
