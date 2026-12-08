# 📊 Relatório de Qualidade dos Dados: RAIS STEM 2025
**Tasks:** `[S3][agents] Análise exploratória da RAIS (STEM) #3` e `#101`  
**Repositório:** [`artemishub_agents`](https://github.com/ArtemisHubApp/artemishub_agents)  
**Objeto de Avaliação:** `data/processed/rais_stem_2025_brasil.parquet` (gerado por `src/rais_dataset.py` e `src/rais_brasil.py`, PR #19)  
**Fonte Única dos Números:** [`reports/reports_eda_real.json`](../reports/reports_eda_real.json) (gerado por `src/calcular_metricas_parquet.py`)  
**Framework de Referência:** DAMA-DMBOK / ISO/IEC 25012 (análise qualitativa acompanhada de indicadores objetivos calculados)  
**Atualização:** Dezembro de 2026  

---

## 1. Sumário Executivo

Este relatório documenta indicadores objetivos de qualidade e pontos de atenção do dataset de **2.478.804 vínculos formais do setor privado em STEM**, processado pelo pipeline da RAIS 2025 (PR #19 / Issue #2).

O dataset alimenta diretamente:
- O **Modelo de Estimativa de Faixa Salarial** (Issue #4);
- A **Avaliação de Equidade do Modelo** (Issue #5);
- O **Agente Salarial: Consulta, Comparação e Desigualdade** (Issue #11 / RF-06 / RF-07 / RF-08).

### Indicadores Objetivos Calculados do `.parquet` (`reports/reports_eda_real.json`)

| Indicador | Valor Calculado | Observação |
|---|:---:|---|
| **Total de vínculos formais** | **2.478.804** | Setor privado em 65 famílias CBO STEM |
| **`horas_contratuais` nulo (`NaN`)** | **117.428 (4,74%)** | Códigos inválidos / não informados convertidos em `NaN` |
| **`raca_cor == "nao_identificado"`** | **35.234 (1,42%)** | Preservado como categoria explícita |
| **Mulheres negras (pretas + pardas)** | **171.449 (6,92%)** | Pretas: 27.515 (1,11%) · Pardas: 143.934 (5,81%) |
| **Outliers superiores ($> Q_3 + 1,5 \times IQR$)** | **146.205 (5,90%)** | Limite superior IQR: R$ 20.691,15 (máx.: R$ 226.336,62) |
| **Small cells (`cbo_familia × uf × sexo`, $n < 10$)** | **704 / 3.161 (22,27%)** | Exige atenção de privacidade (LGPD) no RF-08 |

*(Nota: optou-se por não atribuir scores percentuais subjetivos nem veredito automático de aprovação por dimensão; apenas métricas calculadas diretamente sobre o `.parquet` são reportadas.)*

---

## 2. Diagnóstico por Dimensão ISO/IEC 25012

### 2.1. Completude (Completeness)
- **Campos preenchidos após o pipeline do PR #19:** `uf`, `cbo_familia`, `stem_area`, `nivel`, `sexo`, `remuneracao_media` e `remuneracao_media_sm`.
- **Campos com ausências ou categoria não identificada (calculados no JSON):**
  - `horas_contratuais`: **117.428 registros nulos (4,74%)** (códigos inválidos / não informados convertidos em `NaN`).
  - `raca_cor`: **35.234 registros como `nao_identificado` (1,42%)**.
- **Ação Recomendada:** Na modelagem da Issue #4, imputar `horas_contratuais` pela mediana da respectiva família CBO e manter `nao_identificado` como categoria analítica explícita.

### 2.2. Consistência (Consistency)
- **Setor Público Excluído:** Servidores estatutários e contratos públicos temporários foram removidos no pipeline do PR #19 para evitar misturar carreiras públicas com o mercado privado.
- **Limpeza de Registros Inválidos:** O pipeline da issue #2 filtrou vínculos com remuneração abaixo do piso de 0,3 salário mínimo (R$ 455,40 em 2025) e tratou inversões entre valores em reais e salários mínimos.

### 2.3. Acurácia (Accuracy)
- **Fonte Administrativa:** Dados declarados pelas empresas via eSocial/RAIS. A remuneração média inclui 13º proporcional e parcelas variáveis declaradas em folha, mas não captura benefícios indiretos (PLR fora da folha, stock options, vale-alimentação).
- **Cauda Longa / Outliers:** Existem **146.205 vínculos (5,90%)** acima de $Q_3 + 1,5 \times IQR$ (R$ 20.691,15), sendo 11.995 acima de R$ 50.000,00 e 966 acima de R$ 100.000,00. Recomenda-se modelar na escala logarítmica ($\ln(\text{remuneracao\_media})$) para estabilizar a variância sem descartar salários altos legítimos.

### 2.4. Unicidade (Uniqueness)
- Cada linha representa um **vínculo empregatício** (não um indivíduo único). Profissionais com mais de um vínculo simultâneo ou trocas de emprego no ano podem aparecer mais de uma vez; o pipeline preserva colunas como `tipo_contrato` e `ativo_31_12` para análise.

### 2.5. Atualidade e Tempestividade (Timeliness)
- A RAIS 2025 (publicada pelo MTE em maio de 2026) possui defasagem natural de meses em relação ao mercado corrente.
- **Recomendação:** Avaliar atualização monetária (ex.: INPC-IBGE) ou complemento com séries mais frequentes (ex.: Novo CAGED) em ciclos futuros.

### 2.6. Validade, Ética e Privacidade (LGPD)
- **Desidentificação na origem:** Os microdados processados não contêm CPF, PIS, nome do trabalhador nem razão social do empregador.
- **Small-Cell Bias & Risco de Reidentificação:** No cruzamento `(cbo_familia × uf × sexo)`, **704 de 3.161 combinações (22,27%)** têm $n < 10$.
- **Estado atual vs. Recomendação para o RF-08:**
  - **O que o código faz hoje:** `calcular_gap_salarial` (`src/eda_rais.py`) apenas **suprime** o cálculo (`status = "amostra_insuficiente"`) quando há menos de 10 registros em qualquer um dos sexos.
  - **Recomendação pendente de implementação no RF-08:** aplicar regra de $k$-anonimato ($k \ge 10$) com **agregação regional automática** (macrorregião) quando uma combinação `(cbo_familia × uf × sexo)` tiver $n < 10$.

---

## 3. Matriz de Recomendações para as Próximas Tasks

| Task Futura | Risco / Ponto de Atenção | Ação Recomendada na EDA |
|---|---|---|
| **Issue #4 (Modelo de Faixa Salarial)** | Assimetria da remuneração (5,90% acima do limite IQR) | Modelar $\ln(\text{remuneracao\_media})$ e predizer intervalos [P20, P80]. |
| **Issue #4 (Meta de $R^2$)** | Definir meta realista sem atributos protegidos | Propor piso mínimo **$R^2 \ge 0,55$** e faixa alvo **$R^2 \in [0,55; 0,65]$** (baseline linear $\ge 0,50$), com base no experimento sem `sexo`/`raca_cor` ($R^2_{\text{OLS}} = 0,5069$, $R^2_{\text{HGB}} = 0,5988$). |
| **Issue #5 (Equidade)** | Sub-representação de mulheres negras (6,92% da base: 1,11% pretas e 5,81% pardas) | Monitorar métricas de equidade por grupo (ex.: $\Delta \text{MAPE} \le 5$ p.p.). |
| **Issue #11 (Agente Salarial / RF-08)** | 22,27% de combinações `(CBO × UF × sexo)` com $n < 10$; 4,74% de `horas_contratuais` nulos | Implementar supressão com agregação regional ($k \ge 10$), normalizar salário-hora quando aplicável e exibir razões de paridade pela mediana. |
