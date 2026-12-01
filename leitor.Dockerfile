# Imagem isolada do leitor de currículo (plano do leitor, Task 4). Sem LangGraph, sem torch, sem rede em execução.
# Build:  docker build -f leitor.Dockerfile -t artemis-leitor .
# Rodar:  docker run --rm --network none -e ARTEMIS_LEITOR_TOKEN=<16+ caracteres> -p 8002:8000 artemis-leitor
FROM python:3.12-slim

# Tesseract 5 com o português; os pesos vêm no pacote, nada é baixado em tempo de execução
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-por libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/.venv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --only-group leitor --no-install-project

COPY src/leitor ./src/leitor
COPY contratos ./contratos

RUN useradd --system --uid 10001 leitor
USER leitor
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 OMP_THREAD_LIMIT=2
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
# --no-access-log: o log de acesso não traz conteúdo, mas também não precisa existir
CMD ["uvicorn", "src.leitor.adapters.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
