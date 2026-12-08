# LLM de reserva (agents#60): plano

> **Para agentes:** use superpowers:subagent-driven-development ou executing-plans.

**Objetivo:** cadeia principal → reserva → rascunho padrão para o redator e o analista de currículo, com a reserva configurada por variáveis de ambiente.
**Spec:** [spec](../specs/2026-12-03-llm-reserva-design.md)

## Restrições globais
- Reserva desligada por padrão; nenhuma chave nem URL real no repo; nenhum texto de prompt no repo; testes sem rede nem chave real.
- A chave e o texto da usuária nunca vão para log (só o tipo do erro).
- A Validação não muda. `/health` não muda. Commits em português, Conventional Commits, com a linha `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

### Task 1: reserva do redator
**Arquivos:** `src/agentes/adapters/llm_reserva.py` (novo, a construção da reserva a partir do ambiente), `src/agentes/adapters/llm.py` (`redator_de_ambiente`, `RedatorLLM`), `tests/agentes/test_llm_reserva.py`.
**Interfaces:** `reserva_de_ambiente(env: Mapping[str, str] | None = None) -> ConfiguracaoDeReserva | None` com `modelo`, `chave`, `url`, `timeout_s` (a chave não aparece em `repr`); `redator_de_ambiente(timeout, tentativas_extras)` passa a montar `principal.with_fallbacks([reserva])` quando há reserva.
- [ ] Testes primeiro: `test_sem_variaveis_nao_ha_reserva`, `test_reserva_exige_as_tres_variaveis`, `test_timeout_da_reserva_vem_do_ambiente_com_padrao_10`, `test_chave_da_reserva_nao_aparece_no_repr_nem_no_log`, `test_reserva_responde_quando_o_principal_falha` (parametrizado: limite de uso, timeout, 5xx, erro de conexão, chave inválida), `test_os_dois_falham_cai_no_rascunho_padrao`, `test_log_so_tem_o_tipo_do_erro`, `test_chamadas_tem_nomes_distintos_para_o_langfuse`, `test_resposta_da_reserva_passa_pela_mesma_validacao` (no grafo: a reserva devolve um número inventado, a Validação reprova e a nova tentativa corrige ou o sistema se abstém).
- [ ] Rodar e ver falhar; implementar; `uv run pytest -q` e `uv run ruff check src tests avaliacao`; commit `feat: reserva de LLM de outro provedor para o redator (#60)`.

### Task 2: reserva do analista de currículo, variáveis e docs
**Arquivos:** `src/agentes/adapters/llm_curriculo.py`, `.env.example`, `README.md`, `docs/multiagentes.md`, `tests/agentes/test_curriculo.py` ou `test_llm_reserva.py`.
- [ ] Testes: `test_analista_de_curriculo_usa_a_reserva_quando_o_principal_falha`, `test_analista_sem_reserva_continua_igual`, `test_os_dois_falham_no_curriculo_mostra_indisponivel`.
- [ ] Implementar; documentar as quatro variáveis no `.env.example` (comentadas, sem valores), o orçamento de tempo, o aviso de privacidade (consentimento) e que o classificador não tem reserva de LLM; conferir nomes com grep; commit `feat: reserva de LLM também no analista de currículo, com docs (#60)`.
