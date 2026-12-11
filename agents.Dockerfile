FROM python:3.12-slim AS builder

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-default-groups --no-install-project

ENV ARTEMIS_RAG_INDEX_DIR=/app/indice \
    HF_HOME=/app/hf_cache

# Gera o índice do RAG (usando o sources.json da revisão pinada no uv.lock) e pré-carrega o modelo MiniLM.
RUN set -eu; \
    rev=$(/app/.venv/bin/python -c 'import re, tomllib; lock = tomllib.loads(open("uv.lock", "rb").read().decode()); pkg = next(p for p in lock["package"] if p["name"] == "artemishub-rag"); sha = pkg["source"]["git"].rsplit("#", 1)[-1]; assert re.fullmatch(r"[0-9a-f]{40}", sha), pkg["source"]["git"]; print(sha)'); \
    curl -fsSL "https://raw.githubusercontent.com/ArtemisHubApp/artemishub_rag/${rev}/config/sources.json" -o /tmp/sources.json; \
    set +e; \
    /app/.venv/bin/python -m artemis_rag.pipeline --sources /tmp/sources.json --allow-partial; \
    rc=$?; \
    set -e; \
    if [ "$rc" -ne 0 ] && [ "$rc" -ne 2 ]; then exit "$rc"; fi; \
    test -s /app/indice/active.json -o -s /app/indice/partial.json; \
    if [ "$rc" -eq 0 ]; then \
      echo "RAG_INDEX_STATUS=completo ($(/app/.venv/bin/python -c 'import json; d=json.load(open("/app/indice/active.json")); print(d.get("chunks"), "chunks")'))"; \
    else \
      echo "WARNING: RAG_INDEX_STATUS=parcial ($(/app/.venv/bin/python -c 'import json; d=json.load(open("/app/indice/partial.json")); print(d.get("chunks"), "chunks")'))"; \
    fi; \
    rm -rf /tmp/sources.json /app/.venv/lib/python3.12/site-packages/reports /app/.venv/lib/python3.12/site-packages/data

FROM python:3.12-slim

WORKDIR /app
RUN useradd --system --create-home --uid 10001 agentes

COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/hf_cache /app/hf_cache
COPY --from=builder --chown=agentes:agentes /app/indice /app/indice

COPY src ./src
COPY contratos ./contratos
COPY data/agregados ./data/agregados
COPY config/ipca_numero_indice.csv ./config/ipca_numero_indice.csv
COPY models/faixa_salarial_2025 ./models/faixa_salarial_2025

USER agentes
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    ARTEMIS_RAG_INDEX_DIR=/app/indice \
    ARTEMIS_RAG_PARCIAL=1 \
    HF_HOME=/app/hf_cache \
    HF_HUB_OFFLINE=1

EXPOSE 8011
HEALTHCHECK --interval=30s --timeout=5s --start-period=45s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8011/health')"

CMD ["uvicorn", "src.agentes.adapters.api:app", "--host", "0.0.0.0", "--port", "8011"]
