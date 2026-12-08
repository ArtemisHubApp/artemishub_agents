"""Rastreio no Langfuse: um trace `responder-pergunta` por pergunta, com os nós do LangGraph e as etapas tipadas.

Só liga quando `LANGFUSE_PUBLIC_KEY` e `LANGFUSE_SECRET_KEY` existem; senão o rastreador nulo assume.
Cada execução tem ambiente (`development` ou `demo`) e release (hash do commit); o resultado vira metadata
e scores, para filtrar e montar painéis. O salário informado não entra na metadata nem nos scores (mas a
pergunta, que pode contê-lo, é a entrada do trace).
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from src.agentes.application.grafo import Estado, responder
from src.agentes.application.portas import Etapa, RastreadorNulo
from src.agentes.domain.modelos import Lembranca

NOME_TRACE = "responder-pergunta"
TAGS = ["prototipo-multiagente"]
AMBIENTES = ("development", "demo")  # chat e demo
AMBIENTES_DA_API = (*AMBIENTES, "staging", "production")

Contexto = dict[str, str]
"""Como a pergunta foi atendida: interface (chat/demo), redator, modelo, modo do RAG, label do prompt."""


def langfuse_configurado() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def release_atual(executar: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run) -> str:
    """Hash curto do commit em execução, para comparar versões no Langfuse."""
    try:
        resultado = executar(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=False,
                             cwd=os.path.dirname(__file__))
    except (OSError, subprocess.SubprocessError):
        return "desconhecida"
    return resultado.stdout.strip() if resultado.returncode == 0 and resultado.stdout.strip() else "desconhecida"


def configurar_ambiente(ambiente: str | None, release: str | None = None,
                        aceitos: tuple[str, ...] = AMBIENTES) -> None:
    """Define o environment e o release do Langfuse. Precisa rodar antes do cliente ser criado."""
    escolhido = ambiente or os.getenv("LANGFUSE_TRACING_ENVIRONMENT") or "development"
    if escolhido not in aceitos:
        raise ValueError(f"Ambiente {escolhido!r} não é aceito aqui; use {', '.join(aceitos)} "
                         "(staging e production são só da API).")
    os.environ["LANGFUSE_TRACING_ENVIRONMENT"] = escolhido
    os.environ.setdefault("LANGFUSE_RELEASE", release or release_atual())


def atributos_do_trace(contexto: Contexto, sessao: str | None, usuaria_ref: str | None = None) -> dict[str, Any]:
    """Atributos de todas as observações: nome do trace, tags, sessão, usuária (pseudônimo) e metadata em texto."""
    atributos: dict[str, Any] = {
        "trace_name": NOME_TRACE,
        "tags": [*TAGS, contexto.get("interface", "desconhecida")],
        "metadata": {chave: str(valor) for chave, valor in contexto.items()},
    }
    if sessao:
        atributos["session_id"] = sessao
    if usuaria_ref:
        atributos["user_id"] = usuaria_ref
    return atributos


def metadata_do_resultado(estado: Estado) -> dict[str, Any]:
    """O que aconteceu na pergunta, sem repetir o valor do salário informado (ele já está na entrada do trace)."""
    validacao, intencao, parametros = estado.get("validacao"), estado.get("intencao"), estado.get("parametros")
    dados = estado.get("dados_salariais") or {}
    return {
        "intencao": [nome for nome, ativo in (("salario", intencao and intencao.salario),
                                              ("direitos", intencao and intencao.direitos)) if ativo],
        "cbo_familia": parametros.cbo_familia if parametros else None,
        "ocupacao": parametros.ocupacao if parametros else None,
        "uf_pedida": parametros.uf if parametros else None,
        "uf_usada": dados.get("uf_usada"),  # pode ser BR quando a UF não tem vínculos suficientes
        "tem_salario_informado": bool(parametros and parametros.salario is not None),
        "evidencias": len(estado.get("evidencias", [])),
        "falha_pesquisa": estado.get("falha_pesquisa"),
        "motivo_reprovacao": validacao.motivo if validacao and not validacao.aprovado else None,
    }


def scores_do_resultado(estado: Estado) -> list[tuple[str, float, str]]:
    """Rótulos definidos depois da execução viram scores (nome, valor, tipo), como recomenda o Langfuse."""
    validacao, intencao = estado.get("validacao"), estado.get("intencao")
    bloqueada = bool(estado.get("bloqueio"))
    fora_de_escopo = bool(not bloqueada and intencao and intencao.fora_de_escopo)
    aprovada = bool(validacao and validacao.aprovado)
    abstencao = bool(validacao and not validacao.aprovado)
    return [
        ("validacao_aprovada", int(aprovada), "BOOLEAN"),
        ("tentativas", estado.get("tentativas", 0), "NUMERIC"),
        ("abstencao", int(abstencao), "BOOLEAN"),
        ("bloqueada", int(bloqueada), "BOOLEAN"),
        ("fora_de_escopo", int(fora_de_escopo), "BOOLEAN"),
    ]


class _EtapaLangfuse:
    def __init__(self, observacao: Any) -> None:
        self._observacao = observacao

    def registrar(self, saida: Any, metadata: dict[str, Any] | None = None) -> None:
        self._observacao.update(output=saida, metadata=metadata)


class LangfuseRastreador:
    def __init__(self, cliente: Any) -> None:
        self.cliente = cliente

    @contextmanager
    def etapa(self, nome: str, tipo: str, entrada: Any) -> Iterator[Etapa]:
        with self.cliente.start_as_current_observation(name=nome, as_type=tipo, input=entrada) as observacao:
            yield _EtapaLangfuse(observacao)


def _responder_no_trace(rastreador: LangfuseRastreador, grafo: Any, pergunta: str, contexto: Contexto,
                        sessao: str | None, lembranca: Lembranca | None,
                        usuaria_ref: str | None, historico: Sequence[str] = (),
                        tem_curriculo: bool = False) -> tuple[Estado, str]:
    """Roda o grafo dentro de um trace `responder-pergunta` e devolve o estado final e o id do trace."""
    from langfuse import propagate_attributes
    from langfuse.langchain import CallbackHandler

    cliente = rastreador.cliente
    with cliente.start_as_current_observation(name=NOME_TRACE, as_type="agent", input=pergunta) as raiz:
        with propagate_attributes(**atributos_do_trace(contexto, sessao, usuaria_ref)):
            estado = responder(grafo, pergunta, {"callbacks": [CallbackHandler()], "run_name": "fluxo-multiagente"},
                               sessao=sessao, lembranca=lembranca, historico=historico, tem_curriculo=tem_curriculo)
        raiz.update(output=estado["resposta_final"], metadata=metadata_do_resultado(estado))
        if estado.get("destino") != "curriculo":  # a análise roda fora do grafo: score aqui seria enganoso
            for nome, valor, tipo in scores_do_resultado(estado):
                raiz.score_trace(name=nome, value=valor, data_type=tipo)
        return estado, raiz.trace_id


def rastrear_pergunta(rastreador: LangfuseRastreador | RastreadorNulo, grafo: Any, pergunta: str,
                      contexto: Contexto, sessao: str | None = None) -> tuple[Estado, str | None]:
    """Para o chat e a demo: devolve o estado e o link do trace (ou `None` sem Langfuse).

    `sessao` agrupa os traces de uma mesma conversa no Sessions view do Langfuse.
    """
    if not isinstance(rastreador, LangfuseRastreador):
        return responder(grafo, pergunta, sessao=sessao), None
    cliente = rastreador.cliente
    try:
        estado, trace_id = _responder_no_trace(rastreador, grafo, pergunta, contexto, sessao, None, None)
        link = cliente.get_trace_url(trace_id=trace_id)
    finally:
        cliente.flush()  # script curto: sem flush, o trace (inclusive o de erro) não chega ao Langfuse
    return estado, link


def rastrear_para_api(rastreador: LangfuseRastreador | RastreadorNulo, grafo: Any, pergunta: str,
                      contexto: Contexto, *, sessao: str, lembranca: Lembranca | None,
                      usuaria_ref: str | None, historico: Sequence[str] = (),
                      tem_curriculo: bool = False) -> tuple[Estado, str | None]:
    """Para a API: devolve o id do trace. Não faz flush nem busca o link, que custariam rede a cada pedido."""
    if not isinstance(rastreador, LangfuseRastreador):
        return responder(grafo, pergunta, sessao=sessao, lembranca=lembranca, historico=historico,
                         tem_curriculo=tem_curriculo), None
    return _responder_no_trace(rastreador, grafo, pergunta, contexto, sessao, lembranca, usuaria_ref, historico,
                               tem_curriculo)


def criar_rastreador(aceitos: tuple[str, ...] = AMBIENTES) -> LangfuseRastreador | RastreadorNulo:
    if not langfuse_configurado():
        return RastreadorNulo()
    configurar_ambiente(None, aceitos=aceitos)  # sem escolha explícita: o do .env ou development
    from langfuse import get_client  # importa depois do .env carregado, como pede a documentação

    return LangfuseRastreador(get_client())
