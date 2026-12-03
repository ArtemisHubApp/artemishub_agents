# Spec: Agente de Simulação de Negociação Salarial (RF-09)

- **Issue:** [ArtemisHubApp/artemishub_agents#13](https://github.com/ArtemisHubApp/artemishub_agents/issues/13)
- **Data:** 2026-12-01
- **Tamanho / Risco:** S2 / R2
- **Persona:** Juliana (Valorização profissional e remuneração)

## 1. Objetivo

Permitir que a usuária pratique uma negociação salarial em conversa multi-turno com IA, usando a referência salarial da RAIS como base e recebendo ao final um diagnóstico acionável em 4 blocos.

## 2. Abordagens Avaliadas

- **Opção A (Escolhida):** Subgrafo LangGraph dedicado (`application/negociacao.py`) com `interrupt` e `MemorySaver`, integrado ao `chat.py` via comando `/negociar`. Mantém o grafo principal de perguntas/respostas isolado e já nasce no formato de subgrafo multi-turno previsto no ADR-002.
- **Opção B (Descartada):** Inserir os nós de negociação diretamente em `application/grafo.py`. Misturaria consultas de turno único com fluxo de `interrupt` multi-turno e aumentaria o acoplamento.

## 3. Escopo e Comportamento

### 3.1 Configuração da Simulação (Setup enxuto)

- **Cenário (`CenarioNegociacao`):**
  - `"aumento_promocao"`: pedido de aumento ou promoção interna.
  - `"nova_vaga"`: entrevista ou proposta de nova vaga.
- **Contexto base (`ContextoNegociacao`):**
  - `cargo`: nome da ocupação/cargo.
  - `uf`: sigla do estado (UF).
  - `referencia_salarial`: `ReferenciaSalarial(piso, mediana, teto)` obtida da consulta salarial (ou informada).
  - `salario_alvo`: `float | None` (opcional — quanto a usuária pretende pedir).
- **Perfil do recrutador (`PerfilRecrutador`):**
  - `"colaborativo"` (Fácil): reconhece valor de mercado logo no início, aceita argumentos embasados com pouca resistência e tem margem até o teto/quantil superior.
  - `"realista"` (Médio — **padrão automático** no estado): traz objeções comuns de RH e exige justificativa com entregas ou dados de mercado antes de ceder.
  - `"rigido"` (Difícil): defende piso/mediana com firmeza, recusa o primeiro aumento direto e redireciona para benefícios, bônus ou revisão em 6 meses.
  - O parâmetro fica no estado do grafo para permitir exposição na interface no futuro.

### 3.2 Turnos, Structured Output e Encerramento

- A cada turno do recrutador, o agente usa **Structured Output** retornando:
  - `resposta_recrutador: str` — texto exibido para a usuária.
  - `status_negociacao: StatusNegociacao` — enum com os valores `"em_andamento"`, `"acordo_fechado"`, `"impasse"`, `"encerrado_pela_usuaria"`.
- **Roteamento (`conditional_edge`):**
  - Enquanto `status_negociacao == "em_andamento"` e `turnos < max_turnos`: pausa via `interrupt` aguardando a próxima fala da usuária.
  - Se a usuária digitar `/encerrar` (ou `/sair` na simulação), o status passa para `"encerrado_pela_usuaria"` e vai direto ao nó de Feedback.
  - Quando o status muda para qualquer valor final (`"acordo_fechado"`, `"impasse"`, `"encerrado_pela_usuaria"`), roteia para o nó `feedback`.
- **Trava de segurança (`max_turnos = 10`):**
  - Teto silencioso no estado. Ao atingir `turnos >= max_turnos` ainda em andamento, o recrutador responde com fechamento padrão (*"Vou levar sua proposta para a diretoria e retornamos."*) e o fluxo roteia obrigatoriamente para o nó `feedback`.

### 3.3 Feedback Final (4 Blocos)

O nó `feedback` gera um diagnóstico acionável conectado à referência salarial da sessão, estruturado em 4 blocos:
1. **Resultado da Negociação vs. Referência de Mercado** (comparação entre valor inicial pedido, desfecho e piso/mediana/teto do Artemis).
2. **Pontos Fortes (O que funcionou)** (1 a 3 acertos concretos extraídos das falas da usuária).
3. **Pontos de Atenção (Onde perdeu força)** (1 a 2 vulnerabilidades específicas na argumentação).
4. **Reescrita Prática ("Como dizer da próxima vez")** (uma fala real da usuária vs. versão reformulada).

## 4. Arquitetura (Clean Architecture)

- `src/agentes/domain/negociacao.py`: modelos imutáveis (`ContextoNegociacao`, `ReferenciaSalarial`, `TurnoNegociador`, `MensagemNegociacao`), enums/Literals, `MAX_TURNOS = 10`, regras puras (extrair referência salarial de `DadosSalariais`, detectar comando de encerramento, aplicar trava de `max_turnos`, formatação de fallback offline, higienização e formatação do histórico em tags `<fala>` e corte de fala forjada na saída, #90).
- `src/agentes/application/portas.py`: protocolos `NegociadorLLM` e `AvaliadorNegociacao`.
- `src/agentes/application/negociacao.py`: subgrafo LangGraph (`EstadoNegociacao`, nós `recrutador`, `esperar_usuaria`, `feedback`, compilado com `MemorySaver`).
- `src/agentes/adapters/negociacao_llm.py`: adaptadores Gemini com `with_structured_output` e prompts no Langfuse (`artemis/negociacao-recrutador` e `artemis/negociacao-feedback`, nunca texto de prompt no código), com fallback determinístico quando sem chaves; saída inválida do LLM vira um turno neutro que pede repetição (não fecha acordo).
- `src/agentes/chat.py`: suporte ao comando `/negociar` para iniciar e conduzir a simulação no terminal.

## 5. Fora de Escopo

- Persistência em Postgres para o checkpointer (`artemishub_docs#50`, Semana 6).
- Entrada/saída por áudio (Semana 5).
- Seleção manual do perfil de recrutador na UI (mantido como parâmetro de estado com padrão `"realista"`).
