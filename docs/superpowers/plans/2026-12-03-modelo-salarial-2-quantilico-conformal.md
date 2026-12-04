# Modelo salarial 2/3: modelo quantílico, conformal e go/no-go, plano de implementação

**Objetivo:** treinar o modelo de faixa salarial com sexo e raça no treino (abordagem de Oaxaca-Blinder), calibrar as faixas por sexo × raça, avaliar contra o baseline da #51 e decidir o go/no-go. É o PR 2 da #4, que fecha a #52.

**Arquitetura:** continua o pacote `src/modelo_salarial/` em camadas. O caso de uso conhece só as portas `RegressorQuantilico`, `ComparadorDeModelos` e `RegistroDeExperimentos`; HistGradientBoosting, LazyPredict, MLflow e joblib são adaptadores.

**Spec:** `docs/superpowers/specs/2026-11-22-modelo-faixa-salarial-design.md`, com a atualização de 03/12 (HistGradientBoosting no lugar do LightGBM). **Decisão:** ADR-017 no `artemishub_docs`.

## Mudanças em relação à spec

- **LightGBM → HistGradientBoosting (scikit-learn).** O LightGBM não carrega no Mac do laboratório (falta o `libomp`, sem permissão para instalar pelo Homebrew). Sugestão do monitor; confirmada pela comparação do LazyPredict.
- **Comparação de famílias com o LazyPredict** (tarefa nova, sugestão do monitor), para o relatório.
- **CBO com no máximo 255 categorias**, limite do HistGradientBoosting.
- **Folga de 0,5 p.p. na cobertura**: o conformal garante 80% em média, e só o sorteio do teste faz o número variar.

## Tarefas

- [x] **T0. Comparação com o LazyPredict:** `comparar` sorteia 40 mil vínculos do treino e 10 mil do teste, compara cerca de 35 regressores no log do salário por hora e registra a tabela (CSV e Markdown) no MLflow. CBO, UF e CNAE entram em target encoding; modelos que não escalam ficam de fora; um modelo por vez; registro automático do LazyPredict no MLflow desligado.
- [x] **T1. Variáveis:** `CodificacaoVariaveis` fixa as categorias no treino (até 255, com `outras` sempre presente), sexo e raça vazios viram `ignorado`, escolaridade e porte entram como números. Nada derivado do salário entra nas variáveis.
- [x] **T2. Modelo quantílico:** `QuantilicoHistGradientBoosting`, um modelo por quantil (P10 a P90) com parada antecipada, linhas ordenadas para não cruzar. Hiperparâmetros em `[modelo]` da configuração.
- [x] **T3. Calibração conformal:** `CalibracaoConformal` (CQR Mondrian por sexo × raça, recurso ao sexo e ao geral abaixo de 500 vínculos), faixas de 80% e 50% aninhadas em torno do P50.
- [x] **T4. Avaliação e go/no-go:** P50 em reais por mês contra o baseline no mesmo teste; coberturas antes e depois da calibração e por grupo; cenário sem a jornada; `CriterioGo` em `[go]` da configuração; uma execução no MLflow com as margens e a tabela por grupo.
- [x] **T5. Comando `treinar`:** experimento completo, pacote do modelo em `models/faixa_salarial_<ano>/` (joblib) e veredito na tela; `--amostra-treino` para ensaio.
- [x] **T6. Rodar na RAIS real** (Ana, 03/12): comparação e treino completo. **GO**: MAE R$ 2.516,21 (30,2% abaixo do baseline), cobertura de 80% em 79,8%.
- [x] **T7. Docs e PR:** README, `docs/modelo_salarial.md` (comparação, modelo e resultados), nota na spec e este plano. PR para `staging` depois do merge da #51.

## Fica para depois

- **#56:** comparar o conformal por grupo com o BatchGCP nos grupos pequenos.
- **#5:** análise de equidade com as métricas por grupo registradas aqui.
- **#53:** `estimar_faixa` com a faixa de referência (sexo e raça fixados), correção pelo IPCA e documentação no site.
- Levar o pacote do modelo para a imagem dos `agents` (DVC/DagsHub, ADR-012), com a Camila.
