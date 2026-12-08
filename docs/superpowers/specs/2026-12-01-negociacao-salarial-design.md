# Spec: Agente de Simulação de Negociação Salarial (RF-09)

- **Issue:** [ArtemisHubApp/artemishub_agents#13](https://github.com/ArtemisHubApp/artemishub_agents/issues/13)
- **Data:** 2026-12-01 (atualizada em 2026-12-08)
- **Tamanho / Risco:** S2 / R2
- **Persona:** Juliana (Valorização profissional e remuneração)

## 1. Objetivo

Permitir que a usuária pratique uma negociação salarial em conversa multi-turno com IA, usando a faixa de referência sem viés do modelo Oaxaca-Blinder (`EstimadorDeFaixa`) e recebendo ao final um diagnóstico acionável em 4 blocos.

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
  - `uf`: sigla do estado (validada contra as 27 UFs brasileiras; fallback `"BR"`).
  - `referencia`: `ReferenciaSalarial(piso, mediana, teto, fonte, uf)` obtida do `EstimadorDeFaixa` (modelo Oaxaca-Blinder, sem dependência de sexo), usando escolaridade, anos de experiência e jornada semanal opcional (ou base 40 h).
  - `salario_alvo`: `float | None` (opcional — quanto a usuária pretende pedir).
  - Quando o modelo de faixa não estiver disponível ou faltarem escolaridade/experiência, a simulação avisa e segue sem âncora numérica.
- **Perfil do recrutador (`PerfilRecrutador`):**
  - `"colaborativo"` (Fácil): reconhece valor de mercado logo no início, aceita argumentos embasados com pouca resistência e tem margem até o teto/quantil superior.
  - `"realista"` (Médio — **padrão automático** no estado): traz objeções comuns de RH e exige justificativa com entregas ou dados de mercado antes de ceder.
  - `"rigido"` (Difícil): defende piso/mediana com firmeza, recusa o primeiro aumento direto e redireciona para benefícios, bônus ou revisão em 6 meses.
  - O parâmetro fica no estado do grafo para permitir exposição na interface no futuro.

### 3.2 Turnos, Structured Output e Encerramento

- A cada turno do recrutador, o agente usa **Structured Output** retornando:
  - `resposta_recrutador: str` — texto exibido para a usuária (cortando eventuais falas atribuídas à usuária e limitado a `2000` caracteres).
  - `status_negociacao: StatusNegociacao` — enum com os valores `"em_andamento"`, `"acordo_fechado"`, `"impasse"`, `"encerrado_pela_usuaria"`.
- **Roteamento (`conditional_edge`):**
  - Enquanto `status_negociacao == "em_andamento"` e `turnos < max_turnos`: pausa via `interrupt` aguardando a próxima fala da usuária.
  - Se a usuária digitar `/encerrar` (ou `/sair`, `/fim`), o status passa para `"encerrado_pela_usuaria"` e vai direto ao nó de Feedback.
  - Quando o status muda para qualquer valor final (`"acordo_fechado"`, `"impasse"`, `"encerrado_pela_usuaria"`), roteia para o nó `feedback`.
- **Trava de segurança (`max_turnos = 10`):**
  - Teto silencioso no estado. Ao atingir `turnos >= max_turnos` ainda em andamento, o recrutador responde com fechamento padrão (*"Vou levar sua proposta para a diretoria e retornamos em seguida."*) e o fluxo roteia obrigatoriamente para o nó `feedback`.

### 3.3 Segurança, Saída Inválida e Modo Sem IA

- **Higienização e delimitação (I3):** cargo, UF e histórico são normalizados (`NFKC`), caracteres de controle/invisíveis (`Cc`/`Cf`) são removidos, quebras de linha/tabs são colapsadas, rótulos iniciais são neutralizados (`Recrutador:` → `Recrutador -`), caracteres XML são escapados (`html.escape`) e cada fala é delimitada em `<fala n="..." autora="...">...</fala>` com limites de quantidade (`20`) e tamanho (`600` chars/fala, `6000` total).
- **Saída inválida (I1):** exceções do modelo, `None`, esquema inválido ou resposta vazia devolvem turno neutro (`em_andamento`) pedindo repetição da fala, sem fechar acordo falso; no `chat.py`, a chamada fica dentro de `try/except`.
- **Sem IA / Langfuse (C2):** não há simulação nem avaliação fictícia offline; sem chaves de LLM/Langfuse configuradas (ou se o prompt estiver indisponível), `/negociar` informa indisponibilidade (`MSG_SIMULADOR_INDISPONIVEL`), e falhas no avaliador retornam `MSG_AVALIACAO_INDISPONIVEL`.

### 3.4 Feedback Final (4 Blocos)

O nó `feedback` gera um diagnóstico acionável conectado à referência salarial da sessão, estruturado em 4 blocos:
1. **Resultado da Negociação vs. Referência de Mercado** (comparação entre valor inicial pedido, desfecho e piso/mediana/teto).
2. **Pontos Fortes (O que funcionou)** (1 a 3 acertos concretos extraídos das falas da usuária).
3. **Pontos de Atenção (Onde perdeu força)** (1 a 2 vulnerabilidades específicas na argumentação).
4. **Reescrita Prática ("Como dizer da próxima vez")** (uma fala real da usuária vs. versão reformulada).

## 4. Arquitetura (Clean Architecture)

- `src/agentes/domain/negociacao.py`: modelos imutáveis (`ContextoNegociacao`, `ReferenciaSalarial`, `TurnoNegociador`, `MensagemNegociacao`), `MAX_TURNOS = 10`, `SimuladorIndisponivel`, extração da referência Oaxaca-Blinder (`referencia_de_faixa_salarial`), trava de turnos e comando de encerramento.
- `src/agentes/application/portas.py`: protocolos `NegociadorLLM` e `AvaliadorNegociacao`.
- `src/agentes/application/negociacao.py`: subgrafo LangGraph (`EstadoNegociacao`, nós `recrutar`, `esperar_usuaria`, `feedback`, compilado com `MemorySaver`).
- `src/agentes/adapters/negociacao_llm.py`: adaptadores Gemini com `with_structured_output`, prompts no Langfuse (`artemis/negociacao-recrutador` e `artemis/negociacao-feedback`, nunca texto de prompt no código), higienização XML e tratamento de saída inválida.
- `src/agentes/chat.py`: suporte ao comando `/negociar` conectado ao `EstimadorDeFaixa` e protegido por `try/except`.

## 5. Fora de Escopo

- Persistência em Postgres para o checkpointer (`artemishub_docs#50`).
- Entrada/saída por áudio.
- Seleção manual do perfil de recrutador na UI (mantido como parâmetro de estado com padrão `"realista"`).
