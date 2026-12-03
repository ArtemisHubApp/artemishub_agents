# Abreviações e pergunta de cargo e UF (#85): plano

Issue: [agents#85](https://github.com/ArtemisHubApp/artemishub_agents/issues/85). Tamanho S1, risco R2 (comportamento da IA visível à usuária). Só regras, sem LLM; é a parte segura para a demonstração de 04/12 e a base do #86 (spec: `2026-12-03-classificador-de-intencao-design.md`, na branch `feat/86-classificador-de-intencao`).

## Critérios de aceite

1. "sou dev e ganho 5000, eh justo?" acha a ocupação de desenvolvimento de sistemas; "eh" e outras abreviações de conversa não entram no termo da ocupação.
2. "dev", "devs" e, quando é a única palavra de ocupação, "desenvolvedor/desenvolvedora" apontam para desenvolvimento de sistemas (hoje caem em "Desenvolvedor de multimídia"). "desenvolvedor web" continua achando "Desenvolvedor web".
3. Pergunta de salário sem cargo reconhecido (e sem ocupação na lembrança) **pergunta o cargo e o estado**: resposta fixa em código, sem LLM de redação, sem dado da RAIS, sem fonte, `aprovada` verdadeiro.
4. A lembrança guarda o que foi perguntado (`pergunta_pendente`) e o salário informado (`salario_informado`, decisão da Amanda em 03/12: sem isso a Artemis pergunta a toda hora), para entender a resposta seguinte ("analista de sistemas em SP"). Contrato: dois campos opcionais em `lembranca` no schema `responder.v1`. **Atenção:** o `_Lembranca` do backend usa `extra="forbid"` na resposta dos agents, então chave nova quebra o backend atual. Por isso a API só emite `pergunta_pendente` e `salario_informado` na resposta quando a variável `ARTEMIS_LEMBRANCA_ESTENDIDA` está ligada (padrão: desligada, lida em `montar_app`); o pedido já aceita os campos sempre. O valor lembrado só é usado pelo código; um salário na pergunta atual substitui o lembrado; nunca aparece nos `passos`, no log nem em prompt de classificador.
5. Docs atualizadas (README, `docs/multiagentes.md`); sem mudança de arquitetura, então sem ADR.

## Tarefas (teste antes do código)

### Task 1: Abreviações fora do termo da ocupação
- Testar: `tests/agentes/test_intencao.py`. Modificar: `src/agentes/domain/intencao.py` (`_PALAVRAS_DA_PERGUNTA`).
- Testes: `test_abreviacoes_de_conversa_nao_entram_no_termo` (parametrizado com `eh`, `vc`, `pq`, `tbm`, `qto`, `ta`) e `test_sou_dev_e_ganho_5000_eh_justo_e_pergunta_de_salario`.
- Commit: `fix: abreviações de conversa não entram na ocupação (#85)`.

### Task 2: Apelidos de ocupação
- Modificar: `src/agentes/domain/intencao.py` (`grupos_de_ocupacao` e `termo_de_ocupacao` usam a mesma regra `_aplicar_apelidos`).
- Testes: `test_dev_aponta_para_desenvolvimento_de_sistemas` (`grupos_de_ocupacao("sou dev em SP")` → `(("desenvolvimento",), ("sistemas",))`), `test_desenvolvedora_sozinha_aponta_para_desenvolvimento_de_sistemas`, `test_desenvolvedor_web_mantem_a_ocupacao_original`, e um teste no grafo (`tests/agentes/test_grafo.py`) em que o dublê da consulta recebe esses grupos.
- Commit: `fix: dev e desenvolvedora apontam para desenvolvimento de sistemas (#85)`.

### Task 3: Perguntar cargo e estado (depende do texto aprovado pela Amanda)
- Modificar: `src/agentes/domain/resposta.py` (`mensagem_de_pergunta(salario_conhecido: bool) -> str`: "Para te ajudar com o salário, me conta: qual é o seu cargo e em que estado você trabalha?", mais " Se quiser, diga também quanto você ganha hoje." só quando o salário ainda não é conhecido; texto aprovado pela Amanda em 03/12), `src/agentes/domain/modelos.py` (`Lembranca.pergunta_pendente: Literal["cargo", "uf", "cargo_uf"] | None = None` e `Lembranca.salario_informado: float | None = None`; a docstring deixa de dizer que o salário nunca é guardado e passa a registrar a decisão de 03/12 e que o valor só é usado em código), `src/agentes/application/grafo.py` (orquestrador, roteamento e `_lembrar`), `src/agentes/adapters/api.py` (`_Lembranca`), `contratos/responder.v1.schema.json`.
- Testes: `test_salario_sem_cargo_pergunta_sem_redator_e_sem_dados_da_rais`, `test_pergunta_pendente_vai_para_a_lembranca`, `test_salario_informado_vai_para_a_lembranca_e_e_reusado_na_proxima_pergunta`, `test_salario_novo_na_pergunta_substitui_o_lembrado`, `test_pergunta_de_cargo_nao_pede_o_salario_ja_lembrado`, `test_passos_e_log_nao_mostram_o_valor_do_salario`, `test_resposta_ao_que_foi_perguntado_continua_a_conversa` ("analista de sistemas em SP" depois da pergunta), `test_resposta_sem_a_variavel_nao_traz_os_campos_novos_na_lembranca`, `test_resposta_com_a_variavel_traz_os_campos_novos`, `test_pedido_com_lembranca_antiga_sem_os_campos_novos_continua_valido`, `test_dev_chega_na_consulta_como_desenvolvimento_de_sistemas` (grafo; o dublê da consulta recebe os grupos `(("desenvolvimento",), ("sistemas",))` para "sou dev e ganho 5000, eh justo?"), `test_schema_aceita_lembranca_com_e_sem_pergunta_pendente`, `test_schema_recusa_pergunta_pendente_desconhecida`.
- Commit: `feat: pergunta cargo e estado quando faltam (#85)`.

### Task 4: Docs e PR
- README e `docs/multiagentes.md` (o que o Orquestrador faz quando falta cargo; a lembrança agora guarda o salário informado). Só falta cargo ou UF: sem UF a pergunta segue com Brasil, como hoje.
- No `artemishub_docs`: `docs/arquitetura/backend.md` (linha "a lembrança não guarda sexo, raça nem salário" passa a "não guarda sexo nem raça; guarda o salário que ela informou, até a conversa ser apagada") e `docs/arquitetura/multiagentes.md`, em PR separado.
- A variável `ARTEMIS_LEMBRANCA_ESTENDIDA` entra no README e no `.env.example` (padrão desligada; só ligar depois que o backend aceitar os campos).
- Abrir issue de acompanhamento no `artemishub_backend` para guardar e devolver `lembranca.pergunta_pendente` e `lembranca.salario_informado` (jsonb por conversa, apagado com ela).
- PR para `staging` com `Closes #85`, descrição do que não foi testado, e, como muda o comportamento visível, a avaliação no golden set quando o agents#63 estiver na base.
