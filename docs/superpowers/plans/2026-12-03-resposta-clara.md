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
