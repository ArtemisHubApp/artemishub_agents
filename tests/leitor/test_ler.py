"""Caso de uso `ler`: PDF com texto, escaneado, misto, foto e os arquivos que precisam ser recusados."""

import pytest

from src.leitor.application.ler import ler
from src.leitor.domain.leitura import MAX_PAGINAS, ArquivoIlegivel
from tests.leitor.apoio import ModeloFake, imagem, pdf_com_senha, pdf_com_texto, pdf_misto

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
        def ler_imagem(self, imagem, *, foto):
            raise TimeoutError

    with pytest.raises(ArquivoIlegivel, match="demorou"):
        ler(imagem(), "jpeg", Lento())
