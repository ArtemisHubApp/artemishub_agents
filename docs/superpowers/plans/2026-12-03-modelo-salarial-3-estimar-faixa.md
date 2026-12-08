# Modelo salarial 3/3: `estimar_faixa`, plano de implementação

**Objetivo:** entregar a função que a Artemis usa para responder sobre salário: faixa de referência (para negociar) e de mercado para o perfil da usuária, sem sexo, raça ou idade, corrigidas pelo IPCA. É o PR 3 da #4, que fecha a #53 e a #4.

**Arquitetura:** continua o pacote `src/modelo_salarial/` em camadas. Regras puras (perfil, faixa, IPCA, combinação por pesos) em `domain/estimativa.py`; tabelas do treino e caso de uso em `application/`; leitura do IPCA, dos nomes das CBOs e a CLI em `adapters/`.

**Spec:** `docs/superpowers/specs/2026-11-22-modelo-faixa-salarial-design.md`, seções "Faixas e estimar_faixa" e "IPCA com um ano só".

## Decisões do grupo (03/12/2026)

- **Grupo de referência: homens brancos.** Confirmado com a comparação "mesmo perfil" na RAIS 2025: homens amarelos ganham só 1,6% a mais e são 41 vezes menos.
- **Faixa de mercado das mulheres de todas as raças**, com a diferença bruta por raça à parte.
- **Tela:** a faixa de referência aparece como faixa para negociar; mercado e diferenças ficam em "ver detalhes".

## Tarefas

- [x] **T1. Tabelas do treino:** pesos de raça por sexo, valores típicos por CBO × UF (com recurso à CBO e ao geral) e diferença bruta por raça por família da CBO × região e Brasil (mínimo de 30 de cada lado), guardados no pacote do modelo, no MLflow e em `data/agregados/diferenca_raca_<ano>.csv`. Grupo de referência em `[referencia]`.
- [x] **T2. IPCA:** `config/ipca_numero_indice.csv` (SIDRA 1737, jan/2025 a set/2026) e fator sobre a média de 2025; mês depois do último usa o último e avisa.
- [x] **T3. Domínio:** `Perfil` (sem sexo, raça ou idade), `Faixa`, `EstimativaFaixa`, base de 40 h e combinação por pesos.
- [x] **T4. `estimar_faixa`:** entrada completada pelo típico, referência e mercado calibrados, diferença, jornada, diferença bruta por raça com o aviso, avisos fixos e de poucos dados, erros claros para CBO, UF e escolaridade desconhecidas.
- [x] **T5. Comando `estimar`:** faixa para negociar em destaque, detalhes depois, nome da CBO e número de vínculos do recorte.
- [x] **T6. Rodar no dado real** (Ana, 03/12): retreino (GO, mesmos números da #52) e três perfis de conferência.
- [x] **T7. Docs e PRs:** README, `docs/modelo_salarial.md`, este plano e a página de arquitetura no `artemishub_docs`.

## Fica para depois

- **#54:** a `ConsultaSalarial` do agente passa a usar a `estimar_faixa`, e os `Parametros` ganham jornada, experiência e escolaridade. Manter compatíveis os campos `p25`, `p50` e `p75` que a negociação (#13, PR #89) lê.
- **#56:** BatchGCP nos grupos pequenos. **#5:** análise de equidade.
- Levar o pacote do modelo para a imagem dos `agents` (DVC/DagsHub, ADR-012), com a Camila.
