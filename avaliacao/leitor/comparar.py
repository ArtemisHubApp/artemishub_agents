"""Teste comparativo dos modelos de leitura de currículo (plano do leitor, Task 1).

Cada motor roda num processo próprio, para medir a memória máxima dele sozinho. Para cada imagem do conjunto
(PDF escaneado, foto boa e foto ruim), o motor lê o texto e o script compara com o gabarito:

- `cer`: erro por caractere, com acentos, na ordem de leitura (é o que a usuária vê na conferência);
- `cer_sem_acentos`: o mesmo, ignorando acentos (separa "não sabe acento" de "não leu");
- `wer`: erro por palavra;
- `cobertura`: fração das palavras do gabarito que aparecem na leitura, em qualquer ordem (separa "leu fora de
  ordem", comum em duas colunas, de "não leu");
- tempo por página (a primeira leitura de cada motor fica de fora: é o aquecimento) e memória máxima do processo.

Uso:
    uv run python avaliacao/leitor/comparar.py data/leitor --motores tesseract rapidocr doctr [--mlflow]

O docTR procura os pesos em `DOCTR_PESOS` (pasta com db_resnet50-79bd7d70.pt e crnn_vgg16_bn-0417f351.pt); sem
a variável, baixa sozinho. O Florence-2 precisa de `transformers` e acesso ao Hugging Face na primeira vez.
"""

from __future__ import annotations

import argparse
import base64
import collections
import difflib
import io
import json
import os
import platform
import resource
import statistics
import subprocess
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

AQUI = Path(__file__).parent
CONDICOES = ("escaneado", "foto_boa", "foto_ruim")
THREADS = "2"  # o container do leitor tem 2 vCPU


# ---------------------------------------------------------------- motores (cada um roda no próprio processo)


def _motor_tesseract():
    import pytesseract

    versao = str(pytesseract.get_tesseract_version())

    def ler(img: Image.Image) -> str:
        return pytesseract.image_to_string(img, lang="por")

    return f"tesseract {versao} (por)", ler


def _motor_rapidocr():
    from rapidocr_onnxruntime import RapidOCR

    motor = RapidOCR(intra_op_num_threads=int(THREADS), inter_op_num_threads=1)

    def ler(img: Image.Image) -> str:
        resultado, _ = motor(np.array(img.convert("RGB")))
        return "\n".join(linha[1] for linha in (resultado or []))

    from importlib.metadata import version

    return f"rapidocr-onnxruntime {version('rapidocr-onnxruntime')} (PP-OCRv4 padrão do pacote)", ler


def _motor_doctr():
    import doctr
    import torch
    from doctr.models import crnn_vgg16_bn, db_resnet50, ocr_predictor

    torch.set_num_threads(int(THREADS))
    pesos = os.environ.get("DOCTR_PESOS")
    if pesos:
        det = db_resnet50(pretrained=False, pretrained_backbone=False)
        det.load_state_dict(torch.load(Path(pesos) / "db_resnet50-79bd7d70.pt", map_location="cpu"))
        rec = crnn_vgg16_bn(pretrained=False, pretrained_backbone=False)
        rec.load_state_dict(torch.load(Path(pesos) / "crnn_vgg16_bn-0417f351.pt", map_location="cpu"))
        preditor = ocr_predictor(det, rec, assume_straight_pages=False, disable_crop_orientation=True,
                                 disable_page_orientation=True)
    else:
        preditor = ocr_predictor("db_resnet50", "crnn_vgg16_bn", pretrained=True, assume_straight_pages=False)

    def ler(img: Image.Image) -> str:
        return preditor([np.array(img.convert("RGB"))]).render()

    return f"doctr {doctr.__version__} (db_resnet50 + crnn_vgg16_bn)", ler


def _motor_florence2():
    import torch
    from transformers import AutoProcessor, Florence2ForConditionalGeneration

    torch.set_num_threads(int(THREADS))
    nome = os.environ.get("FLORENCE_PESOS", "florence-community/Florence-2-base")
    modelo = Florence2ForConditionalGeneration.from_pretrained(nome).eval()  # classe nativa: sem código remoto
    processador = AutoProcessor.from_pretrained(nome)

    def ler(img: Image.Image) -> str:
        entrada = processador(text="<OCR>", images=img.convert("RGB"), return_tensors="pt")
        with torch.no_grad():
            ids = modelo.generate(**entrada, max_new_tokens=1024, num_beams=3)
        return processador.batch_decode(ids, skip_special_tokens=True)[0]

    return "Florence-2-base", ler


def _motor_llama():
    """Modelo de visão e linguagem servido pelo `llama-server` noutro container, numa rede interna sem internet."""
    url, instrucao = os.environ["LLAMA_URL"], os.environ["LLAMA_PROMPT"]

    def ler(img: Image.Image) -> str:
        png = io.BytesIO()
        img.convert("RGB").save(png, format="PNG")
        dados = "data:image/png;base64," + base64.b64encode(png.getvalue()).decode()
        conteudo = [{"type": "image_url", "image_url": {"url": dados}}, {"type": "text", "text": instrucao}]
        pedido = {"messages": [{"role": "user", "content": conteudo}], "temperature": 0, "max_tokens": 1500}
        requisicao = urllib.request.Request(f"{url}/v1/chat/completions", data=json.dumps(pedido).encode(),
                                            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(requisicao, timeout=900) as resposta:
            return json.load(resposta)["choices"][0]["message"]["content"]

    return f"llama.cpp: {os.environ['LLAMA_MODELO']}", ler


MOTORES = {"llama": _motor_llama, "tesseract": _motor_tesseract, "rapidocr": _motor_rapidocr, "doctr": _motor_doctr,
           "florence2": _motor_florence2}


# ---------------------------------------------------------------- métricas


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFC", texto).replace("•", " ").replace("|", " ")
    return " ".join(texto.split())


def sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def _distancia(a: list, b: list) -> int:
    anterior = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        atual = [i]
        for j, y in enumerate(b, 1):
            atual.append(min(anterior[j] + 1, atual[j - 1] + 1, anterior[j - 1] + (x != y)))
        anterior = atual
    return anterior[-1]


def metricas(lido: str, esperado: str) -> dict[str, float]:
    lido, esperado = normalizar(lido), normalizar(esperado)
    palavras_lidas, palavras_esperadas = lido.split(), esperado.split()
    sobra = collections.Counter(palavras_lidas)
    achadas = 0
    for palavra in palavras_esperadas:
        if sobra[palavra] > 0:
            sobra[palavra] -= 1
            achadas += 1
    return {
        "cer": _distancia(list(lido), list(esperado)) / len(esperado),
        "cer_sem_acentos": _distancia(list(sem_acentos(lido)), list(sem_acentos(esperado))) / len(esperado),
        "wer": _distancia(palavras_lidas, palavras_esperadas) / len(palavras_esperadas),
        "cobertura": achadas / len(palavras_esperadas),
    }


def _palavras(texto: str) -> list[str]:
    limpo = "".join(c if c.isalnum() else " " for c in sem_acentos(normalizar(texto)).casefold())
    return limpo.split()


def inventadas(lido: str, esperado: str) -> float:
    """Fração das palavras lidas sem nada parecido no gabarito: separa texto inventado de letra trocada."""
    lidas, existentes = _palavras(lido), set(_palavras(esperado))
    if not lidas:
        return 0.0
    return sum(not difflib.get_close_matches(p, existentes, n=1, cutoff=0.7) for p in lidas) / len(lidas)


def pico_de_memoria_mb(proprio: int, filhos: int, plataforma: str) -> float:
    """`ru_maxrss` vem em KB no Linux e em bytes no macOS. Os filhos entram: o Tesseract roda neles."""
    return (proprio + filhos) / (1024**2 if plataforma == "darwin" else 1024)


# ---------------------------------------------------------------- execução


def carregar_imagem(caminho: Path) -> Image.Image:
    if caminho.suffix == ".pdf":
        import pymupdf

        pix = pymupdf.open(caminho)[0].get_pixmap(dpi=200)  # mesma resolução que o leitor usa
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    from PIL import ImageOps

    return ImageOps.exif_transpose(Image.open(caminho)).convert("RGB")


def arquivos(pasta: Path, cvs: list[str] | None = None) -> list[tuple[str, str, Path]]:
    saida = []
    for gabarito in sorted((AQUI / "gabarito").glob("*.txt")):
        cv = gabarito.stem
        if cvs and cv not in cvs:
            continue
        for condicao in CONDICOES:
            for ext in (".pdf", ".jpg"):
                caminho = pasta / f"{cv}_{condicao}{ext}"
                if caminho.exists():
                    saida.append((cv, condicao, caminho))
        for real in sorted(pasta.glob(f"{cv}_foto_real_*.jpg")):
            saida.append((cv, real.stem.removeprefix(f"{cv}_"), real))
    return saida


def rodar_motor(nome: str, pasta: Path, cvs: list[str] | None = None) -> dict:
    """Roda dentro do processo filho: lê tudo com um motor e devolve as medições."""
    base, _, opcao = nome.partition("+")  # "tesseract+prep": o mesmo motor com o pré-processamento do leitor
    inicio_carga = time.perf_counter()
    descricao, ler = MOTORES[base]()
    if opcao == "prep":
        sys.path.insert(0, str(AQUI.parents[1]))
        from src.leitor.adapters.preprocessamento import preparar

        descricao += " + pré-processamento"
    carga = time.perf_counter() - inicio_carga
    leituras = []
    for i, (cv, condicao, caminho) in enumerate(arquivos(pasta, cvs)):
        img = carregar_imagem(caminho)
        inicio = time.perf_counter()
        if opcao == "prep":
            img = preparar(img, foto=condicao.startswith("foto"))
        texto = ler(img)
        segundos = time.perf_counter() - inicio
        esperado = (AQUI / "gabarito" / f"{cv}.txt").read_text(encoding="utf-8")
        leituras.append({"cv": cv, "condicao": condicao, "segundos": segundos, "aquecimento": i == 0,
                         **metricas(texto, esperado),
                         "inventadas": inventadas(texto, esperado), "texto": texto})
        print(f"    {cv} {condicao} {segundos:.1f}s cer={leituras[-1]['cer']:.3f}", file=sys.stderr, flush=True)
    proprio, filhos = (resource.getrusage(q).ru_maxrss for q in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN))
    memoria_mb = pico_de_memoria_mb(proprio, filhos, sys.platform)
    return {"motor": nome, "descricao": descricao, "carga_s": carga, "memoria_max_mb": memoria_mb,
            "leituras": leituras}


def resumir(resultado: dict) -> dict:
    leituras = resultado["leituras"]
    tempos = sorted(x["segundos"] for x in leituras if not x["aquecimento"])
    resumo = {
        "motor": resultado["motor"],
        "descricao": resultado["descricao"],
        "memoria_max_mb": round(resultado["memoria_max_mb"]),
        "carga_s": round(resultado["carga_s"], 1),
        "tempo_mediana_s": round(statistics.median(tempos), 2),
        "tempo_p95_s": round(float(np.percentile(tempos, 95)), 2),
    }
    for condicao in sorted({x["condicao"] for x in leituras}, key=lambda c: (c not in CONDICOES, c)):
        grupo = [x for x in leituras if x["condicao"] == condicao]
        for m in ("cer", "cer_sem_acentos", "wer", "cobertura", "inventadas"):
            resumo[f"{m}_{condicao}"] = round(statistics.mean(x[m] for x in grupo), 3)
    return resumo


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pasta", type=Path)
    parser.add_argument("--motores", nargs="+", default=["tesseract", "rapidocr", "doctr"])
    parser.add_argument("--saida", type=Path, default=AQUI / "resultados")
    parser.add_argument("--cvs", nargs="+", help="só estes currículos (ex.: cv01 cv02)")
    parser.add_argument("--mlflow", action="store_true", help="registra um run por motor (MLFLOW_TRACKING_URI)")
    parser.add_argument("--filho", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.filho:  # processo do motor
        print(json.dumps(rodar_motor(args.filho, args.pasta, args.cvs)))
        return

    args.saida.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "OMP_NUM_THREADS": THREADS, "OMP_THREAD_LIMIT": THREADS, "MKL_NUM_THREADS": THREADS}
    resumos = []
    for nome in args.motores:
        if nome.partition("+")[0] not in MOTORES:
            parser.error(f"motor desconhecido: {nome}")
        print(f"→ {nome}", file=sys.stderr)
        proc = subprocess.run([sys.executable, __file__, str(args.pasta), "--filho", nome,
                               *(["--cvs", *args.cvs] if args.cvs else [])], stdout=subprocess.PIPE, text=True, env=env)
        if proc.returncode != 0:
            print(f"  {nome} falhou (erro acima)", file=sys.stderr)
            resumos.append({"motor": nome, "erro": f"código {proc.returncode}"})
            continue
        resultado = json.loads(proc.stdout.strip().splitlines()[-1])
        # as leituras completas ficam fora do git (data/), só o resumo é versionado
        (args.pasta / f"leituras_{nome}.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=1))
        resumo = resumir(resultado)
        resumos.append(resumo)
        print(f"  {json.dumps(resumo, ensure_ascii=False)}", file=sys.stderr)
        if args.mlflow:
            import mlflow

            mlflow.set_experiment("leitor-de-curriculo")
            with mlflow.start_run(run_name=nome):
                mlflow.log_params({"motor": nome, "descricao": resumo["descricao"], "threads": THREADS,
                                   "cpu": platform.processor() or platform.machine(),
                                   "n_leituras": len(resultado["leituras"])})
                mlflow.log_metrics({k: v for k, v in resumo.items() if isinstance(v, (int, float))})

    (args.saida / "resumo.json").write_text(json.dumps(resumos, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(resumos, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
