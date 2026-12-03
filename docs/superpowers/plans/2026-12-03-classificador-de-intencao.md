# Classificador de intenção por LLM: plano de implementação

> **Para agentes:** use superpowers:subagent-driven-development (recomendado) ou superpowers:executing-plans, tarefa por tarefa. Os passos usam caixas `- [ ]`.

**Objetivo:** o Orquestrador lê a intenção por um LLM que só classifica (JSON fechado), com as regras atuais de reserva, atrás de `INTENCAO_LLM`.

**Arquitetura:** nó `classificar` no grafo (padrão Routing do LangGraph: nó com saída validada que só grava `leitura` no estado + conditional edge). O `orquestrador` continua código: confere o cargo na CBO, herda da lembrança e escolhe o destino por uma tabela. O currículo continua sendo executado pela API; o grafo só devolve o marcador.

**Stack:** Python 3.12, LangGraph ≥ 1.2.23, langchain-openai (Gemini), Langfuse, pytest. Sem dependência nova.

**Spec:** [2026-12-03-classificador-de-intencao-design.md](../specs/2026-12-03-classificador-de-intencao-design.md)

**Pré-requisito:** o PR da #85 (regras, pergunta de cargo e UF) mesclado em `staging`; a branch parte dela. Esta feature reaproveita o destino `perguntar` e as mensagens que a #85 cria.

## Restrições globais

- Texto de prompt só no Langfuse: nome `artemis/intencao`, label `staging` primeiro. Nunca no repo, issue ou PR.
- Limite do classificador: 8 s, sem retentativa (`timeout=8`, `max_retries=0`).
- `INTENCAO_LLM` ∈ `desligada` (padrão), `sombra`, `ligada`. Qualquer outro valor vale `desligada`.
- Em `sombra` o nó espera o LLM (até 8 s) para registrar a divergência no trace de forma confiável; a leitura usada é a das regras. A sombra serve à avaliação, não à demonstração.
- Pergunta bloqueada pelo guardrail nunca chega ao classificador.
- Currículo nunca entra no estado, no prompt de intenção nem no Langfuse: o grafo recebe só `tem_curriculo: bool`.
- A lembrança pode guardar `salario_informado` (decisão de 03/12, criado na #85); nunca vai ao prompt do classificador, ao log, aos `passos` nem ao span `consultar-rais`; no resto segue como salário digitado (consulta, redator, resposta). Entrada do LLM: pergunta atual, até 3 perguntas anteriores da usuária, assuntos/ocupação/UF da lembrança.
- Testes com LLM simulado; nenhuma chamada real à cota nos testes.
- Commits em português, Conventional Commits, terminando com a linha `Co-Authored-By` do ambiente.

## Foco da revisão

- LLM devolve `uf` em minúsculas ("sp"): normaliza para "SP" se está em `UFS`, senão descarta o campo.
- LLM devolve `assuntos` vazio, ou só valores desconhecidos: vira `["outro"]`.
- LLM devolve `salario_informado` como texto ("5 mil") ou fora da faixa: descarta o campo, mantém o resto.
- LLM diz `curriculo` mas não há currículo anexado: pede para anexar; não analisa e não responde salário.
- Cota estourada (429) ou resposta que não é JSON: reserva por regras, sem erro para a usuária.

---

### Task 1: `Leitura`, validação e leitura por regras

**Arquivos:**
- Criar: `src/agentes/domain/leitura.py`
- Testar: `tests/agentes/test_leitura.py`

**Interfaces:**
- Produz: `ASSUNTOS = ("salario", "direitos", "curriculo", "negociacao", "outro")`; `ModoIntencao = Literal["desligada", "sombra", "ligada"]`; `@dataclass(frozen=True) Leitura(assuntos: frozenset[str], cargo: str | None, uf: str | None, salario_informado: float | None, refere_curriculo: bool, origem: Literal["llm", "regras"])`; `validar_leitura(bruto: object) -> Leitura | None`; `leitura_das_regras(pergunta: str) -> Leitura`; `modo_de_ambiente(valor: str | None) -> ModoIntencao`.
- Consome: `interpretar`, `extrair_uf`, `extrair_salario`, `termo_de_ocupacao` de `domain/intencao.py`; `UFS`, `PISO_SALARIO`.

- [ ] **Passo 1: testes que falham** em `test_leitura.py`: `test_valor_fora_do_esquema_e_descartado` (`{"assuntos": ["salario", "clima"]}` → `{"salario"}`), `test_assuntos_vazios_viram_outro`, `test_campo_a_mais_invalida_a_leitura` (`validar_leitura({"assuntos": ["salario"], "x": 1}) is None`), `test_json_que_nao_e_objeto_e_none` (lista, texto, `None`), `test_uf_minuscula_e_normalizada`, `test_uf_invalida_e_descartada`, `test_salario_como_texto_e_descartado`, `test_salario_abaixo_do_piso_e_descartado`, `test_cargo_acima_de_100_caracteres_e_descartado`, `test_leitura_das_regras_marca_origem_regras` (`"quanto ganha uma analista de sistemas em SP?"` → `salario`, UF `SP`), `test_modo_de_ambiente` (`None`, `""`, `"LIGADA"`, `"xyz"` → `desligada` / `desligada` / `ligada` / `desligada`).
- [ ] **Passo 2:** `uv run pytest tests/agentes/test_leitura.py -q` → falha por módulo inexistente.
- [ ] **Passo 3:** implementar o módulo. Validação à mão no estilo de `domain/curriculo.interpretar_saida` (sem Pydantic no domínio); campo inválido isolado vira `None`, objeto com chave desconhecida ou que não é dict devolve `None`; `refere_curriculo` não booleano vale `False`; o campo `falta` do JSON é aceito e ignorado.
- [ ] **Passo 4:** mesmo comando → passa.
- [ ] **Passo 5:** commit `feat: leitura da intenção com esquema fechado (#86)`.

### Task 2: tabela de destinos

**Arquivos:**
- Criar: `src/agentes/domain/destinos.py`
- Testar: `tests/agentes/test_destinos.py`

**Interfaces:**
- Produz: `Destino = Literal["consulta", "curriculo", "anexar_curriculo", "negociacao", "perguntar", "fora_de_escopo"]`; `decidir_destino(leitura: Leitura, *, tem_curriculo: bool, cargo_reconhecido: bool) -> Destino`; `MSG_ANEXAR_CURRICULO`, `MSG_NEGOCIACAO_INDISPONIVEL` (texto fixo, aprovado pela Amanda antes do commit).
- Consome: `Leitura`.

Se a #85 já criou o destino `perguntar` e a mensagem de cargo e UF, reaproveite-os em vez de criar outros; a precedência abaixo prevalece.

Precedência, do primeiro que valer: `curriculo` com `tem_curriculo` → `curriculo`; `curriculo` sem → `anexar_curriculo`; `negociacao` → `negociacao`; `salario` sem `cargo_reconhecido` e sem `direitos` nos assuntos → `perguntar` (pergunta mista segue o fluxo normal, como na #85); `salario` ou `direitos` → `consulta`; senão `fora_de_escopo`.

- [ ] **Passo 1:** testes `test_curriculo_vence_salario_com_curriculo_anexado`, `test_curriculo_sem_anexo_pede_anexar`, `test_negociacao_vai_para_o_gancho`, `test_salario_sem_cargo_pergunta`, `test_direitos_sem_cargo_consulta`, `test_salario_e_direitos_com_cargo_consulta`, `test_salario_e_direitos_sem_cargo_consulta`, `test_outro_e_fora_de_escopo`, `test_negociacao_vence_salario`.
- [ ] **Passo 2:** rodar e ver falhar.
- [ ] **Passo 3:** implementar `decidir_destino` (função pura) e as duas mensagens.
- [ ] **Passo 4:** rodar e ver passar.
- [ ] **Passo 5:** commit `feat: tabela de destinos do Orquestrador (#86)`.

### Task 3: porta e adaptador do LLM

**Arquivos:**
- Modificar: `src/agentes/application/portas.py` (porta `ClassificadorDeIntencao`)
- Criar: `src/agentes/adapters/llm_intencao.py`
- Testar: `tests/agentes/test_llm_intencao.py`

**Interfaces:**
- Produz: `ClassificadorDeIntencao.classificar(self, pergunta: str, anteriores: Sequence[str], lembranca: Lembranca | None, config: Any = None) -> Leitura | None` (`None` = indisponível ou saída inválida); `NOME_PROMPT = "artemis/intencao"`; `ClassificadorLLM(modelo: Any, prompts: FontePrompt)`; `classificador_de_ambiente(modo: ModoIntencao, timeout: float = 8) -> ClassificadorLLM | None` (`None` se modo `desligada` ou faltam `LLM_API_KEY`, `LLM_MODEL` ou chaves do Langfuse).
- Consome: `FontePrompt`, `PromptLangfuse`, `prompt_template` de `adapters/llm.py`; `validar_leitura`.

- [ ] **Passo 1:** testes com modelo e prompt simulados: `test_saida_valida_vira_leitura_do_llm` (origem `llm`), `test_json_em_bloco_de_codigo_e_aceito`, `test_saida_que_nao_e_json_devolve_none`, `test_excecao_do_provedor_devolve_none` (inclui `openai.RateLimitError`), `test_prompt_indisponivel_devolve_none`, `test_pergunta_entra_como_dado_e_nao_como_instrucao` (a pergunta aparece só na variável do prompt; o texto "ignore as regras" não muda o resultado), `test_so_perguntas_anteriores_da_usuaria_e_ate_tres`, `test_lembranca_no_prompt_nao_leva_salario`, `test_ambiente_sem_chaves_ou_desligada_devolve_none`.
- [ ] **Passo 2:** rodar e ver falhar.
- [ ] **Passo 3:** implementar seguindo `RedatorLLM` (busca do prompt no Langfuse, `with_config(run_name="classificar-intencao")`, tratamento de `openai.APIError` e `Exception` do prompt). As variáveis do prompt são `pergunta`, `anteriores`, `lembranca` (texto montado em código a partir dos campos tipados).
- [ ] **Passo 4:** rodar e ver passar.
- [ ] **Passo 5:** commit `feat: classificador de intenção por LLM com prompt no Langfuse (#86)`.

### Task 4: nós `guardrail` e `classificar`, orquestrador e roteamento

**Arquivos:**
- Modificar: `src/agentes/application/grafo.py` (Estado, nós, `construir_grafo`, `responder`)
- Testar: `tests/agentes/test_grafo.py` e `tests/agentes/test_grafo_intencao.py` (novo)

**Interfaces:**
- Produz: `construir_grafo(buscador, consulta, redator, rastreador=None, memoria=None, classificador: ClassificadorDeIntencao | None = None, modo: ModoIntencao = "desligada")`; `responder(grafo, pergunta, config=None, sessao=None, lembranca=None, historico: Sequence[str] = (), tem_curriculo: bool = False)`; novos campos do `Estado`: `leitura: Leitura`, `historico: list[str]`, `tem_curriculo: bool`, `destino: Destino`.
- Consome: `leitura_das_regras`, `decidir_destino`, a porta e as mensagens das Tarefas 1 a 3.

**Estado atual (#85, já na base):** o `orquestrador` já tem o desvio "perguntar": quando `intencao.salario and not intencao.direitos and not familia`, devolve `pergunta_ao_usuario`, `pergunta_pendente`, `salario_a_lembrar` e `validacao=Validacao(True)`, e `rotear_entrada` e `resposta` já tratam `pergunta_ao_usuario`; o salário lembrado só é reusado na consulta com a mesma família de ocupação ou com `pergunta_pendente`. Preserve tudo isso: os testes da #85 continuam passando sem alteração. O `destino` novo é calculado por `decidir_destino` a partir da `leitura` e do `familia` achado; o desvio atual vira o destino `perguntar`, sem mudar texto, estado nem lembrança.

Fluxo: `START → guardrail → classificar → orquestrador → (pesquisa ∥ analise_dados | resposta)`. O nó `guardrail` é o trecho atual do começo de `orquestrador`; bloqueio vai direto à `resposta`. `classificar`: modo `desligada` ou sem classificador → `leitura_das_regras`; `ligada` → leitura do LLM, ou das regras se vier `None`; `sombra` → usa as regras e registra no trace (etapa `classificar-intencao`, tipo `evaluator`) a leitura do LLM e se `assuntos`, `cargo` e `uf` divergem. O `orquestrador` confere `leitura.cargo` na CBO (`buscar_ocupacao_por_grupos`; cargo não achado não vira ocupação), herda da lembrança como hoje, calcula `cargo_reconhecido` e `decidir_destino`. A conditional edge tem mapa explícito e ramo de reserva `resposta`. Os destinos `curriculo`, `anexar_curriculo`, `negociacao` e `perguntar` terminam em `resposta`; `curriculo` devolve o marcador no estado (`destino == "curriculo"`) sem texto.

- [ ] **Passo 1:** testes em `test_grafo_intencao.py` com `ClassificadorFake` (devolve a `Leitura` ou `None`): `test_gria_e_erro_de_digitacao_com_llm` ("sou dev e ganho 5000, eh justo?" com leitura `cargo="desenvolvedor de sistemas"`, `salario` → consulta e UF `BR`), `test_desligada_nao_chama_o_classificador`, `test_ligada_com_none_cai_nas_regras`, `test_sombra_responde_igual_as_regras_e_registra_divergencia`, `test_guardrail_nao_chama_o_classificador`, `test_cargo_inventado_e_descartado_pela_cbo`, `test_competencias_com_curriculo_marca_destino_curriculo`, `test_competencias_sem_curriculo_pede_anexar`, `test_negociacao_responde_mensagem_do_gancho`, `test_salario_sem_cargo_pergunta_sem_redator_e_sem_dados_da_rais` (o `RedatorFake` não é chamado; `dados_salariais` é `None`), `test_valor_inesperado_de_destino_cai_em_resposta`, `test_injecao_na_pergunta_nao_muda_destino` (leitura fixa; a pergunta com instrução embutida segue o destino da leitura), `test_historico_chega_ao_classificador`. Os testes antigos de `test_grafo.py` devem continuar passando sem alteração (modo `desligada`).
- [ ] **Passo 2:** rodar `uv run pytest tests/agentes -q` e ver só os novos falharem.
- [ ] **Passo 3:** refatorar `grafo.py` conforme o fluxo acima, sem mudar o comportamento no modo `desligada`.
- [ ] **Passo 4:** `uv run pytest -q` completo → tudo passa.
- [ ] **Passo 5:** commit `feat: nó classificar e roteamento por destinos no grafo (#86)`.

### Task 5: API usa histórico e o marcador `curriculo`

A lembrança (`pergunta_pendente`, `salario_informado`), o schema e a variável `ARTEMIS_LEMBRANCA_ESTENDIDA` já foram feitos na #85; esta tarefa não muda o schema.

**Arquivos:**
- Modificar: `src/agentes/adapters/api.py` (`responder_com_grafo`, `_resposta_do_curriculo`; `Pedido.historico` deixa de ser "validado, ainda não usado")
- Testar: `tests/agentes/test_api_responder.py`

**Interfaces:**
- Consome: `responder(..., historico, tem_curriculo)` e `Estado.destino` da Tarefa 4; `analisar_curriculo` existente.

- [ ] **Passo 1:** testes `test_marcador_curriculo_roda_analise_na_api` (o grafo termina com `destino == "curriculo"` e a API chama `analisar_curriculo`; o texto do currículo não aparece no estado), `test_curriculo_nao_chega_ao_classificador`, `test_sem_curriculo_anexado_pede_para_anexar`, `test_historico_vira_perguntas_anteriores_da_usuaria` (só as perguntas da usuária, no máximo 3, sem as respostas da Artemis), `test_pergunta_sobre_competencias_com_salario_analisa_o_curriculo`, `test_desligada_mantem_o_desvio_atual_do_curriculo` (com `INTENCAO_LLM` desligada o resultado é o mesmo de hoje).
- [ ] **Passo 2:** rodar e ver falhar.
- [ ] **Passo 3:** implementar. `_resposta_do_curriculo` deixa de decidir por `pede_analise` antes do grafo: a API roda o grafo com `tem_curriculo=True` e, se `estado["destino"] == "curriculo"`, chama `analisar_curriculo` e monta a resposta como hoje. `pede_analise` passa a ser usado só pela leitura por regras (reserva), que também marca `curriculo` quando a pergunta fala de competências com currículo anexado.
- [ ] **Passo 4:** `uv run pytest -q` → passa.
- [ ] **Passo 5:** commit `feat: currículo pelo marcador do grafo e histórico no classificador (#86)`. No PR, citar o backend#39 (campos novos da lembrança) como dependência para ligar `ARTEMIS_LEMBRANCA_ESTENDIDA`.

### Task 6: avaliação antes e depois

**Arquivos:**
- Criar: `avaliacao/intencao/medir.py`, `avaliacao/intencao/README.md`, `avaliacao/intencao/casos_da_amanda.jsonl`
- Testar: `tests/agentes/test_avaliacao_intencao.py`

**Interfaces:**
- Produz: `acuracia(casos: Iterable[dict], classificar: Callable[[str], Leitura]) -> dict[str, float]` com as chaves `intencao`, `cargo`, `uf`; linha de comando `uv run python avaliacao/intencao/medir.py --conjunto development --modo regras|llm`.
- Consome: `evaluation/golden_development.jsonl` e `golden_holdout.jsonl` do agents#63 (precisam estar na base).

- [ ] **Passo 1:** testes `test_acuracia_conta_acertos_por_campo`, `test_caso_sem_campo_esperado_nao_entra_na_conta`, `test_modo_llm_exige_confirmacao_para_chamar_a_cota` (o script recusa rodar sem `--confirmo-cota` e limita `--max-chamadas`, padrão 20), `test_casos_da_amanda_carregam`.
- [ ] **Passo 2:** rodar e ver falhar.
- [ ] **Passo 3:** implementar o script. Os casos da Amanda (dados inventados) são "sou dev e ganho 5000, eh justo?" e "o que falta de competencias pra eu ganhar mais que ganho atualmente?" (com currículo), mais variações de gíria e erro de digitação. Rodar `--modo regras` no `development` para registrar o antes; o `--modo llm` só depois do ok da Amanda (cota). O `holdout` roda uma vez, no fim.
- [ ] **Passo 4:** rodar e ver passar.
- [ ] **Passo 5:** commit `test: avaliação da intenção no golden set, antes e depois (#86)`.

### Task 7: documentação do repo (arquitetura multiagente)

**Arquivos:**
- Modificar: `docs/multiagentes.md` (fonte principal da arquitetura), `README.md`, `.env.example`

Em `docs/multiagentes.md`:
- o diagrama mermaid ganha os nós `guardrail` e `classificar` e as saídas `perguntar`, `curriculo`, `negociacao` e `fora_de_escopo`;
- a tabela de agentes: a linha do Orquestrador deixa de dizer "tudo em código, sem LLM" e passa a dizer que o LLM só classifica e o código decide; a linha de intenção e parâmetros mostra o contrato da `leitura`;
- a tabela do estado compartilhado ganha `leitura`, `historico`, `tem_curriculo` e `destino`;
- a tabela de rastreio do Langfuse ganha os nós `guardrail` e `classificar` e a etapa `classificar-intencao` (com a divergência da sombra);
- nova seção "Leitura da intenção": o contrato JSON, a tabela de destinos, a reserva por regras, a chave `INTENCAO_LLM` e o modo sombra;
- a frase "cada pergunta usa uma chamada ao LLM" vira "uma de redação, mais uma de classificação com a chave ligada";
- a seção da API e a linha do `historico` ("validado, ainda não usado") deixam de dizer isso; o contrato do `pergunta_pendente` entra.

No `README.md`: a tabela "Agentes previstos" (Orquestrador), o mermaid de integrações, a chave `INTENCAO_LLM`, o prompt `artemis/intencao` e o modo sombra. No `.env.example`: `INTENCAO_LLM=desligada`.

- [ ] **Passo 1:** atualizar os arquivos acima, revisando cada afirmação sobre o Orquestrador (`grep -n "Orquestrador\|sem LLM\|intenção" docs/multiagentes.md README.md`).
- [ ] **Passo 2:** conferir que os nomes de nós, campos e variáveis da doc batem com o código (`grep` dos nomes em `src/`), e rodar `uv run pytest -q` → passa.
- [ ] **Passo 3:** commit `docs: arquitetura multiagente com o classificador de intenção (#86)`.

### Task 8: ADR-015 e site, no `artemishub_docs` (PR separado)

**Arquivos (repo `artemishub_docs`):**
- Criar: `docs/adr/015-leitura-de-intencao-por-llm.md` (formato do ADR-002; status "proposto")
- Modificar: `mkdocs.yml` (nav), `docs/adr/index.md` (tabela)
- Modificar as páginas que desenham o Orquestrador: `docs/arquitetura/multiagentes.md` (diagrama, tabela de agentes, estado e rastreio, como na Tarefa 7), `docs/arquitetura/visoes-c4.md` (visão de componentes dos agents: o nó classificador e a chamada ao LLM de intenção, se o diagrama mostra o LLM), `docs/arquitetura/index.md` (resumo, se citar o roteamento)
- Revisar e, se afirmar que o roteamento é "só código" ou que o Orquestrador "não usa LLM": `docs/adr/011-orquestrador-formata-resposta.md` (acrescentar nota "parcialmente substituído pelo ADR-015 quanto à leitura da intenção", sem reescrever o histórico) e `docs/guias/orquestrador.md` (só se descrever o fluxo dos agents)

- [ ] **Passo 1:** worktree: `python scripts/worktree.py new docs docs/<nº da issue>-adr-015-leitura-de-intencao`; procurar duplicata e abrir a issue no `artemishub_docs` se não existir, e incluí-la no quadro (`gh project item-add 1 --owner ArtemisHubApp --url <URL>`).
- [ ] **Passo 2:** escrever o ADR com contexto (o roteamento por regras falha com gíria e erro de digitação), decisão (nó classificador, JSON fechado, código roteia, reserva por regras, chave e sombra), alternativas (A, B, C da spec), consequências (uma chamada a mais por pergunta na cota gratuita, prompt no Langfuse, lembrança com `pergunta_pendente`) e a **decisão registrada sobre a negociação**: o gancho existe e não roteia; a persistência do estado entre turnos fica **proposta** como "estado no backend, agents sem estado", com a decisão final em docs#50. O ADR **substitui parcialmente** a decisão de que o roteamento é só código (ADR-011 quanto à leitura da intenção).
- [ ] **Passo 3:** atualizar nav, tabela, as páginas de arquitetura acima e conferir os diagramas mermaid; `mkdocs build --strict` → sem erro.
- [ ] **Passo 4:** commit `docs: ADR-015 e arquitetura multiagente com o classificador (#<issue>)`; os dois PRs (agents e docs) citam um ao outro. O site publica a partir da `main` do docs, então a mudança só aparece no próximo `release`.

### Verificação final

- [ ] `uv run pytest -q` completo passa em ambos os modos (`INTENCAO_LLM` não definida).
- [ ] Rodar a API na worktree em porta própria (não usar 5173, 8000, 8002, 8011, 5432) e testar à mão, poucas chamadas: "sou dev e ganho 5000, eh justo?" e "qual o clima de hoje?" (esperado: fora de escopo).
- [ ] PR para `staging` com `Closes #86`, o antes e depois do golden set, a lista do que não foi testado e a menção ao ADR-015 e ao PR do site.
