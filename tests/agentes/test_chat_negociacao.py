"""Testes da integração do comando `/negociar` no chat de terminal."""

from __future__ import annotations

from src.agentes.adapters.memoria import MemoriaEmProcesso
from src.agentes.adapters.negociacao_llm import AvaliadorPadrao, NegociadorPadrao
from src.agentes.chat import AJUDA, DESPEDIDA, conversar, criar_simulador_negociacao
from src.agentes.domain.modelos import Lembranca
from tests.agentes.test_chat import Terminal
from tests.agentes.test_grafo import ConsultaFake


def test_ajuda_menciona_comando_negociar() -> None:
    assert "/negociar" in AJUDA


def test_comando_negociar_roda_simulacao_completa_e_exibe_feedback() -> None:
    memoria = MemoriaEmProcesso()
    simular = criar_simulador_negociacao(
        consulta=ConsultaFake(),
        negociador=NegociadorPadrao(),
        avaliador=AvaliadorPadrao(),
        memoria=memoria,
        sessao="sessao-teste",
    )
    terminal = Terminal(
        "/negociar",
        "2",
        "Analista de sistemas",
        "SP",
        "9500",
        "Busco R$ 9.500 com base nas minhas entregas.",
        "Tenho experiência de 4 anos liderando projetos críticos.",
        "/sair",
    )

    codigo = conversar(lambda _: ({"resposta_final": "ok", "passos": []}, None), terminal.ler, terminal.escrever,
                       negociar=simular)

    assert codigo == 0
    assert "recrutador>" in terminal.texto
    assert "Resultado da Negociação vs. Referência de Mercado" in terminal.texto
    assert "Reescrita Prática" in terminal.texto
    assert DESPEDIDA in terminal.texto


def test_negociar_reaproveita_cargo_e_uf_da_memoria() -> None:
    memoria = MemoriaEmProcesso()
    memoria.lembrar(
        "sessao-mem",
        Lembranca(
            salario=True,
            direitos=False,
            cbo_familia="2124",
            cbo_familia_nome="Analistas de TI",
            ocupacao="Analista de sistemas",
            uf="DF",
        ),
    )
    simular = criar_simulador_negociacao(
        consulta=ConsultaFake(),
        negociador=NegociadorPadrao(),
        avaliador=AvaliadorPadrao(),
        memoria=memoria,
        sessao="sessao-mem",
    )
    terminal = Terminal(
        "/negociar",
        "1",
        "",  # aceita cargo herdado da memória
        "",  # aceita UF herdada da memória
        "",  # salário alvo opcional vazio
        "/encerrar",
        "/sair",
    )

    conversar(lambda _: ({"resposta_final": "ok", "passos": []}, None), terminal.ler, terminal.escrever,
              negociar=simular)

    assert "Analista de sistemas" in terminal.texto
    assert "DF" in terminal.texto
    assert "Resultado da Negociação vs. Referência de Mercado" in terminal.texto


def test_negociar_com_erro_inesperado_nao_encerra_o_chat() -> None:
    def simular_com_erro(ler, escrever) -> None:
        raise AttributeError("detalhe-interno")

    terminal = Terminal("/negociar", "/ajuda", "/sair")

    codigo = conversar(lambda _: ({"resposta_final": "ok", "passos": []}, None), terminal.ler, terminal.escrever,
                       negociar=simular_com_erro)

    assert codigo == 0
    assert "AttributeError" in terminal.texto and "detalhe-interno" not in terminal.texto
    assert AJUDA in terminal.texto and DESPEDIDA in terminal.texto
