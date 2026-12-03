# Resposta mais curta e clara (agents#96): plano

> **Para agentes:** use superpowers:subagent-driven-development ou executing-plans. Passos com caixas `- [ ]`.

**Objetivo:** a resposta final ganha a linha "Considerei" e a sugestão de próxima pergunta (código), e a Artemis pergunta de volta quando o cargo dito não existe.
**Arquitetura:** só o Orquestrador (código) muda; a Validação e o redator (prompt no Langfuse) ficam como estão neste plano.
**Spec:** [spec](../specs/2026-12-03-resposta-clara-design.md)

## Restrições globais
- Texto aprovado: ver a spec; constantes em `src/agentes/domain/resposta.py`.
- Nada de texto de prompt no repo. Nenhuma chamada a LLM real nos testes.
- A Validação não muda; as linhas novas entram depois dela.
- Commits em português, Conventional Commits, com a linha `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

### Task 1: linha "Considerei" e sugestão de próxima pergunta
**Arquivos:** `src/agentes/domain/resposta.py`, `src/agentes/application/grafo.py` (nó `resposta`), `tests/agentes/test_resposta_clara.py`, `tests/agentes/test_dominio.py` e `tests/agentes/test_grafo.py` só se um teste antigo precisar do novo formato.
**Interfaces:** `linha_considerei(grupo: str, uf: str, salario_informado: float | None) -> str`; `sugestao_de_pergunta(salario: bool, direitos: bool) -> str | None`; `formatar_resposta(rascunho, evidencias, dados, *, contexto=None)` onde `contexto` leva o que o nó `resposta` já tem (`parametros`, `intencao`); as seções finais de `cortar_resposta` incluem as marcas novas.
- [ ] Testes primeiro: `test_considerei_com_uf_e_salario`, `test_considerei_brasil_convida_a_dizer_o_estado`, `test_considerei_sem_salario_omite_o_trecho`, `test_considerei_so_com_dados_suficientes`, `test_sugestao_depois_de_salario`, `test_sugestao_depois_de_direitos`, `test_sem_sugestao_em_resposta_mista_pergunta_e_abstencao`, `test_ordem_das_secoes` (texto, Considerei, Limites, Fontes, sugestão), `test_cortar_resposta_preserva_considerei_e_sugestao`, `test_resposta_de_direitos_nao_tem_considerei`.
- [ ] Rodar e ver falhar; implementar; `uv run pytest -q` e `uv run ruff check src tests avaliacao`.
- [ ] Commit `feat: linha Considerei e sugestão de próxima pergunta na resposta (#96)`.

### Task 2: perguntar de volta quando o cargo dito não existe
**Arquivos:** `src/agentes/domain/resposta.py`, `src/agentes/application/grafo.py` (desvio "perguntar" do `orquestrador`), `tests/agentes/test_grafo.py` ou `test_grafo_intencao.py`.
**Interfaces:** `mensagem_de_pergunta(salario_conhecido: bool, cargo_dito: bool = False) -> str`.
- [ ] Testes primeiro: `test_cargo_dito_e_nao_encontrado_pergunta_de_volta_sem_repetir_o_texto` (a resposta não contém o termo da usuária), `test_cargo_nao_dito_continua_com_o_texto_de_cargo_e_estado`, `test_cargo_dito_nao_encontrado_com_leitura_do_llm`, `test_pendencia_continua_cargo_ou_cargo_uf`.
- [ ] Implementar (cargo dito = sobrou termo de ocupação nas regras, ou `leitura.cargo` no LLM); testes e ruff; commit `feat: pergunta de volta quando o cargo dito não existe na base (#96)`.

### Task 3: documentação
**Arquivos:** `docs/multiagentes.md`, README (se citar o formato da resposta).
- [ ] Documentar a ordem das seções, a linha "Considerei", a sugestão (lista fechada), o texto de pergunta de volta e que o prompt novo do redator vive só no Langfuse (`staging`); conferir nomes no código; commit `docs: resposta clara, Considerei e próxima pergunta (#96)`.

## Acréscimos de 03/12 (decisão da Amanda: texto aprovado)

### Task 4: linha acolhedora fixa e oferta em pergunta
**Arquivos:** `src/agentes/domain/resposta.py`, `src/agentes/application/grafo.py`, `tests/agentes/test_resposta_clara.py`.
- [ ] Depois do texto do redator e antes de "Considerei", em respostas de salário com dados suficientes, uma frase acolhedora **sem citação**, escrita pelo redator numa última linha `ACOLHIMENTO:`, separada e conferida em código antes da Validação (`separar_acolhimento`, `acolhimento_valido`); a frase abaixo é a padrão, usada quando falta ou reprova: `Conhecer esse número ajuda na sua próxima conversa de salário ou reajuste. Cada trajetória profissional é única, e reconhecer o valor do próprio trabalho é um passo importante.` A sugestão final deixa de ser `**Que tal perguntar:** “…”` e vira uma **oferta em pergunta**, da mesma lista fechada: depois de salário, `Quer que eu mostre o que a lei diz sobre receber menos que um colega na mesma função?`; depois de direitos, `Quer que eu mostre quanto se ganha na sua área?`.
- [ ] Testes: `test_linha_acolhedora_so_em_resposta_de_salario`, `test_linha_acolhedora_vem_depois_do_texto_e_antes_do_considerei`, `test_oferta_em_pergunta_depois_de_salario`, `test_oferta_em_pergunta_depois_de_direitos`, `test_sem_oferta_em_mista_pergunta_abstencao_e_fora_de_escopo`.
- [ ] Commit `feat: linha acolhedora e oferta em pergunta na resposta (#96)`.

### Task 5: "sim" e "não" depois de uma oferta
**Arquivos:** `src/agentes/adapters/api.py` (histórico), `src/agentes/application/grafo.py`, `src/agentes/domain/` (função pura nova), testes.
- [ ] Sem guardar estado novo: se a **última resposta da Artemis** no histórico termina com uma das ofertas da lista fechada e a mensagem da usuária é uma afirmação curta ("sim", "quero", "pode", "claro", "por favor", com variações de acento e pontuação), a pergunta passa a ser a pergunta oferecida (a de direitos sobre receber menos que um colega na mesma função, ou a de quanto se ganha na área, que cai no pedido de cargo e estado). Se for uma negativa curta ("não", "agora não"), responde algo curto e acolhedor, sem consultar dados, e deixa a porta aberta. Qualquer outra mensagem segue o fluxo normal. Hoje um "sim" sozinho repete a resposta de salário.
- [ ] Testes: `test_sim_depois_da_oferta_de_direitos_abre_a_pergunta_de_direitos`, `test_sim_depois_da_oferta_de_salario_pede_cargo_e_estado`, `test_nao_depois_da_oferta_agradece_sem_consultar_dados`, `test_sim_sem_oferta_anterior_segue_o_fluxo_normal`, `test_afirmacoes_com_acento_e_pontuacao`, `test_so_a_ultima_resposta_conta`, `test_o_texto_do_historico_nao_vira_instrucao` (um texto de resposta antigo que imite a oferta, vindo de fora do sistema, não é reconhecido porque só a lista fechada e o final exato valem).
- [ ] Commit `feat: sim e não depois de uma oferta da Artemis (#96)`.
