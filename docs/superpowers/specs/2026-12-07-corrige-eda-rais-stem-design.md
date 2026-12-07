# Correções de afirmações e reprodutibilidade da EDA da RAIS STEM: design

Issue: [agents#101](https://github.com/ArtemisHubApp/artemishub_agents/issues/101) (acompanhamento do PR #28 / issue #3). Tamanho **S2**, risco **R2** (insumo quantitativo para o RF-08 e para a meta de $R^2$ do modelo salarial).

## Por que

A revisão final do PR #28 apontou divergências entre o que os relatórios afirmam e o que o código efetivamente calcula ou garante (scores de qualidade fixos no código, afirmação de agregação regional ainda não implementada, fallback silencioso com dados sintéticos no notebook, experimento de $R^2$ sem `cbo_familia` e com atributos protegidos, modelos diferentes entre notebook e script, exceções engolidas e números divergentes entre relatórios).

## Decisões

1. **Indicadores de qualidade objetivos (`D1: A`)**
   - Remover os scores percentuais subjetivos (*hardcoded*) e o veredito `"Apto para Produção"` de `src/eda_rais.py` (`gerar_relatorio_qualidade_rais_stem` e `__main__`) e de `docs/relatorio_qualidade_dados_rais_stem.md`.
   - Calcular indicadores objetivos diretamente a partir do `.parquet` dentro de `calcular_metricas_dataframe` (total de vínculos, `%` de nulos em `horas_contratuais`, `%` de `nao_identificado` em `raca_cor`, `%` de células com `n < 10` em `cbo_familia x uf x sexo`, outliers acima de $Q_3 + 1,5 \cdot IQR$) e gravar em `reports/reports_eda_real.json`.

2. **K-anonimato e agregação regional (`D2: A`)**
   - Reescrever as passagens em `docs/relatorio_qualidade_dados_rais_stem.md` e `src/eda_rais.py` como **recomendação** para o RF-08, deixando explícito que hoje `calcular_gap_salarial` apenas suprime células quando `n < 10` por sexo (sem agregação regional implementada).

3. **Notebook sem fallback silencioso (`D3: A`)**
   - Em `notebooks/01_analise_exploratoria_rais_stem.ipynb`, remover a geração de dados sintéticos calibrados e falhar explicitamente com `FileNotFoundError` quando `data/processed/rais_stem_2025_brasil.parquet` não existir, indicando como obter o arquivo.
   - Trocar `ci=None` (obsoleto no Seaborn) por `errorbar=None` nos `sns.barplot`.

4. **Features de `calcular_meta_r2` e `calcular_oaxaca_blinder` (`D4: A`)**
   - Em `calcular_meta_r2` (`src/calcular_metricas_parquet.py`): incluir `cbo_familia` (com one-hot encoding para OLS e codificação adequada/one-hot para `HistGradientBoostingRegressor`) e executar **dois cenários** sobre o mesmo split (`test_size=0.25`, `random_state=42`):
     - **Sem atributos protegidos** (`nivel`, `stem_area`, `cbo_familia`, `uf`, `escolaridade`, `tempo_emprego_meses`, `idade`, `horas_contratuais`) — cenário de predição justa para fundamentar a meta de $R^2$;
     - **Com atributos protegidos** (adicionando `sexo` e `raca_cor`) — referência explicativa/diagnóstica.
   - Em `calcular_oaxaca_blinder`: incluir `cbo_familia` nas covariáveis do OLS para reduzir viés de variável omitida que inflava a parcela não explicada.
   - Propagar exceções (`ImportError`, `ValueError`, etc.) em vez de retornar `{"error": ...}`, garantindo que `processar_parquet` falhe explicitamente quando algo der errado.

5. **Notebook alinhado ao script (`D5: A`)**
   - Fazer `notebooks/01_analise_exploratoria_rais_stem.ipynb` importar e chamar diretamente `calcular_oaxaca_blinder` e `calcular_meta_r2` de `src.calcular_metricas_parquet`, eliminando a divergência entre `GradientBoostingRegressor` (`test_size=0.2`) e `HistGradientBoostingRegressor` (`test_size=0.25`).

6. **Consistência de `calcular_gap_salarial` (`D6: A`)**
   - Em `src/eda_rais.py`, alinhar `razao_paridade` para usar a **mediana** (`med_w / med_m`, igual aos relatórios e a `calcular_metricas_parquet.py`), expor `razao_paridade_media` separadamente e retornar `None` (em vez de `0.0` ou `1.0`) quando a remuneração de referência for `<= 0`.

7. **Unificação de números e linguagem nos relatórios**
   - Regerar `reports/reports_eda_real.json` a partir do `.parquet` real da RAIS STEM 2025 e atualizar `docs/relatorio_analise_exploratoria_rais_stem.md` e `docs/relatorio_qualidade_dados_rais_stem.md` usando exclusivamente os números desse JSON (alinhando `nao_identificado`, mulheres negras, convenção de sinal do gap e metas de $R^2$).
   - Remover linguagem causal sem análise empírica (`"compatível com discriminação"`, `"adicionais de periculosidade"`) e substituir `"homologados/oficiais"` por `"propostos/recomendados"` para limiares que ainda não passaram por aprovação formal.

## Critérios de aceite

- [ ] Nenhum score subjetivo ou afirmação de proteção de dados sem cálculo ou código correspondente.
- [ ] Notebook falha com `FileNotFoundError` sem o `.parquet` (não gera resultados sintéticos silenciosos) e usa `errorbar=None`.
- [ ] `calcular_meta_r2` inclui `cbo_familia` e reporta os cenários com e sem atributos protegidos; `calcular_oaxaca_blinder` inclui `cbo_familia`; ambos propagam exceções.
- [ ] Notebook chama as mesmas funções do módulo `src/calcular_metricas_parquet.py`.
- [ ] `calcular_gap_salarial` usa mediana em `razao_paridade` e retorna `None` para base `<= 0`.
- [ ] Todos os números dos dois relatórios vêm do mesmo `reports/reports_eda_real.json` regerado.
- [ ] Testes unitários (TDD) atualizados e passando, junto com `ruff check`.

## Fora do escopo

- Alterar o pipeline de extração da RAIS (`src/rais_dataset.py`, `src/rais_brasil.py`).
- Implementar agregação regional automática no RF-08 (fica registrada como recomendação).
- Mudar a conclusão geral da EDA além do que os novos cálculos (com `cbo_familia` e sem atributos protegidos) produzirem.
