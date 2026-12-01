"""Caso de uso `ler`: PDF com texto, escaneado, misto, foto e os arquivos que precisam ser recusados."""

import io

import pytest
from PIL import Image

from src.leitor.application import ler as caso_de_uso
from src.leitor.application.ler import ler
from src.leitor.domain.leitura import MAX_PAGINAS, MAX_SEGUNDOS_PAGINA, MAX_SEGUNDOS_TOTAL, ArquivoIlegivel
from tests.leitor.apoio import ModeloFake, imagem, pdf_com_senha, pdf_com_texto, pdf_misto, pdf_pagina_imagem

TEXTO = "Beatriz Ficticia Sampaio - Analista de Dados com Python, SQL e Power BI na UnB"


def test_pdf_so_com_texto_nao_chama_o_modelo():
    modelo = ModeloFake()
    leitura = ler(pdf_com_texto(TEXTO), "pdf", modelo)
    assert leitura.origem == "pdf_texto"
    assert leitura.modelo == "pymupdf"
    assert "Power BI" in leitura.texto
    assert modelo.chamadas == []


def test_pdf_misto_so_le_com_modelo_a_pagina_sem_texto():
    modelo = ModeloFake("pagina escaneada lida")
    leitura = ler(pdf_misto(), "pdf", modelo)
    assert leitura.origem == "pdf_escaneado"
    assert leitura.modelo == "fake-1"
    assert len(modelo.chamadas) == 1
    assert modelo.chamadas[0][1] is False  # página de PDF não é foto
    assert "Engenheira de Dados" in leitura.texto and "pagina escaneada lida" in leitura.texto


def test_foto_chega_ao_modelo_como_foto():
    modelo = ModeloFake()
    leitura = ler(imagem(formato="PNG"), "png", modelo)
    assert leitura.origem == "foto"
    assert modelo.chamadas == [((60, 40), True)]


def test_exif_de_rotacao_e_aplicado_antes_do_modelo():
    modelo = ModeloFake()
    ler(imagem(60, 40, orientacao=6), "jpeg", modelo)  # 6 = girada 90°: a foto em pé tem 40 x 60
    assert modelo.chamadas[0][0] == (40, 60)


@pytest.mark.parametrize(
    "conteudo,tipo",
    [
        (pdf_com_texto(*[f"pagina {i} " + TEXTO for i in range(MAX_PAGINAS + 1)]), "pdf"),
        (pdf_com_senha(), "pdf"),
        (b"%PDF-1.7 isto nao e um pdf de verdade", "pdf"),
        (b"\xff\xd8\xff lixo", "jpeg"),
        (imagem(6000, 5000, formato="PNG"), "png"),  # 30 megapixels
    ],
    ids=["6-paginas", "senha", "pdf-corrompido", "jpeg-corrompido", "30-megapixels"],
)
def test_arquivo_que_precisa_ser_recusado(conteudo, tipo):
    modelo = ModeloFake()
    with pytest.raises(ArquivoIlegivel):
        ler(conteudo, tipo, modelo)
    assert modelo.chamadas == []


def test_imagem_sem_texto_e_ilegivel():
    with pytest.raises(ArquivoIlegivel, match="nenhum texto"):
        ler(imagem(), "jpeg", ModeloFake(texto="   \n "))


def test_tempo_estourado_no_modelo_vira_ilegivel():
    class Lento(ModeloFake):
        def ler_imagem(self, imagem, *, foto, limite_s):
            raise TimeoutError

    with pytest.raises(ArquivoIlegivel, match="demorou"):
        ler(imagem(), "jpeg", Lento())


def test_pagina_escaneada_com_marca_dagua_passa_pelo_modelo():
    modelo = ModeloFake("Curriculo completo lido da imagem pelo modelo")
    leitura = ler(pdf_pagina_imagem("Digitalizado com CamScanner"), "pdf", modelo)
    assert leitura.origem == "pdf_escaneado"
    assert leitura.texto == "Curriculo completo lido da imagem pelo modelo"


def test_se_o_modelo_le_menos_que_a_camada_de_texto_fica_a_camada():
    leitura = ler(pdf_pagina_imagem("Digitalizado com CamScanner"), "pdf", ModeloFake(""))
    assert leitura.texto == "Digitalizado com CamScanner"
    assert leitura.origem == "pdf_texto"


@pytest.mark.parametrize("formato", ["TIFF", "GIF"])
def test_formato_que_nao_e_jpeg_nem_png_e_recusado(formato):
    with pytest.raises(ArquivoIlegivel):
        ler(imagem(formato=formato), "jpeg", ModeloFake())


def test_fundo_transparente_vira_branco():
    class Ve(ModeloFake):
        def ler_imagem(self, imagem, *, foto, limite_s):
            self.pixel = imagem.getpixel((0, 0))
            return self.texto

    png = io.BytesIO()
    Image.new("RGBA", (60, 40), (0, 0, 0, 0)).save(png, format="PNG")
    modelo = Ve()
    ler(png.getvalue(), "png", modelo)
    assert modelo.pixel == (255, 255, 255)


class Relogio:
    def __init__(self):
        self.agora = 0.0

    def monotonic(self):
        return self.agora


class Demorado(ModeloFake):
    def __init__(self, relogio, segundos):
        super().__init__()
        self.relogio, self.segundos = relogio, segundos

    def ler_imagem(self, imagem, *, foto, limite_s):
        texto = super().ler_imagem(imagem, foto=foto, limite_s=limite_s)
        self.relogio.agora += self.segundos
        return texto


def test_cada_pagina_recebe_so_o_tempo_que_resta(monkeypatch):
    relogio = Relogio()
    monkeypatch.setattr(caso_de_uso, "time", relogio)
    modelo = Demorado(relogio, MAX_SEGUNDOS_TOTAL - 10)
    ler(pdf_pagina_imagem("", paginas=2), "pdf", modelo)
    assert modelo.limites == [MAX_SEGUNDOS_PAGINA, 10]


def test_sem_tempo_nao_comeca_outra_pagina(monkeypatch):
    relogio = Relogio()
    monkeypatch.setattr(caso_de_uso, "time", relogio)
    modelo = Demorado(relogio, MAX_SEGUNDOS_TOTAL + 1)
    with pytest.raises(ArquivoIlegivel, match="demorou"):
        ler(pdf_pagina_imagem("", paginas=2), "pdf", modelo)
    assert len(modelo.chamadas) == 1


def test_leitura_pronta_nao_e_jogada_fora(monkeypatch):
    relogio = Relogio()
    monkeypatch.setattr(caso_de_uso, "time", relogio)
    assert ler(pdf_pagina_imagem(""), "pdf", Demorado(relogio, MAX_SEGUNDOS_TOTAL + 1)).texto
