"""API HTTP do orquestrador (`contratos/responder.v1.schema.json`). Só o backend chama, com token de serviço.

Rodar: `uv run uvicorn src.agentes.adapters.api:app --port 8011`

Nada é guardado entre pedidos. Pergunta, resposta, currículo, token e `usuaria_ref` nunca vão para o log.
"""

from __future__ import annotations

import logging
import os
import re
import secrets
import threading
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Annotated, Any, Literal

from fastapi import FastAPI, HTTPException, Request
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from src.agentes.adapters.faixa_modelo import EstimadorModelo
from src.agentes.adapters.llm import RedatorPadrao, redator_de_ambiente
from src.agentes.adapters.llm_curriculo import analista_de_ambiente
from src.agentes.adapters.llm_intencao import classificador_de_ambiente
from src.agentes.adapters.rag_pacote import BuscadorArtemisRag
from src.agentes.adapters.rastreio import (
    AMBIENTES_DA_API,
    LangfuseRastreador,
    criar_rastreador,
    rastrear_para_api,
    scores_do_resultado,
)
from src.agentes.adapters.salarios_rais import ConsultaRais
from src.agentes.application.curriculo import AnalistaDeCurriculo, analisar_curriculo
from src.agentes.application.grafo import TEMA_IGUALDADE, Estado, construir_grafo
from src.agentes.application.portas import ConsultaSalarial, FonteIndisponivel, RastreadorNulo
from src.agentes.demo import carregar_ambiente
from src.agentes.domain.guardrail import verificar_entrada
from src.agentes.domain.leitura import modo_de_ambiente
from src.agentes.domain.modelos import Lembranca
from src.agentes.domain.oferta import MSG_RECUSA_DA_OFERTA, resolver_resposta_a_oferta
from src.agentes.domain.perfil import ESCOLARIDADES
from src.agentes.domain.resposta import cortar_resposta

MAX_CORPO = 256 * 1024
MAX_RESPOSTA = 20_000
MAX_SIMULTANEOS = 4
TOKEN_MINIMO = 16
ESPERA_AQUECIMENTO_S = 30  # o classificador já tem o limite de 8 s; isto só protege a subida
LLM_LIMITE_S = 20  # o backend desiste em 60 s e a Validação pode pedir um segundo rascunho
MAX_OCUPACOES = 5
UFS_DA_FAIXA = frozenset("AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO BR".split())
CBO_FAMILIA = re.compile(r"[0-9]{4}")

log = logging.getLogger(__name__)


def _sem_nul(texto: str) -> str:
    if "\x00" in texto:
        raise ValueError("caractere inválido")
    return texto


Texto = Annotated[str, AfterValidator(_sem_nul)]


class _Contrato(BaseModel):
    """Espelha o `pedido` do schema: sem conversão de tipos, sem campo a mais e sem eco no erro."""

    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class _Troca(_Contrato):
    pergunta: Texto
    resposta: Texto


class _Lembranca(_Contrato):
    salario: bool
    direitos: bool
    cbo_familia: Annotated[Texto, Field(max_length=20)] | None
    cbo_familia_nome: Annotated[Texto, Field(max_length=200)] | None
    ocupacao: Annotated[Texto, Field(max_length=200)] | None
    uf: Annotated[Texto, Field(max_length=2)] | None
    pergunta_pendente: Literal["cargo", "uf", "cargo_uf"] | None = None  # lembranças antigas não têm
    salario_informado: Annotated[float, Field(gt=0, allow_inf_nan=False)] | None = None
    cbo: Annotated[str, Field(pattern=r"^[0-9]{6}$")] | None = None
    horas_semanais: Annotated[float, Field(ge=1, le=80, allow_inf_nan=False)] | None = None
    experiencia_anos: Annotated[float, Field(ge=0, le=60, allow_inf_nan=False)] | None = None
    escolaridade: Literal[ESCOLARIDADES] | None = None  # type: ignore[valid-type]


class _Curriculo(_Contrato):
    texto: Annotated[Texto, Field(min_length=1, max_length=30_000)]
    objetivo: Annotated[Texto, Field(max_length=300)] | None


class Pedido(_Contrato):
    pergunta: Annotated[Texto, Field(min_length=1, max_length=1000)]
    sessao: Annotated[Texto, Field(min_length=1, max_length=200)]
    historico: Annotated[list[_Troca], Field(max_length=3)]  # só as perguntas dela vão ao classificador
    lembranca: _Lembranca | None
    nome: Annotated[Texto, Field(max_length=80)] | None = None  # ainda não usado
    usuaria_ref: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = None
    curriculo: _Curriculo | None = None  # só a análise o lê; ao grafo vai só o booleano


Responder = Callable[[Pedido], "tuple[Estado, str | None] | dict[str, Any]"]


def _resposta_do_curriculo(pedido: Pedido, curriculo: _Curriculo, analista: AnalistaDeCurriculo | None,
                           rastreador: LangfuseRastreador | RastreadorNulo) -> dict[str, Any]:
    """Roda a análise do currículo anexado e monta a resposta; só o código da API vê o texto dele.

    `trace_id` fica None, como sempre foi nesta resposta: o trace do grafo não tem a análise (ela roda fora dele).
    """
    if curriculo.objetivo and curriculo.objetivo.strip():
        if (bloqueio := verificar_entrada(curriculo.objetivo)) is not None:
            return {"resposta": bloqueio, "aprovada": False, "bloqueada": True, "fora_de_escopo": False,
                    "lembranca": None, "trace_id": None, "passos": ["guardrail: objetivo bloqueado"]}
    analise = analisar_curriculo(analista, rastreador, pedido.pergunta, curriculo.texto, curriculo.objetivo)
    return {"resposta": cortar_resposta(_limpo(analise.texto), MAX_RESPOSTA), "aprovada": analise.aprovada,
            "bloqueada": False, "fora_de_escopo": False, "lembranca": None, "trace_id": None,
            "passos": [analise.passo]}


def responder_com_grafo(grafo: Any, rastreador: LangfuseRastreador | RastreadorNulo, contexto: dict[str, str],
                        analista: AnalistaDeCurriculo | None = None) -> Responder:
    def responder(pedido: Pedido) -> tuple[Estado, str | None] | dict[str, Any]:
        pergunta = pedido.pergunta
        # "sim"/"não" depois de uma oferta da Artemis: só a última resposta do histórico, sem estado novo
        ultima = pedido.historico[-1].resposta if pedido.historico else None
        decisao = resolver_resposta_a_oferta(pergunta, ultima)
        if decisao and decisao[0] == "recusa":
            return {"resposta": MSG_RECUSA_DA_OFERTA, "aprovada": True, "bloqueada": False, "fora_de_escopo": False,
                    "lembranca": None, "trace_id": None, "passos": []}
        if decisao:
            pergunta = decisao[1]
        lembranca = None
        if pedido.lembranca:
            campos = pedido.lembranca.model_dump()
            lembranca = Lembranca(**{**campos, "uf": campos["uf"] or "BR"})
        anteriores = [troca.pergunta for troca in pedido.historico]  # só as dela; o grafo guarda as últimas
        estado, trace_id = rastrear_para_api(rastreador, grafo, pergunta, contexto, sessao=pedido.sessao,
                                             lembranca=lembranca, usuaria_ref=pedido.usuaria_ref,
                                             historico=anteriores, tem_curriculo=pedido.curriculo is not None)
        if pedido.curriculo is not None and not estado.get("bloqueio") and estado.get("destino") == "curriculo":
            return _resposta_do_curriculo(pedido, pedido.curriculo, analista, rastreador)
        return estado, trace_id

    return responder


def _limpo(texto: str) -> str:
    """O Postgres do backend não guarda NUL nem surrogate solto, e o contrato os recusa."""
    return texto.replace("\x00", "").encode("utf-8", "ignore").decode("utf-8")


CAMPOS_ESTENDIDOS = ("pergunta_pendente", "salario_informado", "cbo", "horas_semanais", "experiencia_anos",
                     "escolaridade")


def _lembranca_do_contrato(lembranca: Lembranca | None, estendida: bool) -> dict[str, Any] | None:
    """Sem `estendida`, os campos novos ficam de fora: o backend atual recusa chave que ele não conhece."""
    if not lembranca:
        return None
    campos = asdict(lembranca)
    return campos if estendida else {k: v for k, v in campos.items() if k not in CAMPOS_ESTENDIDOS}


def _resposta(estado: Estado, trace_id: str | None, lembranca_estendida: bool = False) -> dict[str, Any]:
    scores = {nome: valor for nome, valor, _ in scores_do_resultado(estado)}
    texto = cortar_resposta(_limpo(estado["resposta_final"]), MAX_RESPOSTA)
    if not texto.strip():
        raise ValueError("resposta vazia")
    return {
        "resposta": texto,
        "aprovada": bool(scores["validacao_aprovada"]),
        "bloqueada": bool(scores["bloqueada"]),
        "fora_de_escopo": bool(scores["fora_de_escopo"]),
        "lembranca": _lembranca_do_contrato(estado.get("lembranca_nova"), lembranca_estendida),
        "trace_id": trace_id,
        "passos": [_limpo(passo) for passo in estado.get("passos", [])],
    }


def criar_app(responder: Responder, token: str, *, saude: dict[str, bool], max_simultaneos: int = MAX_SIMULTANEOS,
              ao_desligar: Callable[[], None] | None = None, lembranca_estendida: bool = False,
              mercado: ConsultaSalarial | None = None) -> FastAPI:
    if len(token) < TOKEN_MINIMO:
        raise RuntimeError(f"ARTEMIS_AGENTS_TOKEN precisa de pelo menos {TOKEN_MINIMO} caracteres")

    @asynccontextmanager
    async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
        yield
        if ao_desligar:
            ao_desligar()

    app = FastAPI(title="Artemis agentes", version="1", docs_url=None, redoc_url=None, openapi_url=None,
                  lifespan=ciclo_de_vida)
    vagas = threading.BoundedSemaphore(max_simultaneos)

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {"status": "ok", **saude}

    def exigir_token(request: Request) -> None:
        autorizacao = request.headers.get("authorization", "")
        if not secrets.compare_digest(autorizacao.encode(), f"Bearer {token}".encode()):
            raise HTTPException(401, "token inválido")

    def parametros(request: Request, *nomes: str) -> list[str]:
        """Os parâmetros pedidos, sem sobra: um `salario` na URL, por exemplo, é recusado."""
        exigir_token(request)
        if mercado is None:
            raise HTTPException(503, "consulta salarial indisponível")
        consulta = request.query_params
        if set(consulta) - set(nomes) or any(nome not in consulta for nome in nomes):
            raise HTTPException(422, "pedido inválido")
        return [consulta[nome].strip() for nome in nomes]

    @app.get("/v1/mercado/ocupacoes")
    async def ocupacoes(request: Request) -> dict[str, Any]:
        [termo] = parametros(request, "termo")
        if not 2 <= len(termo) <= 60 or "\x00" in termo:
            raise HTTPException(422, "pedido inválido")
        achadas = await run_in_threadpool(mercado.buscar_ocupacao, termo)
        campos = ("cbo", "cbo_nome", "cbo_familia", "cbo_familia_nome")
        return {"ocupacoes": [{campo: str(achada[campo]) for campo in campos} for achada in achadas[:MAX_OCUPACOES]]}

    @app.get("/v1/mercado/faixa")
    async def faixa(request: Request) -> dict[str, Any]:
        cbo_familia, uf = parametros(request, "cbo_familia", "uf")
        uf = uf.upper()
        if not CBO_FAMILIA.fullmatch(cbo_familia) or uf not in UFS_DA_FAIXA:
            raise HTTPException(422, "pedido inválido")
        dados = await run_in_threadpool(mercado.consultar, cbo_familia, uf, None)
        return {chave: valor for chave, valor in dados.items() if chave != "salario_informado"}

    @app.post("/v1/responder")
    async def responder_pergunta(request: Request) -> dict[str, Any]:
        exigir_token(request)
        if not vagas.acquire(blocking=False):  # antes de ler o corpo: nada se acumula na memória
            raise HTTPException(503, "agentes ocupados, tente de novo", headers={"Retry-After": "10"})
        try:
            corpo = bytearray()
            async for bloco in request.stream():
                corpo += bloco
                if len(corpo) > MAX_CORPO:
                    raise HTTPException(413, "pedido grande demais")
            try:
                pedido = Pedido.model_validate_json(bytes(corpo))
            except ValidationError:
                raise HTTPException(422, "pedido inválido") from None
            try:
                resultado = await run_in_threadpool(responder, pedido)
                return resultado if isinstance(resultado, dict) else _resposta(*resultado, lembranca_estendida)
            except Exception as erro:  # a mensagem pode citar a pergunta: só o tipo vai para o log
                log.error("Falha ao responder: %s", type(erro).__name__)
                raise HTTPException(500, "erro interno") from None
        finally:
            vagas.release()

    return app


def _rag_responde(buscador: BuscadorArtemisRag) -> bool:
    """Busca de aquecimento: a primeira carrega o modelo (~20 s), que não deve cair na primeira pergunta."""
    try:
        buscador.buscar(TEMA_IGUALDADE, 1)
    except FonteIndisponivel as erro:
        log.warning("RAG indisponível na partida: %s", erro)
        return False
    except Exception as erro:  # sobe mesmo assim: as perguntas de salário não dependem do RAG
        log.warning("RAG indisponível na partida: %s", type(erro).__name__)
        return False
    return True


def _aquecer_classificador(classificador: Any) -> bool:
    """Primeira chamada na subida: a conexão fria e o prompt do Langfuse levam ~10 s, acima do limite de 8 s.

    Nunca levanta; o log leva só o tipo do erro. A espera máxima é `ESPERA_AQUECIMENTO_S`.
    """
    resultado: list[bool] = []

    def chamar() -> None:
        try:
            resultado.append(classificador.classificar("oi", [], None) is not None)
        except Exception as erro:  # a mensagem pode citar texto: só o tipo vai para o log
            log.warning("Classificador de intenção indisponível na partida: %s", type(erro).__name__)

    fio = threading.Thread(target=chamar, daemon=True)
    fio.start()
    fio.join(ESPERA_AQUECIMENTO_S)
    return bool(resultado and resultado[0])


def montar_app() -> FastAPI:
    carregar_ambiente()
    token = os.getenv("ARTEMIS_AGENTS_TOKEN", "")
    rastreador = criar_rastreador(aceitos=AMBIENTES_DA_API)  # antes do redator: define o ambiente do Langfuse
    redator = redator_de_ambiente(timeout=LLM_LIMITE_S, tentativas_extras=0)
    buscador = BuscadorArtemisRag.de_ambiente()
    modo = modo_de_ambiente(os.getenv("INTENCAO_LLM"))
    classificador = classificador_de_ambiente(modo)
    if classificador is not None:
        _aquecer_classificador(classificador)
    consulta = ConsultaRais()
    estimador = EstimadorModelo.de_ambiente()  # None sem o pacote do modelo: respostas só com a RAIS
    grafo = construir_grafo(buscador, consulta, redator, rastreador, classificador=classificador, modo=modo,
                            estimador=estimador)
    usa_llm = not isinstance(redator, RedatorPadrao)
    contexto = {
        "interface": "api",
        "redator": type(redator).__name__,
        "modelo": os.getenv("LLM_MODEL", "") if usa_llm else "rascunho-padrao",
        "rag": "pacote-parcial" if buscador.parcial else "pacote",
        "prompt_label": os.getenv("LANGFUSE_PROMPT_LABEL", "production"),
        "intencao_modo": modo,
    }
    rastreio = isinstance(rastreador, LangfuseRastreador)
    saude = {"rag": _rag_responde(buscador), "llm": usa_llm, "rastreio": rastreio,
             "modelo_faixa": estimador is not None}
    analista = analista_de_ambiente(timeout=LLM_LIMITE_S)
    # só ligar depois que o backend aceitar `pergunta_pendente` e `salario_informado` na lembrança
    ligada = os.getenv("ARTEMIS_LEMBRANCA_ESTENDIDA", "").strip().lower()
    lembranca_estendida = ligada in ("1", "true", "sim", "yes", "on")
    return criar_app(responder_com_grafo(grafo, rastreador, contexto, analista), token, saude=saude,
                     ao_desligar=rastreador.cliente.flush if rastreio else None,
                     lembranca_estendida=lembranca_estendida, mercado=consulta)


def __getattr__(nome: str):  # `uvicorn src.agentes.adapters.api:app` monta a app só quando é pedida
    if nome == "app":
        return montar_app()
    raise AttributeError(nome)
