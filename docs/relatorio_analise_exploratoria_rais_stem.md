# 📑 Relatório Técnico: Análise Exploratória da RAIS STEM 2025
**Tasks:** `[S3][agents] Análise exploratória da RAIS (STEM) #3` e `#101`  
**Repositório:** [`artemishub_agents`](https://github.com/ArtemisHubApp/artemishub_agents)  
**Dataset Base:** `data/processed/rais_stem_2025_brasil.parquet` (gerado por @anajbsouza no PR #19 / issue #2)  
**Fonte Única dos Números:** [`reports/reports_eda_real.json`](../reports/reports_eda_real.json) (gerado por `src/calcular_metricas_parquet.py`)  
**Responsável:** Eduarda (@eduardaoliveirazorg-jpg) — Ciência de Dados  
**Atualização:** Dezembro de 2026  

---

## 1. Contexto e Enquadramento

No PR #19, o pipeline de processamento da RAIS 2025 (`src/rais_dataset.py` e `src/rais_brasil.py`) consolidou um dataset com **2.478.804 vínculos formais em ocupações STEM do setor privado no Brasil**.

Este relatório documenta a análise exploratória da base (issue #3, revisada na issue #101), com todos os números extraídos diretamente de `reports/reports_eda_real.json`:
- Distribuição salarial por ocupação, UF, sexo e raça/cor;
- Diferença salarial por sexo em ocupações STEM (insumo quantitativo do **RF-08** e **Issue #11**);
- Diagnóstico de outliers, dados faltantes e grupos com poucos registros (*small-cell bias* / LGPD);
- Proposição e fundamentação da meta de $R^2$ para o modelo de estimativa de faixa salarial (**Issue #4** e **PDR Seção 10.1**).

---

## 2. Metodologia e Escopo do Dataset

O dataset foi extraído dos microdados públicos da RAIS Vínculos 2025 (MTE/PDET, arquivos de maio/2026) sob as definições do PR #19:

| Parâmetro | Definição no PR #19 |
|---|---|
| **Volume Total** | **2.478.804 vínculos formais** (após filtros de consistência) |
| **Taxonomia STEM** | **65 famílias da CBO 2002** catalogadas em `config/stem_cbo.csv` |
| **Níveis Hierárquicos** | 3 níveis: `gestao` (3 famílias), `superior` (27 famílias), `tecnico` (35 famílias) |
| **Áreas STEM** | 13 áreas: computação, engenharia, ciências exatas, ciências naturais, ciências agrárias, matemática/estatística, pesquisa, química, construção, eletroeletrônica, metalmecânica, mineração e desenho técnico |
| **Setor Abrangido** | **Exclusivamente Setor Privado** (CLT indeterminado/determinado, temporário, aprendiz, avulso, diretor). Servidores públicos estatutários foram excluídos por seguirem tabelas salariais fixadas em lei |
| **Variável-Alvo** | `remuneracao_media` (mensal em R$ nominais de 2025) e `remuneracao_media_sm` ($\ge 0,3$ SM) |

> **Convenção de sinal adotada em todo este relatório e no JSON:**  
> $$\text{Gap Mediano (\%)} = \frac{\text{Mediana}_{\text{homens}} - \text{Mediana}_{\text{mulheres}}}{\text{Mediana}_{\text{homens}}} \times 100$$  
> Valores **positivos** indicam mediana masculina maior; valores **negativos** indicam mediana feminina maior. A razão de paridade é $\text{Mediana}_{\text{mulheres}} / \text{Mediana}_{\text{homens}}$.

---

## 3. Distribuição Salarial por Ocupação, UF, Sexo e Raça/Cor

### 3.1. Distribuição Global e Comportamento Probabilístico
A remuneração média dos 2.478.804 vínculos STEM apresenta forte assimetria positiva à direita:
- **Média Aritmética Geral:** R$ 7.816,12 (puxada pelos salários do topo da cauda);
- **Mediana Geral (P50):** R$ 5.026,90;
- **Desvio Padrão:** R$ 8.338,12;
- **Intervalo Interquartil (IQR):** P25 = R$ 2.826,77 | P75 = R$ 9.972,52 (IQR = R$ 7.145,75);
- **Percentis de Cauda:** P10 = R$ 1.947,65 | P90 = R$ 16.608,13 | P99 = R$ 40.828,70;
- **Mínimo / Máximo:** R$ 455,40 / R$ 226.336,62;
- **Assimetria (Skewness):** 4,10 | **Curtose:** 34,87 (amostra de 150.000 vínculos, `seed=42`).

> [!IMPORTANT]
> **Recomendação para o Produto (Frontend & Issue #11):**  
> Como a média aritmética é fortemente influenciada pela cauda superior, recomenda-se priorizar a **mediana e o intervalo interquartil [P25, P75]** como métricas de referência nas interfaces e nos agentes.

---

### 3.2. Distribuição por Nível Ocupacional e Sexo

As mulheres representam **18,61%** (461.271) dos 2.478.804 vínculos STEM do setor privado, contra **81,39%** (2.017.533) de homens:

| Nível STEM | Total de Vínculos | % Mulheres | Mediana Homens (R$) | Mediana Mulheres (R$) | Gap Mediano (%) | Razão de Paridade ($W_F / W_M$) | Média Homens (R$) | Média Mulheres (R$) |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Gestão** | 142.435 (5,75%) | 26,65% | R$ 15.956,62 | R$ 13.968,56 | **12,46%** | **0,8754** | R$ 18.295,30 | R$ 16.259,39 |
| **Superior** | 991.382 (39,99%) | 22,88% | R$ 8.601,85 | R$ 7.115,28 | **17,28%** | **0,8272** | R$ 10.869,61 | R$ 9.161,60 |
| **Técnico** | 1.344.987 (54,26%) | 14,61% | R$ 3.646,79 | R$ 2.931,36 | **19,62%** | **0,8038** | R$ 4.969,58 | R$ 3.816,67 |
| **Total STEM** | **2.478.804** | **18,61%** | **R$ 5.092,99** | **R$ 4.738,40** | **6,96%** | **0,9304** | **R$ 7.895,52** | **R$ 7.468,81** |

#### Principais Constatações:
1. **Gap Agregado vs. Gap por Nível (Paradoxo de Simpson):** O gap mediano agregado (6,96%) é menor do que o gap dentro de cada nível porque a participação feminina é proporcionalmente maior nos níveis Superior (22,88%) e Gestão (26,65%) do que no Nível Técnico (14,61%). Dentro de cada nível, o gap mediano é de **12,46% na Gestão, 17,28% no Superior e 19,62% no Técnico**.
2. **Nível Técnico:** Concentra a menor participação feminina (**14,61%**) e o maior gap mediano relativo (**19,62%**), com forte presença masculina em áreas técnicas como eletroeletrônica e metalmecânica.
3. **Nível Superior:** Apresenta gap mediano de **17,28%** (razão de paridade de 0,8272).
4. **Nível Gestão:** Apresenta a maior diferença absoluta entre medianas ($\Delta \text{Mediana} = \text{R\$} 1.988,06/\text{mês}$ e $\Delta \text{Média} = \text{R\$} 2.035,91/\text{mês}$).

---

### 3.3. Distribuição Interseccional (Sexo $\times$ Raça/Cor)

Comparação da mediana salarial de cada grupo em relação a **Homem Branco** (R$ 6.053,33):

| Recorte Interseccional | Total Vínculos | % do Total | Mediana Salarial (R$) | Média Salarial (R$) | Razão vs. Homem Branco |
|---|:---:|:---:|:---:|:---:|:---:|
| **Homem Branco** | 1.096.377 | 44,23% | **R$ 6.053,33** | R$ 9.072,27 | **1,0000 (Referência)** |
| **Mulher Branca** | 275.088 | 11,10% | R$ 5.522,34 | R$ 8.394,20 | 0,9123 |
| **Homem Preto** | 135.793 | 5,48% | R$ 4.405,76 | R$ 6.418,99 | 0,7278 |
| **Homem Pardo** | 724.915 | 29,24% | R$ 4.154,29 | R$ 6.270,45 | 0,6863 |
| **Mulher Preta** | 27.515 | 1,11% | **R$ 3.984,68** | R$ 5.968,89 | **0,6583** |
| **Mulher Parda** | 143.934 | 5,81% | **R$ 3.713,61** | R$ 5.765,20 | **0,6135** |
| **Homem Indígena** | 4.324 | 0,17% | R$ 4.765,93 | R$ 7.646,96 | 0,7873 |
| **Mulher Indígena** | 786 | 0,03% | R$ 4.727,60 | R$ 7.606,89 | 0,7810 |
| **Homem Amarelo** | 26.488 | 1,07% | R$ 8.467,02 | R$ 11.531,56 | 1,3987 |
| **Mulher Amarela** | 8.350 | 0,34% | R$ 8.737,56 | R$ 11.429,53 | 1,4434 |
| **Homem — Não Identificado** | 29.636 | 1,20% | R$ 4.093,50 | R$ 7.664,47 | 0,6762 |
| **Mulher — Não Identificado** | 5.598 | 0,23% | R$ 4.220,66 | R$ 7.242,31 | 0,6972 |

> [!IMPORTANT]
> **Achado Empírico:** Mulheres negras (pretas e pardas somadas: 171.449 vínculos) representam **6,92% dos vínculos STEM** na base e apresentam mediana entre **61,35% e 65,83%** da mediana de homens brancos. Esse recorte reforça a importância de monitorar métricas de equidade (*Fairness*) na **Issue #5**.

---

### 3.4. Distribuição Geográfica por Unidade da Federação (Top 10 UFs por Volume)

| UF | Total Vínculos | % Mulheres | Mediana Homens (R$) | Mediana Mulheres (R$) | Gap Mediano (%) |
|:---:|:---:|:---:|:---:|:---:|:---:|
| **SP** | 948.454 | 19,93% | R$ 6.290,62 | R$ 6.011,02 | 4,44% |
| **MG** | 257.015 | 18,70% | R$ 4.806,59 | R$ 4.232,62 | 11,94% |
| **RJ** | 217.062 | 17,32% | R$ 5.966,38 | R$ 6.046,74 | -1,35% |
| **PR** | 151.692 | 17,82% | R$ 4.690,99 | R$ 4.105,74 | 12,48% |
| **SC** | 150.692 | 18,96% | R$ 4.900,68 | R$ 3.985,68 | 18,67% |
| **RS** | 144.789 | 18,55% | R$ 5.162,06 | R$ 4.324,80 | 16,22% |
| **BA** | 79.466 | 16,38% | R$ 3.835,60 | R$ 3.781,57 | 1,41% |
| **DF** | 67.059 | 18,40% | R$ 5.926,67 | R$ 6.488,89 | -9,49% |
| **PE** | 62.868 | 18,30% | R$ 3.736,12 | R$ 3.831,07 | -2,54% |
| **CE** | 55.174 | 17,11% | R$ 3.382,62 | R$ 3.212,10 | 5,04% |

---

## 4. Diferença Salarial por Sexo em Ocupações STEM (Insumo do RF-08)

O **Requisito Funcional RF-08** estabelece:
> *"O sistema deve permitir consultar diferenças salariais agregadas entre mulheres e homens em ocupações STEM, quando existirem dados comparáveis e suficientes, apresentando a fonte e as limitações da comparação."*

### 4.1. Decomposição de Oaxaca-Blinder (Nível Superior)

A decomposição de Oaxaca-Blinder separa a diferença salarial em escala logarítmica entre a **parcela explicada** pelas características observadas na RAIS e a **parcela não explicada** por essas variáveis:

$$\Delta \ln(\bar{W}) = \underbrace{\sum \hat{\beta}_H (\bar{X}_H - \bar{X}_M)}_{\text{Parcela Explicada (Dotações)}} + \underbrace{\sum \bar{X}_M (\hat{\beta}_H - \hat{\beta}_M) + (\hat{\alpha}_H - \hat{\alpha}_M)}_{\text{Parcela Não Explicada pelas Variáveis Observadas}}$$

Controlando simultaneamente por **família CBO (`cbo_familia`), área STEM (`stem_area`), UF (`uf`), idade, tempo de emprego na empresa (meses) e horas semanais contratuais** sobre amostra de `n = 60.000` vínculos de nível superior (`calcular_oaxaca_blinder` em `src/calcular_metricas_parquet.py`):

| Parâmetro Econométrico | Valor Calculado (Amostra Nível Superior, $n = 60.000$) |
|---|:---:|
| **Gap Salarial Total em Escala Log ($\Delta \ln W$)** | **0,1609** (equivalente a 17,45% bruto) |
| **Parcela Explicada por Dotações Observadas** | **41,62%** do gap total |
| **Parcela Não Explicada pelas Variáveis Observadas** | **58,38%** do gap total |
| **Gap Salarial Líquido Não Explicado** | **9,85%** |
| **$R^2$ Equação Homens / Mulheres** | **0,3144 / 0,3323** |

#### Limitações e Interpretação para o RF-08:
Mesmo controlando por família CBO, área STEM, UF, idade, tempo de empresa e jornada semanal, **58,38%** da diferença salarial em escala logarítmica no nível superior permanece não explicada pelas variáveis disponíveis na RAIS (equivalente a **9,85%** de diferença salarial líquida não explicada). Essa parcela **não deve ser interpretada como prova causal isolada**: ela engloba tanto fatores não observados na base (como experiência profissional prévia, especialização técnica, fluência em idiomas, porte da empresa e negociação) quanto eventuais diferenças de retorno no mercado.

---

### 4.2. Matriz Consolidada do RF-08 por Área STEM

| Área STEM | Total Vínculos | % Mulheres | Mediana Homens (R$) | Mediana Mulheres (R$) | Gap Mediano (%) | Razão Paridade | Status Amostral |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Computação** | 1.096.888 | 21,01% | R$ 6.211,27 | R$ 5.421,44 | **12,72%** | 0,8728 | $n \ge 10$ |
| **Eletroeletrônica** | 439.383 | 5,98% | R$ 3.511,53 | R$ 2.705,07 | **22,97%** | 0,7703 | $n \ge 10$ |
| **Engenharia** | 243.378 | 18,42% | R$ 10.674,35 | R$ 10.438,27 | **2,21%** | 0,9779 | $n \ge 10$ |
| **Metalmecânica** | 206.309 | 4,47% | R$ 4.370,46 | R$ 3.502,28 | **19,86%** | 0,8014 | $n \ge 10$ |
| **Construção** | 138.353 | 22,42% | R$ 3.263,37 | R$ 3.212,93 | **1,55%** | 0,9845 | $n \ge 10$ |
| **Desenho Técnico** | 88.289 | 28,33% | R$ 4.027,89 | R$ 2.899,19 | **28,02%** | 0,7198 | $n \ge 10$ |
| **Ciências Exatas** | 71.452 | 35,96% | R$ 4.089,58 | R$ 3.643,10 | **10,92%** | 0,8908 | $n \ge 10$ |
| **Química** | 67.517 | 39,05% | R$ 4.220,30 | R$ 3.390,61 | **19,66%** | 0,8034 | $n \ge 10$ |
| **Pesquisa** | 64.770 | 33,03% | R$ 14.800,00 | R$ 12.511,51 | **15,46%** | 0,8454 | $n \ge 10$ |
| **Ciências Agrárias** | 22.557 | 24,44% | R$ 11.046,19 | R$ 8.395,64 | **24,00%** | 0,7600 | $n \ge 10$ |
| **Matemática & Estatística** | 16.793 | 34,63% | R$ 9.000,00 | R$ 8.095,28 | **10,05%** | 0,8995 | $n \ge 10$ |
| **Mineração** | 12.266 | 18,07% | R$ 5.830,41 | R$ 4.407,45 | **24,41%** | 0,7559 | $n \ge 10$ |
| **Ciências Naturais** | 10.849 | 68,67% | R$ 5.257,08 | R$ 4.843,06 | **7,88%** | 0,9212 | $n \ge 10$ |

---

## 5. Diagnóstico de Outliers, Dados Faltantes e Grupos com Poucos Registros

### 5.1. Outliers
- **Corte por Intervalo Interquartil ($Q_3 + 1,5 \times IQR$):** R$ 20.691,15.
- **Vínculos Acima do Limite:** 146.205 (**5,90%** da base).
- **Faixas Extremas:** 11.995 vínculos recebem $> \text{R\$} 50.000,00$ e 966 vínculos recebem $> \text{R\$} 100.000,00$ (máximo observado: R$ 226.336,62).
- **Recomendação para Modelagem (Issue #4):** Manter os registros, treinando modelos na escala logarítmica ($\ln(\text{remuneracao\_media})$) ou avaliando *winsorization* no percentil 99 (R$ 40.828,70).

### 5.2. Dados Faltantes e Sanitarização
- `horas_contratuais`: **117.428 vínculos nulos (4,74%)** — recomenda-se imputar pela mediana da família CBO na modelagem.
- `raca_cor`: **35.234 vínculos como `nao_identificado` (1,42%)** — recomenda-se preservar como categoria analítica explícita.

### 5.3. Small-Cell Bias e Conformidade com a LGPD
- No cruzamento `(cbo_familia × UF × sexo)`, existem **3.161 combinações** com dados na base.
- **704 combinações (22,27%) possuem menos de 10 vínculos ($n < 10$)**.
- **Recomendação de privacidade ($k \ge 10$):** Para reduzir risco de reidentificação em recortes raros, recomenda-se que o RF-08 suprima células com $n < 10$ e agregue os dados na macrorregião geográfica correspondente. *(No código atual de `src/eda_rais.py::calcular_gap_salarial`, há apenas supressão simples quando `n < 10` por sexo; a agregação regional ainda não foi implementada.)*

---

## 6. Proposição e Fundamentação da Meta de $R^2$ (Issue #4 / PDR Seção 10.1)

No PDR (Seção 10.1 de `artemishub_docs`), a meta de $R^2$ para o modelo de estimativa de faixa salarial foi marcada como pendente de definição pela EDA.

### 6.1. Experimento Econométrico com os Microdados Reais
Executamos o ajuste comparativo na escala $\ln(\text{remuneracao\_media})$ via `calcular_meta_r2` (`src/calcular_metricas_parquet.py` e notebook), sobre amostra de `n = 80.000` vínculos (`test_size = 0,25`, `random_state = 42`), usando **one-hot encoding** para todas as categóricas e incluindo **`cbo_familia`**, em dois cenários sobre o mesmo split:

| Cenário | Features Categóricas | OLS (Baseline Linear) | HistGradientBoostingRegressor |
|---|---|:---:|:---:|
| **Sem atributos protegidos** *(cenário de produção)* | `nivel`, `stem_area`, `cbo_familia`, `uf`, `escolaridade` | **$R^2 = 0,5069$** | **$R^2 = 0,5988$** |
| **Com atributos protegidos** *(referência diagnóstica)* | `nivel`, `stem_area`, `cbo_familia`, `uf`, `escolaridade`, `sexo`, `raca_cor` | $R^2 = 0,5117$ | $R^2 = 0,6023$ |

*(Em ambos os cenários, as features numéricas são `tempo_emprego_meses`, `idade` e `horas_contratuais`. A remoção de `sexo` e `raca_cor` altera o $R^2$ do HistGradientBoosting em apenas 0,0035 — de 0,6023 para 0,5988.)*

### 6.2. Fundamentação Teórica da Faixa Proposta
Em microdados administrativos individuais como a RAIS, fatores relevantes na formação salarial não constam na base (especialização técnica, proficiência em stacks específicas, fluência em idiomas, porte/margem da empresa e negociação prévia). Por isso, há um teto empírico para o $R^2$ individual; valores artificialmente muito altos (ex.: $> 0,70$) merecem auditoria quanto a *overfitting* ou *data leakage*.

### 6.3. Metas Propostas para a Equipe de IA (sujeitas à validação da equipe)

| Modelo / Métrica | Escala | Piso Mínimo Proposto | Faixa / Meta Alvo Proposta | Justificativa |
|---|:---:|:---:|:---:|---|
| **Baseline Linear (com CBO + UF, sem atributos protegidos)** | Escala Log | $R^2 \ge 0,50$ | $R^2 \ge 0,50$ | Baseado no OLS observado sem atributos protegidos ($R^2 = 0,5069$). |
| **Modelo Final (ex.: LightGBM / HGB, sem atributos protegidos)** | **Escala Log $\ln(W)$** | **$R^2 \ge 0,55$** | **$R^2 \in [0,55; 0,65]$** | Baseado no HGB observado sem atributos protegidos ($R^2 = 0,5988$). |
| **Cobertura de Faixa [P20, P80]** | Intervalar | $\ge 80\%$ | $\ge 85\%$ dos casos | Transforma a variância residual na faixa de referência da usuária. |
| **Equidade de Erro (Fairness)** | Disparidade | $\Delta \text{MAPE} \le 5,0$ p.p. | $\Delta \text{MAPE} \le 3,0$ p.p. | Monitoramento entre grupos de raça/cor e sexo na Issue #5. |

---

## 7. Artefatos da EDA no Repositório

1. **Notebook Reprodutível:** [`notebooks/01_analise_exploratoria_rais_stem.ipynb`](../notebooks/01_analise_exploratoria_rais_stem.ipynb)
2. **Módulos Estatísticos:** [`src/eda_rais.py`](../src/eda_rais.py) e [`src/calcular_metricas_parquet.py`](../src/calcular_metricas_parquet.py)
3. **JSON Fonte Única de Métricas:** [`reports/reports_eda_real.json`](../reports/reports_eda_real.json)
4. **Relatório de Qualidade dos Dados:** [`docs/relatorio_qualidade_dados_rais_stem.md`](relatorio_qualidade_dados_rais_stem.md)
