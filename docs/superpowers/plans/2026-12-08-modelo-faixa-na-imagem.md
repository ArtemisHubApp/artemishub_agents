# Plano S1 — Incluir modelo de faixa salarial e IPCA na imagem dos agents

- **Issue:** [artemishub_agents#122](https://github.com/ArtemisHubApp/artemishub_agents/issues/122)
- **Classificação:** `S1` (mudança pequena e clara em empacotamento/CI, sem alteração de arquitetura ou contratos) / `R2` (comportamento da IA visível em produção).

## Causa raiz

1. `.dockerignore` bloqueava toda a pasta `models`.
2. `agents.Dockerfile` não copiava `models/faixa_salarial_2025` nem `config/ipca_numero_indice.csv` — este último é lido por `EstimadorModelo.de_ambiente()` via `ler_ipca()`, e a ausência dele causaria `FileNotFoundError` silencioso deixando `"modelo_faixa": false` no `/health`.
3. `.github/workflows/image.yml` não baixava `models/faixa_salarial_2025.dvc` pelo DVC antes do build nem verificava `"modelo_faixa": true` no `/health` antes de publicar no GHCR.

## Arquivos alterados

- `.dockerignore`: trocar `models` por `models/*` + `!models/faixa_salarial_2025`.
- `agents.Dockerfile`: copiar `config/ipca_numero_indice.csv` e `models/faixa_salarial_2025` para `/app/`.
- `.github/workflows/image.yml`:
  - disparar também em PRs que alterem `models/*.dvc` ou `config/ipca_numero_indice.csv`;
  - no item `agents` da matriz, baixar `models/faixa_salarial_2025.dvc` com `uvx --from "dvc[s3]>=3.67.1" dvc pull`;
  - construir com `load: true`, subir o container e falhar o workflow se `/health` não trouxer `"status": "ok"`, `"rag": true` e `"modelo_faixa": true`;
  - publicar no GHCR apenas fora de `pull_request` após a validação passar (reaproveitando o cache).
- `tests/agentes/test_imagem_docker.py`: teste de regressão de empacotamento e workflow.
- `README.md`: atualizar a seção `Imagens Docker e GHCR` documentando o `dvc pull`, o IPCA e a validação do `/health`.

## Critérios de aceite

- `uv run pytest -q` e `uv run ruff check .` passam sem erros.
- `.dockerignore`, `agents.Dockerfile` e `.github/workflows/image.yml` garantem a presença de `models/faixa_salarial_2025/` e `config/ipca_numero_indice.csv` na imagem dos `agents`.
- No CI (`Imagens Docker`), o `/health` do container `agents` é verificado exigindo `"modelo_faixa": true` antes da publicação.
