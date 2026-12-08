# Plano de implementação: correções de afirmações e reprodutibilidade da EDA (Issue #101)

**Spec:** [`docs/superpowers/specs/2026-12-07-corrige-eda-rais-stem-design.md`](../specs/2026-12-07-corrige-eda-rais-stem-design.md)  
**Classificação:** S2 · Risco R2  
**Branch / Worktree:** `fix/101-corrige-eda-rais-stem` (base `origin/staging`)

## Tarefas (ordem de execução — TDD)

### Tarefa 1 — Testes (TDD: escrever antes da mudança de código)
Arquivo: `tests/test_eda_rais.py`
1. Atualizar e ampliar testes para `calcular_gap_salarial` (`src/eda_rais.py`):
   - `razao_paridade` calculada pela mediana (`med_w / med_m`), e `razao_paridade_media` pela média (`media_w / media_m`);
   - base de referência `<= 0` retorna `None` para `gap_medio_pct`, `gap_mediano_pct`, `razao_paridade` e `razao_paridade_media` (em vez de `0.0` / `1.0`).
2. Testar que `gerar_relatorio_qualidade_rais_stem` não existe mais com scores fixos (ou foi substituída por indicadores objetivos em `calcular_metricas_dataframe["qualidade"]`: `total_vinculos`, `horas_contratuais_nulo_pct`, `raca_nao_identificado_pct`, `small_cells_pct`, `outliers_pct`).
3. Ampliar testes de `calcular_oaxaca_blinder` e `calcular_meta_r2` (`src/calcular_metricas_parquet.py`):
   - `calcular_oaxaca_blinder` inclui `cbo_familia` e levanta `ValueError` em vez de retornar `{"error": ...}` quando não há registros suficientes de `nivel == "superior"` ou de algum sexo;
   - `calcular_meta_r2` inclui `cbo_familia`, retorna ambos os cenários (`sem_atributos_protegidos` e `com_atributos_protegidos`) e levanta `ValueError` para amostra insuficiente (`< 10`);
   - `calcular_metricas_dataframe` inclui a seção `qualidade` calculada do DataFrame.
4. Rodar `pytest tests/test_eda_rais.py` e confirmar que os novos testes falham (fase Red do TDD).

### Tarefa 2 — Atualizar `src/eda_rais.py`
1. Remover `gerar_relatorio_qualidade_rais_stem()` com scores fixos e o print de `"Score Geral: 93.8%"` no `__main__`.
2. Ajustar `calcular_gap_salarial`:
   - `razao_paridade = round(med_w / med_m, 4)` se `med_m > 0` senão `None`;
   - `razao_paridade_media = round(media_w / media_m, 4)` se `media_m > 0` senão `None`;
   - `gap_medio_pct` e `gap_mediano_pct` retornam `None` quando a base de referência é `<= 0`;
   - atualizar docstring deixando explícito que a função faz supressão quando `n < min_amostra` por sexo (sem agregação regional).

### Tarefa 3 — Atualizar `src/calcular_metricas_parquet.py`
1. Em `calcular_oaxaca_blinder`:
   - incluir `cbo_familia` no `pd.get_dummies(["stem_area", "cbo_familia", "uf"], drop_first=True, dtype=float)`;
   - remover `try/except` que devolvia `{"error": ...}` — propagar `ImportError` e levantar `ValueError` para entrada insuficiente;
   - revisar `nota_interpretacao` removendo linguagem causal (`"compatível com discriminação"`).
2. Em `calcular_meta_r2`:
   - incluir `cbo_familia` nas features categóricas;
   - rodar OLS + `HistGradientBoostingRegressor` (`test_size=0.25`, `random_state=42`) em dois cenários sobre o mesmo split:
     - `sem_atributos_protegidos`: `["nivel", "stem_area", "cbo_familia", "uf", "escolaridade"]` + numéricas;
     - `com_atributos_protegidos`: adicionando `["sexo", "raca_cor"]`;
   - propagar exceções em vez de retornar `{"error": ...}`.
3. Em `calcular_metricas_dataframe`:
   - adicionar bloco `res["qualidade"]` com indicadores objetivos calculados direto do DataFrame (`total_vinculos`, `horas_contratuais_nulo_n`, `horas_contratuais_nulo_pct`, `raca_nao_identificado_n`, `raca_nao_identificado_pct`, `outliers_pct`, `small_cells_cbo_uf_sexo_pct`).
4. Rodar `pytest tests/test_eda_rais.py` e confirmar tudo verde (fase Green do TDD).

### Tarefa 4 — Regerar `reports/reports_eda_real.json` com o `.parquet` real
1. Executar `processar_parquet` sobre o `.parquet` real da RAIS STEM 2025 e salvar em `reports/reports_eda_real.json`.
2. Inspecionar os novos valores (especialmente Oaxaca com `cbo_familia`, $R^2$ com/sem atributos protegidos, `qualidade`, `raca_cor == nao_identificado` e mulheres negras) e validar com a responsável antes de atualizar os relatórios.

### Tarefa 5 — Alinhar `notebooks/01_analise_exploratoria_rais_stem.ipynb`
1. Remover o bloco `else:` de geração de dados sintéticos e levantar `FileNotFoundError` com instrução clara quando o `.parquet` não existir.
2. Substituir `ci=None` por `errorbar=None` nas chamadas de `sns.barplot`.
3. Importar e chamar `calcular_oaxaca_blinder` e `calcular_meta_r2` de `src.calcular_metricas_parquet` em vez de duplicar código com `GradientBoostingRegressor` / `test_size=0.2`.
4. Revisar textos markdown do notebook para remover `"discriminação pura"` e alinhar com os novos resultados.

### Tarefa 6 — Atualizar os dois relatórios em `docs/`
Arquivos:
- `docs/relatorio_analise_exploratoria_rais_stem.md`
- `docs/relatorio_qualidade_dados_rais_stem.md`

1. Puxar todos os números exclusivamente do `reports/reports_eda_real.json` recém-gerado (corrigindo `nao_identificado`, mulheres negras, convenção única de sinal do gap e metas de $R^2$).
2. Remover scores subjetivos (`96,4%`, `93,8%` etc.) e o veredito `"Apto para Produção"`, substituindo pelos indicadores objetivos calculados.
3. Reescrever k-anonimato / agregação regional como **recomendação** para o RF-08 (indicando que hoje só existe supressão por sexo `n < 10` em `calcular_gap_salarial`).
4. Remover linguagem causal sem análise (`"compatível com discriminação"`, `"adicionais de periculosidade"`) e trocar `"homologados/oficiais"` por `"propostos/recomendados"`.

### Tarefa 7 — Verificação final e revisão
1. Rodar `ruff check .` e `pytest` completos na worktree.
2. Conferir `git status` e `git diff` contra `codigo-limpo.md` e contra todos os critérios de aceite da Issue #101.
3. Preparar commit(s) em Conventional Commits e PR para `staging` com `Closes #101`.
