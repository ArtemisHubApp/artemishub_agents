# API `POST /v1/responder` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Expor o orquestrador em `POST /v1/responder`, com contrato fechado e rastreio por pergunta, conversa e usuária.

**Architecture:** Um FastAPI fino na frente do grafo, sem banco. A memória entra e sai pelo estado de cada pedido. O backend calcula o pseudônimo da usuária; os agents só o repassam ao Langfuse.

**Tech Stack:** Python 3.12+, FastAPI, uvicorn, pydantic, LangGraph, Langfuse 5.2, pytest, jsonschema, uv.

**Spec:** `docs/superpowers/specs/2026-12-01-api-responder-design.md`

## Global Constraints

- Tarefas 1 a 4 na worktree `artemishub_agents/feat/36-api-responder`; Tarefa 5 numa worktree do backend, branch `feat/34-contrato-usuaria-ref`. PRs para `staging`.
- Testes sem LLM, RAG nem Langfuse reais. Até 30 chamadas ao Gemini no total até 04/12.
- Nunca em log: pergunta, resposta, token, `usuaria_ref`, corpo do pedido.
- Texto do prompt só no Langfuse. Nunca imprimir nem commitar `.env`.
- Não usar as portas 5173, 8000, 8001, 5432. API dos agents local: 8011.
- Limites: `pergunta` 1–1000; `sessao` 1–200; `historico` ≤ 3; `nome` ≤ 80; `usuaria_ref` `^[0-9a-f]{64}$`; resposta ≤ 20000; `trace_id` ≤ 200; corpo ≤ 256 KB; token ≥ 16; 4 pedidos simultâneos; LLM 20 s sem nova tentativa.

## Review Focus

1. Pedido inválido (NUL, surrogate, JSON quebrado, UTF-8 inválido): 422 sem repetir nada do que chegou (Tarefa 3).
2. `lembranca` com `uf`, `ocupacao` e `cbo_familia` nulos: responde normalmente (Tarefa 1).
3. Dois pedidos seguidos ou simultâneos: a memória de uma conversa nunca aparece em outra (Tarefas 1 e 3).
4. Exceção no grafo: 500 `{"detail": "erro interno"}`, log só com o tipo (Tarefa 3).
5. Resposta final acima de 20.000 caracteres: cortada em 20.000, para o backend não a recusar (Tarefa 3).

---

### Task 1: Memória pelo estado do pedido

**Files:**
- Modify: `src/agentes/application/grafo.py`
- Test: `tests/agentes/test_memoria.py`

**Interfaces:**
- Produces: `Estado["lembranca"]: Lembranca | None` (entrada), `Estado["lembranca_nova"]: Lembranca | None` (saída); `responder(grafo, pergunta, config=None, sessao=None, lembranca=None) -> Estado`.

- [ ] **Step 1: Testes que falham**, com `grafo = construir_grafo(BuscadorFake(), consulta, RedatorFake())` (sem porta de memória):
  - `test_lembranca_do_pedido_continua_o_assunto`: primeira pergunta "Quanto ganha uma analista de sistemas em SP?"; a segunda, "e no DF?", com `lembranca=primeiro["lembranca_nova"]`, consulta `("2124", "DF", None)`.
  - `test_sem_lembranca_no_pedido_nao_herda_nada`: no mesmo grafo, depois da primeira, "e no DF?" sem `lembranca` dá `MSG_FORA_DE_ESCOPO`.
  - `test_bloqueada_e_fora_de_escopo_nao_geram_lembranca_nova`: `lembranca_nova is None`.
  - `test_lembranca_com_campos_nulos`: `Lembranca(True, False, None, None, None, "BR")` + "e no DF?" termina com `resposta_final` não vazia.
- [ ] **Step 2:** `uv run pytest tests/agentes/test_memoria.py -q` → FAIL (`lembranca` inesperado).
- [ ] **Step 3:** No `orquestrador`, `estado.get("lembranca")` tem prioridade sobre `memoria.recuperar`. `_lembrar` devolve a `Lembranca` (ou `None`), o nó `resposta` a grava em `lembranca_nova` e continua chamando a porta quando houver.
- [ ] **Step 4:** `uv run pytest -q` → PASS.
- [ ] **Step 5:** commit `feat: memória da conversa pelo estado do pedido`.

### Task 2: Rastreio por usuária, `trace_id` e limite do LLM

**Files:**
- Modify: `src/agentes/adapters/rastreio.py`, `src/agentes/adapters/llm.py`, `src/agentes/demo.py`
- Test: `tests/agentes/test_rastreio.py`, `tests/agentes/test_adaptadores.py`

**Interfaces:**
- Produces:
  - `atributos_do_trace(contexto, sessao, usuaria_ref=None)` → inclui `user_id` só quando há valor.
  - `rastrear_pergunta(rastreador, grafo, pergunta, contexto, sessao=None, *, lembranca=None, usuaria_ref=None, descarregar=True) -> tuple[Estado, str | None]`, em que o segundo item continua sendo o **link** (chat e demo).
  - `rastrear_para_api(rastreador, grafo, pergunta, contexto, *, sessao, lembranca, usuaria_ref) -> tuple[Estado, str | None]`, segundo item = **id** do trace; sem `flush` nem `get_trace_url`. As duas usam a mesma função interna.
  - `configurar_ambiente(ambiente, release=None, aceitos=AMBIENTES)`; `AMBIENTES_DA_API = ("development", "demo", "production")`.
  - `redator_de_ambiente(timeout=60, tentativas_extras=1)`.

- [ ] **Step 1: Testes que falham** (cliente Langfuse dublê; `propagate_attributes` e `CallbackHandler` trocados com `monkeypatch`):
  - `atributos_do_trace(CONTEXTO, "c1", "a"*64)["user_id"] == "a"*64`; sem `usuaria_ref`, `"user_id" not in`.
  - `rastrear_para_api` com dublê devolve o `trace_id` do dublê; `flush` e `get_trace_url` não são chamados; `usuaria_ref` não aparece em `metadata`, `input` nem `output`.
  - `rastrear_para_api` com `RastreadorNulo` devolve `None`.
  - `configurar_ambiente("production", release="x", aceitos=AMBIENTES_DA_API)` funciona; sem `aceitos`, continua recusando.
  - `redator_de_ambiente(timeout=20, tentativas_extras=0)` cria o `ChatOpenAI` (dublê) com `timeout=20, max_retries=0`.
- [ ] **Step 2:** `uv run pytest tests/agentes -q` → FAIL.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** `uv run pytest -q` → PASS.
- [ ] **Step 5:** commit `feat: rastreio com user_id e trace_id para a API`.

### Task 3: Contrato e servidor

**Files:**
- Create: `contratos/responder.v1.schema.json`, `src/agentes/adapters/api.py`, `tests/agentes/test_api.py`
- Modify: `pyproject.toml`, `uv.lock` (`fastapi`, `uvicorn` nas dependências; `httpx`, `jsonschema` no grupo `dev`)

**Interfaces:**
- Consumes: Tarefas 1 e 2.
- Produces: `criar_app(responder: Responder, token: str, *, saude: dict[str, bool], max_simultaneos: int = 4, ao_desligar: Callable[[], None] | None = None) -> FastAPI`, com `Responder = Callable[[Pedido], tuple[Estado, str | None]]`; `app` por `__getattr__`, como no leitor.

O schema parte do que está em `artemishub_backend/contratos/`, com: `sessao.maxLength` 200; `pedido.properties.nome` (texto ≤ 80 ou nulo) e `usuaria_ref` (padrão acima ou nulo), fora de `required`; `resposta.trace_id` como `anyOf` texto ≤ 200 ou nulo; sem o "RASCUNHO" na descrição.

`aprovada`, `bloqueada` e `fora_de_escopo` vêm de `scores_do_resultado`. `lembranca` recebida com `uf` nula vira `"BR"`. A leitura do corpo é manual (token antes do corpo; `model_validate_json` em modo estrito), como no leitor.

- [ ] **Step 1: Testes que falham** (`TestClient`, `responder` dublê ou grafo com os dublês de `test_grafo`):
  - válidos: resposta de pergunta aprovada, bloqueada, fora de escopo e abstenção validam contra `#/$defs/resposta`; pedidos com e sem `nome`/`usuaria_ref` validam contra `#/$defs/pedido` e dão 200;
  - 401 sem token e com token errado, sem chamar o `responder`; 413 acima de 256 KB;
  - 422 para campo extra, campo ausente, `pergunta` vazia e com 1001, 4 trocas, `usuaria_ref="ana@example.com"`, NUL, surrogate, JSON quebrado, bytes não UTF-8; o corpo do 422 não contém a `pergunta` enviada;
  - `historico` e `nome` não chegam ao grafo nem ao redator;
  - `lembranca` ida e volta ("e no DF?"); pedido seguinte sem ela não herda;
  - com `max_simultaneos=1` e `responder` preso, o segundo pedido dá 503 com `Retry-After`;
  - `responder` que levanta `ValueError("segredo")` dá 500 `{"detail": "erro interno"}` e o `caplog` não contém "segredo" nem a pergunta;
  - resposta de 25.000 caracteres sai com 20.000;
  - `trace_id` `None` e texto, os dois válidos;
  - `/health` dá `{"status": "ok", **saude}` sem token; `criar_app` com token curto levanta `RuntimeError`.
- [ ] **Step 2:** `uv run pytest tests/agentes/test_api.py -q` → FAIL.
- [ ] **Step 3:** implementar `criar_app` e a montagem padrão: `carregar_ambiente()`; `configurar_ambiente(None, aceitos=AMBIENTES_DA_API)`; `redator_de_ambiente(20, 0)`; grafo uma vez; aquecimento com `buscador.buscar` (falha só vira `saude["rag"] = False`); `contexto["interface"] = "api"`; `flush` ao desligar. `criar_rastreador` não pode reconfigurar o ambiente para os de chat quando for `production`.
- [ ] **Step 4:** `uv run pytest -q` e `uv run ruff check .` → PASS.
- [ ] **Step 5:** commit `feat: servidor POST /v1/responder`.

### Task 4: Documentação e verificação real

**Files:**
- Modify: `README.md`, `docs/multiagentes.md`, `.env.example` (`ARTEMIS_AGENTS_TOKEN=`)

- [ ] **Step 1:** documentar comando (`uv run uvicorn src.agentes.adapters.api:app --port 8011`), token, `ARTEMIS_RAG_DIR`, `/health`, o que vai ao Langfuse (`user_id` pseudônimo).
- [ ] **Step 2:** subir na 8011 com os `.env` locais; `curl /health` → três `true`.
- [ ] **Step 3:** no máximo 5 perguntas fictícias (salário, direitos, "e no DF?", bloqueada, fora de escopo); conferir no Langfuse `user_id`, `session_id` e `trace_id`; anotar chamadas gastas e tempos.
- [ ] **Step 4:** commit `docs: como rodar a API dos agentes`. O PR do site no `artemishub_docs` vem junto.

### Task 5: Contrato e `usuaria_ref` no backend (artemishub_backend#34)

**Files:**
- Create: `artemis_backend/domain/rastreio.py`, `tests/test_usuaria_ref.py`, `docs/superpowers/plans/2026-12-01-contrato-usuaria-ref.md` (esta tarefa)
- Modify: `contratos/responder.v1.schema.json` (cópia idêntica à da Tarefa 3), `adapters/agentes_http.py`, `application/portas.py`, `application/perguntar.py`, `main.py`, `domain/usuaria.py`, `ferramentas/agentes_simulados/pedido.py`, `tests/apoio/agentes.py`, `tests/test_agentes_http.py`, `README.md`, desenho de 24/11 (nota da decisão de 01/12)

**Interfaces:**
- Produces: `referencia_para_rastreio(usuaria_id: uuid.UUID, segredo: str) -> str` (HMAC-SHA256 em hexadecimal; chave = `HMAC(segredo, b"artemis:rastreio:v1")`); `Agentes.responder(..., usuaria_ref: str)`; `ServicoPerguntas(repositorio, agentes, referencia: Callable[[uuid.UUID], str])`.

- [ ] **Step 1: Testes que falham:** mesmo id → mesmo valor de 64 hexadecimais; ids ou segredos diferentes → valores diferentes; o pedido HTTP leva `usuaria_ref` e não contém o id nem o e-mail; `com(trace_id=None)` passa de `INVALIDAS` para `VALIDAS`; o simulador aceita pedido com `usuaria_ref` e `nome` e recusa `usuaria_ref` fora do padrão; `contratos/openapi.json` não muda (`test_openapi.py`).
- [ ] **Step 2:** `uv run pytest -q` → FAIL.
- [ ] **Step 3:** implementar. Consentimento: acrescentar após "para acompanhar a qualidade." a frase "O Langfuse também recebe um código que identifica sua conta sem o seu e-mail."
- [ ] **Step 4:** `uv run pytest -q` → PASS (Docker ligado).
- [ ] **Step 5:** commit `feat: contrato responder v1 com usuaria_ref e trace_id nulo`.

Depois das cinco tarefas: backend#10 (ponta a ponta), com plano próprio.
