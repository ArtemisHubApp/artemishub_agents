"""As montagens de produção conectam o classificador sem carregar pesos no import."""

from src.agentes.adapters import api, llm
from src.agentes.adapters.rag_pacote import BuscadorArtemisRag
from src.agentes.application.portas import RastreadorNulo
from src.agentes.demo import montar


class BuscadorSemIndice:
    parcial = False

    def buscar(self, *_args, **_kwargs):
        return []


def test_demo_monta_grafo_com_classificador_local(monkeypatch):
    capturado = {}
    monkeypatch.setenv("ARTEMIS_INTENCAO_EMBEDDINGS", "1")
    monkeypatch.setattr("src.agentes.demo.criar_rastreador", lambda: RastreadorNulo())
    monkeypatch.setattr(llm, "redator_de_ambiente", lambda: llm.RedatorPadrao())
    monkeypatch.setattr(BuscadorArtemisRag, "de_ambiente", lambda: BuscadorSemIndice())
    monkeypatch.setattr("src.agentes.demo.construir_grafo", lambda *args, **kw: capturado.update(kw) or object())

    montar(interface="teste")

    assert capturado["classificador"].__class__.__name__ == "ClassificadorIntencaoEmbeddings"


def test_api_monta_grafo_com_classificador_local(monkeypatch):
    capturado = {}
    monkeypatch.setenv("ARTEMIS_INTENCAO_EMBEDDINGS", "1")
    monkeypatch.setenv("ARTEMIS_AGENTS_TOKEN", "token-de-servico-valido")
    monkeypatch.setattr(api, "carregar_ambiente", lambda: None)
    monkeypatch.setattr(api, "criar_rastreador", lambda **_kw: RastreadorNulo())
    monkeypatch.setattr(llm, "redator_de_ambiente", lambda **_kw: llm.RedatorPadrao())
    monkeypatch.setattr(BuscadorArtemisRag, "de_ambiente", lambda: BuscadorSemIndice())
    monkeypatch.setattr(api, "_rag_responde", lambda _buscador: False)
    monkeypatch.setattr(api, "analista_de_ambiente", lambda **_kw: None)
    monkeypatch.setattr(api, "construir_grafo", lambda *args, **kw: capturado.update(kw) or object())

    api.montar_app()

    assert capturado["classificador"].__class__.__name__ == "ClassificadorIntencaoEmbeddings"


def test_embeddings_ficam_opt_in_ate_revisao_de_generalizacao(monkeypatch):
    from src.agentes.adapters.classificador_intencao_embeddings import classificador_de_ambiente

    monkeypatch.delenv("ARTEMIS_INTENCAO_EMBEDDINGS", raising=False)
    assert classificador_de_ambiente() is None
    monkeypatch.setenv("ARTEMIS_INTENCAO_EMBEDDINGS", "1")
    assert classificador_de_ambiente().__class__.__name__ == "ClassificadorIntencaoEmbeddings"
