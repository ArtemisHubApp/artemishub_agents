# Modelo de faixa salarial

Issue [#4](https://github.com/ArtemisHubApp/artemishub_agents/issues/4), em três partes: [#51](https://github.com/ArtemisHubApp/artemishub_agents/issues/51) (preparo, baseline e MLflow), [#52](https://github.com/ArtemisHubApp/artemishub_agents/issues/52) (modelo quantílico, conformal e go/no-go) e #53 (`estimar_faixa`). Desenho completo na [spec](superpowers/specs/2026-11-22-modelo-faixa-salarial-design.md) e decisão no [ADR-018](https://github.com/ArtemisHubApp/artemishub_docs/blob/staging/docs/adr/018-modelo-salarial.md).

## Para que serve

Dar à usuária uma faixa salarial de referência para o perfil dela (ocupação, UF, escolaridade, experiência) que não repita a desigualdade da RAIS. O modelo vai separar o efeito de sexo e raça do efeito do perfil (lógica da decomposição de Oaxaca-Blinder) e mostrar duas faixas: a do mercado hoje e a de referência. A #51 prepara os dados e mede a régua (baseline); a #52 treina o modelo, calibra as faixas e decide se ele vence a régua; a #53 entrega a faixa de referência para o agente.

## Preparo dos dados

Fonte: `data/processed/rais_stem_2025_brasil.parquet` (versionado com DVC). Valores em `config/modelo_salarial.toml` e `config/anos_estudo.csv`.

1. **Jornada abaixo de 10 h semanais** sai do treino e do teste, porque gera salário por hora absurdo.
2. **Divisão aleatória** com semente fixa: 70% treino, 10% calibração (usada na #52) e 20% teste.
3. **Jornada ausente** é preenchida com a mediana da CBO × UF **do treino** (ou da CBO, ou geral, quando o recorte tem menos de 30 vínculos) e marcada em `jornada_imputada`. Ajustar só no treino evita que o teste "vaze" para o preparo.
4. **Salário por hora** = remuneração média ÷ (jornada × 52/12). O alvo do modelo será o log dele.
5. **Experiência potencial** (Mincer, 1974) = máx(0, idade − anos de estudo − 6). A RAIS não traz experiência, e a idade crua não pode mexer no valor da usuária (CF, art. 7º, XXX).

## Baseline

Dois "chutes simples", medidos no conjunto de teste e registrados no MLflow (experimento `modelo-faixa-salarial`):

| Execução | Previsão | Papel |
|---|---|---|
| `baseline-mediana-cbo-uf` | Mediana da remuneração mensal da CBO × UF no treino (com recurso à CBO e ao geral) | **Régua do go/no-go:** o modelo da #52 precisa de MAE pelo menos 15% menor |
| `baseline-mediana-hora` | Mediana do salário por hora da CBO × UF × a jornada do vínculo | Referência |

As métricas saem no geral, sem os vínculos de jornada imputada e por sexo × raça (insumo da [#5](https://github.com/ArtemisHubApp/artemishub_agents/issues/5)). Sexo e raça não entram em nenhuma conta dos baselines.

### Resultados do baseline

Rodado em 03/12/2026 no parquet real (md5 `9736758f3a0d4570a6547666df680861`), com 495.053 vínculos no teste:

| Execução | MAE | MAPE | R² em log |
|---|---:|---:|---:|
| `baseline-mediana-cbo-uf` | R$ 3.606,59 | 59,0% | 0,428 |
| `baseline-mediana-hora` | R$ 3.632,30 | 57,9% | 0,429 |

**Meta do go na #52:** MAE do modelo ≤ **R$ 3.065,60** (15% abaixo do `baseline-mediana-cbo-uf`). Sem os vínculos de jornada imputada, o MAE do baseline mensal é R$ 3.494,33 e a MAPE, 58,9%.

**MAPE do `baseline-mediana-cbo-uf` por sexo × raça.** O MAE em reais cresce com o salário, então a comparação entre grupos usa a MAPE (erro em % do salário):

| Raça/cor | Mulheres | Homens |
|---|---:|---:|
| Preta | 72,2% | 56,9% |
| Parda | 70,7% | 57,1% |
| Indígena | 65,0% | 52,4% |
| Branca | 64,1% | 57,6% |
| Amarela | 53,8% | 52,6% |
| Não identificada | 54,4% | 59,2% |

A mediana da CBO × UF mistura todo mundo e é puxada pelos homens, que são a maioria. Por isso o baseline superestima o salário de mulheres, principalmente pretas e pardas, e erra mais para elas. A distância entre o grupo com mais erro (mulheres pretas) e o com menos (homens indígenas) é de cerca de **20 p.p.**, contra a meta de no máximo 5 p.p. da #5. É a desigualdade que a abordagem de Oaxaca-Blinder da #52 precisa separar do efeito do perfil.

## Comparação de famílias de modelos (LazyPredict)

Antes do modelo final, `comparar` treina cerca de 35 regressores do scikit-learn com a configuração padrão numa amostra (40.000 vínculos do treino e 10.000 do teste, semente 42), prevendo o log do salário por hora. CBO, UF e divisão da CNAE entram como o salário médio da categoria no treino (target encoding): sem isso, o LazyPredict as transformaria em números arbitrários. Gaussian Process, Kernel Ridge, SVR, NuSVR e QuantileRegressor ficam de fora porque não escalam para dezenas de milhares de linhas. A comparação prevê só o centro, não a faixa: serve para escolher a família de modelo.

Resultado na RAIS 2025 (03/12/2026), os 10 primeiros e a referência:

| # | Modelo | R² (log do salário/hora) | RMSE (log) | Erro em % do salário/hora | Tempo (s) |
|---:|---|---:|---:|---:|---:|
| 1 | HistGradientBoostingRegressor | 0,667 | 0,487 | 40,8% | 0,4 |
| 2 | GradientBoostingRegressor | 0,655 | 0,496 | 41,5% | 2,5 |
| 3 | RandomForestRegressor | 0,653 | 0,497 | 41,6% | 9,2 |
| 4 | ExtraTreesRegressor | 0,648 | 0,500 | 42,1% | 5,8 |
| 5 | MLPRegressor | 0,646 | 0,502 | 43,1% | 2,5 |
| 6 | BaggingRegressor | 0,620 | 0,520 | 44,5% | 0,9 |
| 7 | LinearRegression | 0,604 | 0,531 | 46,1% | 0,0 |
| 8 | Ridge (e outros lineares) | 0,604 | 0,531 | 46,1% | 0,0 |
| 22 | KNeighborsRegressor | 0,578 | 0,548 | 47,8% | 0,3 |
| 29 | DecisionTreeRegressor | 0,309 | 0,702 | 63,3% | 0,2 |
| 33 | DummyRegressor (sempre a média) | 0,000 | 0,844 | 81,5% | 0,0 |

Os quatro primeiros são conjuntos de árvores, que captam sozinhos as interações (a mesma CBO paga diferente em cada UF); os modelos lineares ficam cerca de 6 pontos de R² atrás. O HistGradientBoosting foi o melhor e o mais rápido do topo, o que pesa no treino com 1,7 milhão de vínculos. Lasso, LassoLars e ElasticNet empataram com o DummyRegressor só por causa da regularização padrão, forte demais, que zera todas as variáveis. A tabela completa fica no MLflow, na execução `comparacao-lazypredict` (aba Artifacts).

## Modelo quantílico e calibração (#52)

- **Modelo:** um `HistGradientBoostingRegressor` do scikit-learn com perda quantílica para cada quantil (P10, P25, P50, P75 e P90), no log do salário por hora, com parada antecipada (10% do treino separados internamente). Variáveis: CBO, UF, divisão da CNAE, sexo e raça (categóricas), escolaridade, experiência potencial, tempo de emprego e porte do estabelecimento (numéricas). Hiperparâmetros na seção `[modelo]` de `config/modelo_salarial.toml`. Substitui o LightGBM da spec, que no macOS precisa do `libomp` (ver ADR-018).
- **CBO com 271 categorias:** o HistGradientBoosting aceita até 255. As 254 mais frequentes no treino ficam e as demais viram `outras`.
- **Quantis sem cruzar:** cada linha é ordenada (rearranjo de Chernozhukov, Fernández-Val e Galichon, 2010).
- **Calibração conformal (CQR) por sexo × raça:** no conjunto de calibração (10%), a margem de cada faixa é o quantil dos escores `max(baixo − y, y − alto)`, corrigido para amostra finita. Grupo com menos de 500 vínculos na calibração usa a margem do sexo, e sexo pequeno usa a geral. As margens ficam no MLflow (`margens_conformal.json`).
- **Avaliação factual:** no teste, com o sexo e a raça reais de cada vínculo. O P50 volta para reais por mês com a jornada do vínculo e é comparado com o mesmo baseline da #51, no mesmo teste.
- **Critério de go:** MAE pelo menos 15% menor que o do baseline e cobertura da faixa de 80% de pelo menos 79,5%. A folga de 0,5 p.p. existe porque o conformal garante 80% em média: só o sorteio do teste faz a cobertura variar em torno disso.

### Resultados (03/12/2026, RAIS 2025, treino completo)

| | Modelo (P50) | Baseline (#51) |
|---|---:|---:|
| MAE | **R$ 2.516,21** | R$ 3.606,59 |
| MAPE | 36,2% | 59,0% |
| R² em log | 0,725 | 0,428 |

- **Ganho sobre o baseline: 30,2%** (mínimo 15%).
- **Cobertura da faixa de 80%: 79,8%** (mínimo 79,5%; sem a calibração, 78,6%). **Faixa de 50%: 50,0%.**
- **Sem a jornada da usuária** (jornada típica da CBO × UF): MAE de R$ 2.522,54, quase igual. A `estimar_faixa` não precisa exigir a jornada.
- **Veredito: GO.** Treino em cerca de 5 minutos num Mac do laboratório.

**Por sexo × raça** (no teste; tabela `metricas_por_grupo.md` no MLflow):

| Grupo | n (teste) | MAE | Erro em % do salário | Cobertura da faixa de 80% |
|---|---:|---:|---:|---:|
| feminino × amarela | 1.714 | R$ 3.498,68 | 34,7% | 79,8% |
| feminino × branca | 54.703 | R$ 2.716,22 | 36,6% | 79,8% |
| feminino × indígena | 170 | R$ 2.730,64 | 42,7% | 75,3% |
| feminino × não identificada | 1.124 | R$ 2.292,43 | 34,0% | 78,9% |
| feminino × parda | 28.561 | R$ 1.821,89 | 34,4% | 79,8% |
| feminino × preta | 5.440 | R$ 1.940,83 | 35,8% | 79,9% |
| masculino × amarela | 5.202 | R$ 3.617,02 | 37,6% | 78,6% |
| masculino × branca | 219.305 | R$ 2.943,33 | 37,4% | 79,8% |
| masculino × indígena | 886 | R$ 2.573,57 | 41,2% | 77,8% |
| masculino × não identificada | 5.972 | R$ 2.493,63 | 36,1% | 81,0% |
| masculino × parda | 144.948 | R$ 1.991,15 | 34,8% | 79,8% |
| masculino × preta | 27.028 | R$ 2.047,89 | 34,8% | 80,3% |

- **O erro caiu mais para quem o baseline mais errava:** mulheres pretas de 72,2% para 35,8% e pardas de 70,7% para 34,4% (no baseline, homens ficavam entre 52% e 59%). Com sexo e raça no treino, o modelo deixa de superestimar o salário delas.
- **Diferença de MAPE entre grupos (insumo da #5):** 8,7 p.p. entre o pior (mulheres indígenas, 42,7%) e o melhor (mulheres de raça não identificada, 34,0%), contra cerca de 20 p.p. no baseline. A diferença vem das pessoas indígenas, e não só das mulheres: os homens indígenas (n = 886) também ficam em 41,2%. Sem as mulheres indígenas, a diferença é de 7,2 p.p. (homens indígenas contra mulheres de raça não identificada); só sem os dois grupos indígenas ela cai para 3,6 p.p., dentro da meta de 5 p.p. Ou seja, a meta é cumprida para os outros grupos, mas não para pessoas indígenas; isso fica registrado como limitação.
- **Cobertura nos grupos pequenos:** nos grupos grandes, a faixa de 80% acerta entre 79,8% e 80,3%. Nos pequenos fica abaixo (mulheres indígenas 75,3%, homens indígenas 77,8%), porque com menos de 500 vínculos na calibração eles usam a margem do sexo. É o caso que a [#56](https://github.com/ArtemisHubApp/artemishub_agents/issues/56) (BatchGCP) vai tratar.

## A faixa para a usuária: `estimar_faixa` (#53)

`estimar_faixa` recebe o perfil da usuária (CBO, UF, escolaridade, experiência e, se ela souber, jornada, tempo de empresa, setor e porte) e **nunca recebe sexo, raça ou idade** (RNF-14). Tempo de empresa, setor e porte que faltarem vêm do típico da CBO × UF no treino; a jornada não (sem ela, os valores ficam na base de 40 h). Devolve o P25–P75 calibrado, em reais por mês na base de 40 h, corrigido pelo IPCA:

- **Faixa de referência:** o grupo de referência com o mesmo perfil. É a **faixa para negociar**.
- **Faixa de mercado:** mulheres com o mesmo perfil, combinando as previsões de cada raça pela proporção de cada raça entre as mulheres no treino (a raça da usuária não é perguntada).
- **Diferença** entre os P50, a faixa na jornada informada, a **diferença bruta por raça** (mediana das mulheres de cada raça contra a do grupo de referência, na família da CBO e na região da UF, ou no Brasil; só células com 30 vínculos de cada lado, com o aviso de que é bruta) e os **avisos**: referência como piso conservador, experiência potencial no treino, só emprego formal, base de 40 h sem a jornada e poucos dados quando o recorte tem menos de 30 vínculos.
- **Ano do modelo:** o treino guarda o ano da RAIS nos metadados do pacote, e a `estimar_faixa` lê dele a base do IPCA e a fonte. Um modelo de 2026 usa a média do IPCA de 2026.
- **Grupo de referência fora do treino:** a `estimar_faixa` aceita outro grupo (por exemplo, `("masculino", "todas")`) para análise, mas aí não devolve a diferença por raça, que foi calculada contra o grupo do treino, e avisa.
- **IPCA:** valor do ano do modelo × IPCA do mês ÷ média do IPCA desse ano (tabela 1737 do SIDRA/IBGE em `config/ipca_numero_indice.csv`, de jan/2025 a out/2026, atualizada à mão e conferida com o SIDRA em 04/12/2026). Se o último mês estiver mais de 3 meses atrás da data de hoje, a estimativa avisa que os valores podem estar defasados.

### Decisões do grupo (03/12/2026)

- **Grupo de referência: homens brancos** (`[referencia]` em `config/modelo_salarial.toml`). Na RAIS 2025, prevendo com o mesmo perfil de mulheres do teste e trocando só sexo e raça:

    | Grupo | Vínculos no treino | Mediana bruta (40 h) | Mesmo perfil vs. homem branco |
    |---|---:|---:|---:|
    | homem amarelo | 18.584 | R$ 8.187 | +1,6% |
    | homem branco | 766.205 | R$ 5.764 | 0,0% |
    | homem indígena | 3.014 | R$ 4.533 | −2,5% |
    | homem pardo | 506.639 | R$ 3.906 | −4,6% |
    | homem preto | 94.804 | R$ 4.157 | −6,1% |
    | mulher amarela | 5.774 | R$ 8.498 | −6,7% |
    | mulher branca | 192.532 | R$ 5.336 | −8,3% |
    | mulher indígena | 539 | R$ 4.638 | −10,7% |
    | mulher parda | 100.740 | R$ 3.540 | −13,3% |
    | mulher preta | 19.248 | R$ 3.872 | −14,6% |

    Homens amarelos ganham só 1,6% a mais que os brancos com o mesmo perfil e são 41 vezes menos; o homem branco é o maior grupo e está praticamente empatado com o topo. As diferenças de sexo e raça se somam: mulheres pretas e pardas são as mais prejudicadas. A mediana bruta alta de mulheres amarelas vem de onde elas trabalham, não de ganharem mais pelo mesmo trabalho.
- **O que a usuária vê:** a faixa de referência como faixa para negociar; mercado, diferença e diferença por raça ficam em "ver detalhes", para informar sem desmotivar. É assim que o comando `estimar` mostra, e é o formato para a tela (#54 e frontend).
- **Faixa de mercado das mulheres de todas as raças**, com a diferença por raça à parte, porque a raça da usuária não é perguntada.

### Exemplos (03/12/2026, valores de set/2026)

| Perfil | Faixa para negociar (referência) | Mercado (mulheres) | Diferença no P50 |
|---|---|---|---:|
| Analista de desenvolvimento, DF, superior, 2 anos | R$ 4.027 a R$ 8.301 (meio R$ 5.982) | R$ 3.565 a R$ 7.556 (meio R$ 5.365) | 11,5% |
| Analista de desenvolvimento, DF, superior, 10 anos | R$ 6.601 a R$ 10.984 (meio R$ 8.254) | R$ 5.291 a R$ 9.685 (meio R$ 7.127) | 15,8% |
| Analista de desenvolvimento, AC, médio, 2 anos | R$ 1.710 a R$ 3.979 (meio R$ 2.906) | R$ 1.570 a R$ 3.494 (meio R$ 2.794) | 4,0% |

A faixa sobe com a experiência e cai no Acre e com ensino médio, e **a diferença entre referência e mercado cresce com a experiência** (11,5% com 2 anos, 15,8% com 10). Com `--horas 30`, a faixa na jornada é 75% da de 40 h.

### Limitações

- A faixa de mercado das mulheres de todas as raças fica acima do que mulheres negras recebem; a diferença por raça é o contexto que compensa isso, sem perguntar a raça.
- A combinação por raça é a média dos quantis em log, que aproxima o quantil da mistura.
- A inflação dentro de 2025 é ignorada. Quando a RAIS 2026 sair, os dois anos vão para a mesma base e a validação por ano fica possível.
- A diferença bruta por raça não controla o perfil e pode até ficar positiva (mulheres amarelas no Brasil, +26%, pela concentração em ocupações e regiões bem pagas).

## Como rodar

```bash
uv run dvc pull data/processed/rais_stem_2025_brasil.parquet.dvc   # precisa das chaves de leitura do DagsHub
uv sync --dev --group ml
uv run python -m src.modelo_salarial baseline
uv run python -m src.modelo_salarial comparar --saida comparacao_modelos.md
uv run python -m src.modelo_salarial treinar          # --amostra-treino 200000 para um ensaio rápido
uv run python -m src.modelo_salarial estimar --cbo 212405 --uf DF --escolaridade superior_completo --experiencia 5
#   --ano 2026 lê models/faixa_salarial_2026; um pacote salvo antes do #53 pede para rodar o treinar de novo
uv run mlflow ui --backend-store-uri sqlite:///mlflow.db
```

## Publicar o modelo (DVC)

O pacote (`models/faixa_salarial_<ano>/`) não vai para o git: vai para o DVC no DagsHub, como a RAIS, e o git guarda só o ponteiro `models/faixa_salarial_<ano>.dvc` ([ADR-012](https://github.com/ArtemisHubApp/artemishub_docs/blob/staging/docs/adr/012-implantacao-e-pipelines-de-dados.md)). Depois de treinar com a RAIS completa, numa máquina com as chaves de escrita do DagsHub:

```bash
uv run python -m src.modelo_salarial treinar
uv run dvc add models/faixa_salarial_2025
uv run dvc push models/faixa_salarial_2025.dvc
git add models/faixa_salarial_2025.dvc models/.gitignore
```

O workflow "Dados da RAIS" baixa o pacote pelo ponteiro e roda um `estimar` de conferência; enquanto o ponteiro não existe, só avisa. A imagem dos `agents` ainda não tem Dockerfile: quando tiver, o build faz o mesmo `dvc pull` e copia `models/` para dentro dela, junto com o índice do RAG e as tabelas da RAIS.

A faixa e a RAIS agregada da tela Salários & Mercado estão em bases diferentes. A agregada é bruta, por família da CBO e UF, do ano da RAIS e de qualquer jornada. A faixa é mensal na base de 40 h, a preços do mês do IPCA, e depende do perfil. A `EstimativaFaixa.base` diz isso (horas, mês dos preços, ano dos dados, fonte) para a tela rotular o bloco sem misturar com a barra da RAIS.

## Riscos para a #5

A jornada falta mais para mulheres (5,22%) do que para homens (4,63%), e os vínculos sem jornada são outro perfil: mais gestão, salário mediano bem maior e quase sem diferença por sexo. Tirá-los aumentaria a diferença medida; por isso a jornada é imputada, e o MLflow registra as métricas com e sem esses vínculos. Tabela completa por sexo × raça na seção "Riscos para a #5" da [spec](superpowers/specs/2026-11-22-modelo-faixa-salarial-design.md).
