"""Classificação local por embeddings: escores independentes por intenção."""

import numpy as np

from src.agentes.adapters.classificador_intencao_embeddings import ClassificadorIntencaoEmbeddings
from src.agentes.domain.modelos import Intencao


class CodificadorControlado:
    def __init__(self, vetores):
        self.vetores = vetores
        self.chamadas = []

    def encode(self, textos, **_):
        self.chamadas.append(list(textos))
        return np.array([self.vetores[texto] for texto in textos], dtype=float)


def test_classificador_calcula_salario_e_direitos_independentemente(tmp_path):
    config = tmp_path / "intencoes.json"
    config.write_text(
        '{"limiares":{"salario":0.7,"direitos":0.7},'
        '"descricoes":{"salario":["descricao salario"],"direitos":["descricao direitos"]}}',
        encoding="utf-8",
    )
    codificador = CodificadorControlado({
        "pergunta mista": [1, 1],
        "descricao salario": [1, 0],
        "descricao direitos": [0, 1],
    })
    classificador = ClassificadorIntencaoEmbeddings(config, codificador=codificador)

    assert classificador.classificar("pergunta mista") == Intencao(True, True)


def test_classificador_rejeita_baixa_similaridade_sem_fallback(tmp_path):
    config = tmp_path / "intencoes.json"
    config.write_text(
        '{"limiares":{"salario":0.8,"direitos":0.8},'
        '"descricoes":{"salario":["salario"],"direitos":["direitos"]}}',
        encoding="utf-8",
    )
    codificador = CodificadorControlado({"capital da França": [1, 0], "salario": [0, 1], "direitos": [0, 1]})

    assert ClassificadorIntencaoEmbeddings(config, codificador=codificador).classificar("capital da França") == \
        Intencao(False, False)


def test_cosseno_usa_vetores_normalizados(tmp_path):
    config = tmp_path / "intencoes.json"
    config.write_text(
        '{"limiares":{"salario":0.59,"direitos":0.7},'
        '"descricoes":{"salario":["salario"],"direitos":["direitos"]}}',
        encoding="utf-8",
    )
    codificador = CodificadorControlado({"consulta": [10, 0], "salario": [3, 4], "direitos": [0, 1]})

    assert ClassificadorIntencaoEmbeddings(config, codificador=codificador).classificar("consulta") == \
        Intencao(True, False)


def test_descricoes_sao_embeddadas_uma_vez_por_instancia(tmp_path):
    config = tmp_path / "intencoes.json"
    config.write_text(
        '{"limiares":{"salario":0.7,"direitos":0.7},'
        '"descricoes":{"salario":["salario"],"direitos":["direitos"]}}',
        encoding="utf-8",
    )
    codificador = CodificadorControlado({
        "consulta 1": [1, 0], "consulta 2": [1, 0], "salario": [1, 0], "direitos": [0, 1],
    })
    classificador = ClassificadorIntencaoEmbeddings(config, codificador=codificador)

    classificador.classificar("consulta 1")
    classificador.classificar("consulta 2")

    assert codificador.chamadas == [["consulta 1"], ["salario", "direitos"], ["consulta 2"]]
