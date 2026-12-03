"""Gera o conjunto do teste comparativo a partir de `curriculos_ficticios.py`.

Para cada currículo:
- `gabarito/<id>.txt`: texto esperado (versionado no git);
- `<saida>/<id>_pdf_texto.pdf`: PDF com texto;
- `<saida>/<id>_escaneado.pdf`: PDF só com imagem, 200 dpi, cinza, leve inclinação e ruído;
- `<saida>/<id>_foto_boa.jpg`: foto simulada, perspectiva leve e luz quase uniforme;
- `<saida>/<id>_foto_ruim.jpg`: foto simulada, perspectiva forte, sombra, luz fraca e desfoque.

As fotos são simuladas para o teste rodar em qualquer máquina. Fotos reais de celular podem ser acrescentadas na
mesma pasta com os sufixos `_foto_real_boa.jpg` e `_foto_real_ruim.jpg`.

Uso: uv run --with reportlab --with opencv-python-headless python avaliacao/leitor/gerar_conjunto.py data/leitor
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import cv2
import numpy as np
import pymupdf as fitz
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    FrameBreak,
    NextPageTemplate,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

sys.path.insert(0, str(Path(__file__).parent))
from curriculos_ficticios import CURRICULOS, Curriculo, gabarito  # noqa: E402

FONTES = Path("/usr/share/fonts/truetype/liberation")
pdfmetrics.registerFont(TTFont("Sans", str(FONTES / "LiberationSans-Regular.ttf")))
pdfmetrics.registerFont(TTFont("Sans-Bold", str(FONTES / "LiberationSans-Bold.ttf")))

NOME = ParagraphStyle("nome", fontName="Sans-Bold", fontSize=18, leading=22, spaceAfter=4)
CONTATO = ParagraphStyle("contato", fontName="Sans", fontSize=9.5, leading=12, textColor=colors.HexColor("#333333"))
TITULO = ParagraphStyle("titulo", fontName="Sans-Bold", fontSize=11.5, leading=14, spaceBefore=9, spaceAfter=3,
                        textColor=colors.HexColor("#53063a"))
CORPO = ParagraphStyle("corpo", fontName="Sans", fontSize=10, leading=13, spaceAfter=2)
ITEM = ParagraphStyle("item", parent=CORPO, leftIndent=10, bulletIndent=0)


def _secoes(secoes) -> list:
    fluxo = []
    for secao in secoes:
        fluxo.append(Paragraph(secao.titulo, TITULO))
        fluxo += [Paragraph(item, ITEM, bulletText="•") for item in secao.itens]
    return fluxo


def _cabecalho(cv: Curriculo) -> list:
    return [Paragraph(cv.nome, NOME), *[Paragraph(linha, CONTATO) for linha in cv.cabecalho],
            Paragraph("Resumo", TITULO), Paragraph(cv.resumo, CORPO)]


def gerar_pdf(cv: Curriculo) -> bytes:
    buf = io.BytesIO()
    largura, altura = A4
    margem = 18 * mm
    doc = BaseDocTemplate(buf, pagesize=A4, leftMargin=margem, rightMargin=margem, topMargin=margem,
                          bottomMargin=margem, title=f"Currículo fictício {cv.id}")
    util = largura - 2 * margem
    if cv.layout == "duas_colunas":
        topo_h = 62 * mm
        topo = Frame(margem, altura - margem - topo_h, util, topo_h, id="topo", showBoundary=0)
        col_esq = Frame(margem, margem, util * 0.64, altura - 2 * margem - topo_h, id="principal")
        col_dir = Frame(margem + util * 0.68, margem, util * 0.32, altura - 2 * margem - topo_h, id="lateral")
        doc.addPageTemplates([PageTemplate(id="duas", frames=[topo, col_esq, col_dir]),
                              PageTemplate(id="uma", frames=[Frame(margem, margem, util, altura - 2 * margem)])])
        fluxo = _cabecalho(cv) + [FrameBreak()] + _secoes(cv.principal) + [FrameBreak()] + _secoes(cv.lateral)
        fluxo.append(NextPageTemplate("uma"))
    else:
        doc.addPageTemplates([PageTemplate(id="uma", frames=[Frame(margem, margem, util, altura - 2 * margem)])])
        fluxo = _cabecalho(cv)
        if cv.tabela_formacao:
            fluxo.append(Paragraph("Formação", TITULO))
            dados = [[Paragraph(c, CORPO) for c in linha] for linha in cv.tabela_formacao]
            tabela = Table(dados, colWidths=[util * 0.5, util * 0.25, util * 0.25])
            tabela.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#999999")),
                                        ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            fluxo += [tabela, Spacer(1, 4)]
        fluxo += _secoes(cv.principal)
    doc.build(fluxo)
    return buf.getvalue()


def _renderizar(pdf: bytes, dpi: int) -> np.ndarray:
    pagina = fitz.open(stream=pdf, filetype="pdf")[0]
    pix = pagina.get_pixmap(dpi=dpi)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)


def escanear(pdf: bytes, rng: np.random.Generator) -> bytes:
    img = cv2.cvtColor(_renderizar(pdf, 200), cv2.COLOR_BGR2GRAY)
    h, w = img.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), rng.uniform(-1.2, 1.2), 1.0)
    img = cv2.warpAffine(img, m, (w, h), borderValue=255)
    ruido = rng.normal(0, 9, img.shape)
    img = np.clip(img.astype(float) * 0.97 + ruido + 4, 0, 255).astype(np.uint8)
    img = cv2.GaussianBlur(img, (3, 3), 0.6)
    ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])
    assert ok
    doc = fitz.open()
    pagina = doc.new_page(width=595, height=842)
    pagina.insert_image(pagina.rect, stream=jpg.tobytes())
    return doc.tobytes()


def fotografar(pdf: bytes, rng: np.random.Generator, ruim: bool) -> bytes:
    """Simula foto de celular: papel sobre a mesa, perspectiva, luz desigual, desfoque e compressão."""
    papel = _renderizar(pdf, 170)
    ph, pw = papel.shape[:2]
    fundo_h, fundo_w = int(ph * 1.18), int(pw * 1.25)
    fundo = np.full((fundo_h, fundo_w, 3), (92, 118, 140), np.uint8)  # mesa de madeira
    fundo = np.clip(fundo + rng.normal(0, 12, fundo.shape), 0, 255).astype(np.uint8)
    deslocamento = 0.10 if ruim else 0.035
    ox, oy = (fundo_w - pw) / 2, (fundo_h - ph) / 2
    origem = np.float32([[0, 0], [pw, 0], [pw, ph], [0, ph]])

    def canto(x, y):
        return [x + rng.uniform(-deslocamento, deslocamento) * pw, y + rng.uniform(-deslocamento, deslocamento) * ph]

    destino = np.float32([canto(ox, oy), canto(ox + pw, oy), canto(ox + pw, oy + ph), canto(ox, oy + ph)])
    matriz = cv2.getPerspectiveTransform(origem, destino)
    mascara = cv2.warpPerspective(np.full((ph, pw), 255, np.uint8), matriz, (fundo_w, fundo_h))
    folha = cv2.warpPerspective(papel, matriz, (fundo_w, fundo_h))
    img = np.where(mascara[..., None] > 0, folha, fundo).astype(float)

    # luz: gradiente e, na foto ruim, sombra de mão ou celular
    yy, xx = np.mgrid[0:fundo_h, 0:fundo_w]
    gradiente = 1 - (0.35 if ruim else 0.08) * (xx / fundo_w) - (0.15 if ruim else 0.04) * (yy / fundo_h)
    img *= gradiente[..., None]
    if ruim:
        cx, cy = rng.uniform(0.3, 0.7) * fundo_w, rng.uniform(0.5, 0.9) * fundo_h
        sombra = np.exp(-(((xx - cx) / (0.28 * fundo_w)) ** 2 + ((yy - cy) / (0.2 * fundo_h)) ** 2))
        img *= (1 - 0.45 * sombra)[..., None]
        img = img * 0.82 + 10  # luz fraca
    img += rng.normal(0, 7 if ruim else 3, img.shape)
    img = np.clip(img, 0, 255).astype(np.uint8)
    if ruim:
        img = cv2.GaussianBlur(img, (0, 0), 1.6)
    else:
        img = cv2.GaussianBlur(img, (0, 0), 0.5)
    ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 72 if ruim else 88])
    assert ok
    return jpg.tobytes()


def main(saida: Path) -> None:
    saida.mkdir(parents=True, exist_ok=True)
    pasta_gabarito = Path(__file__).parent / "gabarito"
    pasta_gabarito.mkdir(exist_ok=True)
    for i, cv in enumerate(CURRICULOS):
        rng = np.random.default_rng(1000 + i)  # reprodutível
        pdf = gerar_pdf(cv)
        assert len(fitz.open(stream=pdf, filetype="pdf")) == 1, f"{cv.id} passou de uma página"
        (pasta_gabarito / f"{cv.id}.txt").write_text(gabarito(cv) + "\n", encoding="utf-8")
        (saida / f"{cv.id}_pdf_texto.pdf").write_bytes(pdf)
        (saida / f"{cv.id}_escaneado.pdf").write_bytes(escanear(pdf, rng))
        (saida / f"{cv.id}_foto_boa.jpg").write_bytes(fotografar(pdf, rng, ruim=False))
        (saida / f"{cv.id}_foto_ruim.jpg").write_bytes(fotografar(pdf, rng, ruim=True))
        print(f"{cv.id} ({cv.layout}) gerado")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "data/leitor"))
