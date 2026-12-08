# Plano de Implementação: Simulação de Negociação Salarial (RF-09)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans or superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Implementar o agente de simulação de negociação salarial multi-turno com cenários configuráveis, referência salarial Oaxaca-Blinder (`EstimadorDeFaixa`) e feedback acionável em 4 blocos.

**Architecture:** Clean Architecture (`domain` → `application` → `adapters`). O subgrafo LangGraph usa `interrupt` e `MemorySaver` para pausar entre turnos, *Structured Output* para detectar fim natural (`acordo_fechado`, `impasse`, `encerrado_pela_usuaria`) e trava de segurança `max_turnos = 10`. Prompts ficam exclusivamente no Langfuse; sem IA/Langfuse, o simulador informa indisponibilidade.

**Tech Stack:** Python 3.12+, LangGraph, langchain-openai (Gemini), Langfuse, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-01-negociacao-salarial-design.md`

## Global Constraints

- Prompts nunca podem ser colados no código Python; devem vir do Langfuse (`artemis/negociacao-recrutador`, `artemis/negociacao-feedback`).
- Sem LLM ou Langfuse configurados, `/negociar` informa indisponibilidade em vez de simular ou avaliar de forma fictícia.
- Seguir Clean Architecture: `domain` não importa `langgraph`, `langchain` nem `adapters`.
- Perfil padrão automático do recrutador no estado: `"realista"`.
- Teto silencioso no estado: `max_turnos = 10`.
- Type hints em todas as funções públicas; `ruff` (`line-length = 120`) e `pytest` devem passar sem erros.

## Review Focus

- Turno 10 ainda `"em_andamento"` força fechamento e roteia para `feedback` sem loop infinito.
- Comando `/encerrar` digitado pela usuária no `interrupt` encerra imediatamente com status `"encerrado_pela_usuaria"` e gera `feedback`.
- Saída vazia, `None`, inválida ou exceção no LLM/chat não fecha acordo falso nem derruba o terminal.
- Higienização e tags `<fala>` impedem injeção de falantes falsos no histórico e validam UF contra as 27 siglas.
- `referencia_de_faixa_salarial` extrai `p25`, `p50` e `p75` da saída do `EstimadorDeFaixa` (Oaxaca-Blinder), priorizando `na_jornada.referencia`.

---

### Task 1: Domínio da Negociação

**Files:**
- Create: `src/agentes/domain/negociacao.py`
- Test: `tests/agentes/test_negociacao_domain.py`

- [x] **Step 1: Escrever testes (`tests/agentes/test_negociacao_domain.py`)**
- [x] **Step 2: Rodar `pytest` e confirmar falha**
- [x] **Step 3: Implementar `src/agentes/domain/negociacao.py`** (`referencia_de_faixa_salarial`, `aplicar_trava_de_turnos`, `eh_comando_encerrar`, `SimuladorIndisponivel`)
- [x] **Step 4: Rodar `pytest` e `ruff` e confirmar sucesso**
- [x] **Step 5: Commit**

---

### Task 2: Portas e Subgrafo LangGraph

**Files:**
- Modify: `src/agentes/application/portas.py`
- Create: `src/agentes/application/negociacao.py`
- Test: `tests/agentes/test_negociacao_grafo.py`

- [x] **Step 1: Escrever testes (`tests/agentes/test_negociacao_grafo.py`)**
- [x] **Step 2: Rodar `pytest` e confirmar falha**
- [x] **Step 3: Atualizar `src/agentes/application/portas.py` e criar `src/agentes/application/negociacao.py`**
- [x] **Step 4: Rodar `pytest` e `ruff` e confirmar sucesso**
- [x] **Step 5: Commit**

---

### Task 3: Adaptadores LLM + Langfuse, Proteção e Higienização

**Files:**
- Create: `src/agentes/adapters/negociacao_llm.py`
- Test: `tests/agentes/test_negociacao_llm.py`

- [x] **Step 1: Escrever testes (`tests/agentes/test_negociacao_llm.py`) cobrindo Structured Output, saídas inválidas, higienização XML e ausência de chaves**
- [x] **Step 2: Rodar `pytest` e confirmar falha**
- [x] **Step 3: Implementar `src/agentes/adapters/negociacao_llm.py`**
- [x] **Step 4: Rodar `pytest` e `ruff` e confirmar sucesso**
- [x] **Step 5: Commit**

---

### Task 4: Integração `/negociar` no Chat com `EstimadorDeFaixa`

**Files:**
- Modify: `src/agentes/chat.py`
- Test: `tests/agentes/test_chat_negociacao.py`

- [x] **Step 1: Escrever testes (`tests/agentes/test_chat_negociacao.py`)**
- [x] **Step 2: Rodar `pytest` e confirmar falha**
- [x] **Step 3: Integrar `/negociar` em `chat.py` com `EstimadorDeFaixa` e `try/except`**
- [x] **Step 4: Rodar suíte completa `pytest -q` e `ruff check .`**
- [x] **Step 5: Commit**

---

### Task 5: Documentação

**Files:**
- Modify: `README.md`
- Modify: `docs/multiagentes.md`

- [x] **Step 1: Atualizar `README.md` e `docs/multiagentes.md` com o subgrafo de negociação, `/negociar`, `EstimadorDeFaixa` e nomes dos prompts no Langfuse**
- [x] **Step 2: Commit**
