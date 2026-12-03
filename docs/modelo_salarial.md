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

<!-- Preencher com a saída de `uv run python -m src.modelo_salarial baseline` no parquet real. -->

| Execução | MAE | MAPE | R² em log | n (teste) |
|---|---:|---:|---:|---:|
| `baseline-mediana-cbo-uf` | _a preencher_ | | | |
| `baseline-mediana-hora` | _a preencher_ | | | |

Meta do go na #52: MAE do modelo ≤ _a preencher_. Rodado em _data_, dados com md5 `9736758f3a0d4570a6547666df680861`.

## Como rodar

```bash
uv run dvc pull data/processed/rais_stem_2025_brasil.parquet.dvc   # precisa das chaves de leitura do DagsHub
uv sync --dev --group ml
uv run python -m src.modelo_salarial baseline
uv run mlflow ui --backend-store-uri sqlite:///mlflow.db
```

## Riscos para a #5

A jornada falta mais para mulheres (5,22%) do que para homens (4,63%), e os vínculos sem jornada são outro perfil: mais gestão, salário mediano bem maior e quase sem diferença por sexo. Tirá-los aumentaria a diferença medida; por isso a jornada é imputada, e o MLflow registra as métricas com e sem esses vínculos. Tabela completa por sexo × raça na seção "Riscos para a #5" da [spec](superpowers/specs/2026-11-22-modelo-faixa-salarial-design.md).
