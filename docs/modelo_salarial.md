# Modelo de faixa salarial

Issue [#4](https://github.com/ArtemisHubApp/artemishub_agents/issues/4), em três partes: [#51](https://github.com/ArtemisHubApp/artemishub_agents/issues/51) (preparo, baseline e MLflow, esta página por enquanto), #52 (modelo quantílico, conformal e go/no-go) e #53 (`estimar_faixa`). Desenho completo na [spec](superpowers/specs/2026-11-22-modelo-faixa-salarial-design.md).

## Para que serve

Dar à usuária uma faixa salarial de referência para o perfil dela (ocupação, UF, escolaridade, experiência) que não repita a desigualdade da RAIS. O modelo vai separar o efeito de sexo e raça do efeito do perfil (lógica da decomposição de Oaxaca-Blinder) e mostrar duas faixas: a do mercado hoje e a de referência. Nesta primeira parte ainda não há modelo: só os dados preparados e a régua que ele precisa vencer.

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

### Resultados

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

## Como rodar

```bash
uv run dvc pull data/processed/rais_stem_2025_brasil.parquet.dvc   # precisa das chaves de leitura do DagsHub
uv sync --dev --group ml
uv run python -m src.modelo_salarial baseline
uv run mlflow ui --backend-store-uri sqlite:///mlflow.db
```

## Riscos para a #5

A jornada falta mais para mulheres (5,22%) do que para homens (4,63%), e os vínculos sem jornada são outro perfil: mais gestão, salário mediano bem maior e quase sem diferença por sexo. Tirá-los aumentaria a diferença medida; por isso a jornada é imputada, e o MLflow registra as métricas com e sem esses vínculos. Tabela completa por sexo × raça na seção "Riscos para a #5" da [spec](superpowers/specs/2026-11-22-modelo-faixa-salarial-design.md).
