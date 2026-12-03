# Abreviações e pergunta de cargo e UF (#85): plano

Issue: [agents#85](https://github.com/ArtemisHubApp/artemishub_agents/issues/85). Tamanho S1, risco R2 (comportamento da IA visível à usuária). Só regras, sem LLM; é a parte segura para a demonstração de 04/12 e a base do #86 (spec: `2026-12-03-classificador-de-intencao-design.md`, na branch `feat/86-classificador-de-intencao`).

## Critérios de aceite

1. "sou dev e ganho 5000, eh justo?" acha a ocupação de desenvolvimento de sistemas; "eh" e outras abreviações de conversa não entram no termo da ocupação.
2. "dev", "devs" e, quando é a única palavra de ocupação, "desenvolvedor/desenvolvedora" apontam para desenvolvimento de sistemas (hoje caem em "Desenvolvedor de multimídia"). "desenvolvedor web" continua achando "Desenvolvedor web".
3. Pergunta de salário sem cargo reconhecido (e sem ocupação na lembrança) **pergunta o cargo e o estado**: resposta fixa em código, sem LLM de redação, sem dado da RAIS, sem fonte, `aprovada` verdadeiro.
4. A lembrança guarda o que foi perguntado (`pergunta_pendente`), sem salário, para entender a resposta seguinte ("analista de sistemas em SP"). Contrato: campo opcional em `lembranca` no schema `responder.v1`.
5. Docs atualizadas (README, `docs/multiagentes.md`); sem mudança de arquitetura, então sem ADR.

## Tarefas (teste antes do código)

### 1. Abreviações fora do termo da ocupação
- Testar: `tests/agentes/test_intencao.py`. Modificar: `src/agentes/domain/intencao.py` (`_PALAVRAS_DA_PERGUNTA`).
- Testes: `test_abreviacoes_de_conversa_nao_entram_no_termo` (parametrizado com `eh`, `vc`, `pq`, `tbm`, `qto`, `ta`) e `test_sou_dev_e_ganho_5000_eh_justo_e_pergunta_de_salario`.
- Commit: `fix: abreviações de conversa não entram na ocupação (#85)`.

### 2. Apelidos de ocupação
- Modificar: `src/agentes/domain/intencao.py` (`grupos_de_ocupacao` e `termo_de_ocupacao` usam a mesma regra `_aplicar_apelidos`).
- Testes: `test_dev_aponta_para_desenvolvimento_de_sistemas` (`grupos_de_ocupacao("sou dev em SP")` → `(("desenvolvimento",), ("sistemas",))`), `test_desenvolvedora_sozinha_aponta_para_desenvolvimento_de_sistemas`, `test_desenvolvedor_web_mantem_a_ocupacao_original`, e um teste no grafo (`tests/agentes/test_grafo.py`) em que o dublê da consulta recebe esses grupos.
- Commit: `fix: dev e desenvolvedora apontam para desenvolvimento de sistemas (#85)`.

### 3. Perguntar cargo e estado (depende do texto aprovado pela Amanda)
- Modificar: `src/agentes/domain/resposta.py` (`MSG_PERGUNTA_CARGO_E_UF`), `src/agentes/domain/modelos.py` (`Lembranca.pergunta_pendente: Literal["cargo", "uf", "cargo_uf"] | None = None`), `src/agentes/application/grafo.py` (orquestrador, roteamento e `_lembrar`), `src/agentes/adapters/api.py` (`_Lembranca`), `contratos/responder.v1.schema.json`.
- Testes: `test_salario_sem_cargo_pergunta_sem_redator_e_sem_dados_da_rais`, `test_pergunta_pendente_vai_para_a_lembranca_sem_salario`, `test_resposta_ao_que_foi_perguntado_continua_a_conversa` ("analista de sistemas em SP" depois da pergunta), `test_schema_aceita_lembranca_com_e_sem_pergunta_pendente`, `test_schema_recusa_pergunta_pendente_desconhecida`.
- Commit: `feat: pergunta cargo e estado quando faltam (#85)`.

### 4. Docs e PR
- README e `docs/multiagentes.md` (o que o Orquestrador faz quando falta cargo).
- Abrir issue de acompanhamento no `artemishub_backend` para guardar e devolver `lembranca.pergunta_pendente`.
- PR para `staging` com `Closes #85`, descrição do que não foi testado, e, como muda o comportamento visível, a avaliação no golden set quando o agents#63 estiver na base.
