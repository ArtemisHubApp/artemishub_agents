# Plano de Implementação: Simulação de Negociação Salarial (RF-09)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans or superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implementar o agente de simulação de negociação salarial multi-turno com cenários configuráveis, uso da referência salarial da RAIS e feedback acionável em 4 blocos.

**Architecture:** Clean Architecture (`domain` → `application` → `adapters`). O subgrafo LangGraph usa `interrupt` e `MemorySaver` para pausar entre turnos, *Structured Output* para detectar fim natural (`acordo_fechado`, `impasse`, `encerrado_pela_usuaria`) e trava de segurança `max_turnos = 10`. Prompts ficam exclusivamente no Langfuse.

**Tech Stack:** Python 3.12+, LangGraph, langchain-openai (Gemini), Langfuse, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-01-negociacao-salarial-design.md`

## Global Constraints

- Prompts nunca podem ser colados no código Python; devem vir do Langfuse (`artemis/negociacao-recrutador`, `artemis/negociacao-feedback`), com fallback offline determinístico.
- Seguir Clean Architecture: `domain` não importa `langgraph`, `langchain` nem `adapters`.
- Perfil padrão automático do recrutador no estado: `"realista"`.
- Teto silencioso no estado: `max_turnos = 10`.
- Type hints em todas as funções públicas; `ruff` (`line-length = 120`) e `pytest` devem passar sem erros.

## Review Focus

- Turno 10 ainda `"em_andamento"` força fechamento e roteia para `feedback` sem loop infinito.
- Comando `/encerrar` digitado pela usuária no `interrupt` encerra imediatamente com status `"encerrado_pela_usuaria"` e gera `feedback`.
- Ausência de chaves do Langfuse ou LLM não quebra o chat nem os testes (usa adaptadores padrão offline).
- `referencia_de_dados_salariais` lida corretamente com dados ausentes ou parciais (quando ocupação/UF não tem todas as faixas).
- Feedback final inclui os 4 blocos exigidos mesmo no fallback offline.

---

### Task 1: Domínio da Negociação

**Files:**
- Create: `src/agentes/domain/negociacao.py`
- Test: `tests/agentes/test_negociacao_domain.py`

**Interfaces:**
- Produces: `CenarioNegociacao`, `PerfilRecrutador`, `StatusNegociacao`, `ReferenciaSalarial`, `ContextoNegociacao`, `MensagemNegociacao`, `TurnoNegociador`, `MAX_TURNOS`, `referencia_de_dados_salariais`, `aplicar_trava_de_turnos`, `eh_comando_encerrar`, `resposta_padrao_recrutador`, `feedback_padrao`.

- [ ] **Step 1: Escrever testes que falham (`tests/agentes/test_negociacao_domain.py`)**
  - Testar extração de `ReferenciaSalarial` a partir de `DadosSalariais`.
  - Testar `aplicar_trava_de_turnos` no turno 10 forcando status final e mensagem da diretoria.
  - Testar `eh_comando_encerrar` para `/encerrar`, `/sair` e falas normais.
  - Testar `feedback_padrao` contendo os 4 blocos obrigatórios.
- [ ] **Step 2: Rodar `pytest tests/agentes/test_negociacao_domain.py` e confirmar falha**
- [ ] **Step 3: Implementar `src/agentes/domain/negociacao.py`**
- [ ] **Step 4: Rodar `pytest tests/agentes/test_negociacao_domain.py` e confirmar sucesso**
- [ ] **Step 5: Commit**

---

### Task 2: Portas e Subgrafo LangGraph

**Files:**
- Modify: `src/agentes/application/portas.py`
- Create: `src/agentes/application/negociacao.py`
- Test: `tests/agentes/test_negociacao_grafo.py`

**Interfaces:**
- Consumes: `src/agentes/domain/negociacao.py`
- Produces: `NegociadorLLM`, `AvaliadorNegociacao`, `EstadoNegociacao`, `construir_grafo_negociacao`.

- [ ] **Step 1: Escrever testes que falham (`tests/agentes/test_negociacao_grafo.py`)**
  - Fluxo com `interrupt` e `Command(resume=...)` até `acordo_fechado`.
  - Fluxo encerrado com `/encerrar` indo direto ao `feedback`.
  - Fluxo atingindo `max_turnos = 10` e forçando ida ao `feedback`.
  - Verificação de que o perfil padrão no estado é `"realista"`.
- [ ] **Step 2: Rodar `pytest tests/agentes/test_negociacao_grafo.py` e confirmar falha**
- [ ] **Step 3: Atualizar `src/agentes/application/portas.py` e criar `src/agentes/application/negociacao.py`**
- [ ] **Step 4: Rodar `pytest tests/agentes/test_negociacao_grafo.py` e confirmar sucesso**
- [ ] **Step 5: Commit**

---

### Task 3: Adaptadores LLM + Langfuse e Fallback

**Files:**
- Create: `src/agentes/adapters/negociacao_llm.py`
- Test: `tests/agentes/test_negociacao_llm.py`

**Interfaces:**
- Consumes: `NegociadorLLM`, `AvaliadorNegociacao`, `PromptLangfuse`, `prompt_template`
- Produces: `NegociadorPadrao`, `AvaliadorPadrao`, `NegociadorGemini`, `AvaliadorGemini`, `negociacao_de_ambiente`.

- [ ] **Step 1: Escrever testes que falham (`tests/agentes/test_negociacao_llm.py`)**
  - Testar `NegociadorGemini` com dublê de modelo estruturado e `PromptLangfuse` falso.
  - Testar fallback automático quando Langfuse ou API falha.
  - Testar que nenhum texto de prompt está hardcoded no módulo.
- [ ] **Step 2: Rodar `pytest tests/agentes/test_negociacao_llm.py` e confirmar falha**
- [ ] **Step 3: Implementar `src/agentes/adapters/negociacao_llm.py`**
- [ ] **Step 4: Rodar `pytest tests/agentes/test_negociacao_llm.py` e confirmar sucesso**
- [ ] **Step 5: Commit**

---

### Task 4: Integração `/negociar` no Chat

**Files:**
- Modify: `src/agentes/chat.py`
- Modify: `src/agentes/demo.py`
- Test: `tests/agentes/test_chat_negociacao.py`

- [ ] **Step 1: Escrever testes que falham (`tests/agentes/test_chat_negociacao.py`)**
  - Testar `/negociar` no `chat.py` simulando entradas do usuário (cenário, cargo, UF, salário alvo opcional, turnos de fala e recebimento do feedback).
- [ ] **Step 2: Rodar `pytest tests/agentes/test_chat_negociacao.py` e confirmar falha**
- [ ] **Step 3: Integrar comando `/negociar` em `chat.py` e `demo.py`**
- [ ] **Step 4: Rodar toda a suíte `pytest -q` e `ruff check`**
- [ ] **Step 5: Commit**

---

### Task 5: Documentação

**Files:**
- Modify: `README.md`
- Modify: `docs/multiagentes.md`

- [ ] **Step 1: Atualizar `README.md` e `docs/multiagentes.md` com o subgrafo de negociação, `/negociar` e nomes dos prompts no Langfuse**
- [ ] **Step 2: Commit**
