# Teste comparativo do leitor de currículo

Plano do leitor, Task 1. A decisão e a tabela completa estão no [ADR-014](https://github.com/ArtemisHubApp/artemishub_docs/blob/staging/docs/adr/014-modelo-de-leitura-de-curriculo.md).

## Arquivos

| Arquivo | O que faz |
|---|---|
| `curriculos_ficticios.py` | 10 currículos fictícios (pessoas, e-mails, telefones e endereços inventados) |
| `gerar_conjunto.py` | gera, para cada currículo, PDF com texto, PDF escaneado, foto boa e foto ruim em `data/leitor/`, e o gabarito em `gabarito/` |
| `comparar.py` | roda cada motor de leitura e mede CER, WER, cobertura, tempo e memória; grava `resultados/resumo.json` e, com `--mlflow`, um run por motor |
| `avaliar_trechos.py` | mede quantos e-mails, telefones, CPFs e CEPs o leitor marca em cada condição |
| `demo.py` | manda arquivos para a API real do leitor (em memória) e mostra a resposta |

## Como rodar

Precisa do Tesseract com o português (`apt install tesseract-ocr tesseract-ocr-por` ou `brew install tesseract tesseract-lang`).

```bash
uv sync --dev
uv run --with reportlab python avaliacao/leitor/gerar_conjunto.py data/leitor
uv run python avaliacao/leitor/comparar.py data/leitor --motores tesseract tesseract+prep
uv run python avaliacao/leitor/avaliar_trechos.py data/leitor
uv run python avaliacao/leitor/demo.py data/leitor/cv06_pdf_texto.pdf data/leitor/cv06_foto_ruim.jpg
```

Os outros motores precisam de pacotes que não entram no projeto: `--with rapidocr-onnxruntime` e `--with python-doctr --with torch` (o docTR aceita `DOCTR_PESOS=<pasta>` com os pesos baixados das releases do GitHub dele). `tesseract+prep` e `doctr+prep` usam o pré-processamento do leitor.

**MLflow no DagsHub:**

```bash
export MLFLOW_TRACKING_URI=https://dagshub.com/ArtemisHubApp/artemishub_agents.mlflow
export MLFLOW_TRACKING_USERNAME=<usuária> MLFLOW_TRACKING_PASSWORD=<token>
uv run --with mlflow python avaliacao/leitor/comparar.py data/leitor --motores tesseract tesseract+prep --mlflow
```

## Fotos reais

As fotos de `gerar_conjunto.py` são simuladas. Para medir com fotos de verdade, imprima ou abra na tela um currículo **fictício**, fotografe com o celular e salve como `data/leitor/<id>_foto_real_boa.jpg` ou `<id>_foto_real_ruim.jpg`. O `comparar.py` acha esses arquivos sozinho.

**Nunca coloque currículo real em `data/leitor/`, no git ou no MLflow.** Para testar o seu, use só o `demo.py`: ele não grava nada.

## Resultado (29/11/2026, CPU de 2 núcleos)

| Motor | CER escaneado | CER foto boa | CER foto ruim | Tempo p95 | Memória |
|---|---|---|---|---|---|
| **tesseract+prep** (escolhido) | 8,1% | 9,0% | 12,8% | 1,1 s | 262 MB |
| tesseract | 8,1% | 18,5% | 46,6% | 1,4 s | 245 MB |
| doctr+prep | 10,0% | 11,7% | 12,4% | 4,0 s | 1.847 MB |
| doctr | 10,0% | 11,4% | 13,7% | 3,8 s | 1.874 MB |
| rapidocr | 26,5% | 27,3% | 21,8% | 1,9 s | 884 MB |

Trechos pessoais marcados pelo leitor (tesseract+prep):

| Condição | E-mail | Telefone | CPF | CEP |
|---|---|---|---|---|
| PDF com texto | 10/10 | 10/10 | 1/1 | 3/3 |
| PDF escaneado | 10/10 | 10/10 | 1/1 | 3/3 |
| Foto boa | 10/10 | 10/10 | 1/1 | 3/3 |
| Foto ruim | 5/10 | 10/10 | 1/1 | 3/3 |
