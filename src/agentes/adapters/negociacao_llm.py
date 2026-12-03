"""Adaptadores LLM + Langfuse para a simulação de negociação salarial (RF-09).

Os textos dos prompts ficam exclusivamente no Langfuse (`artemis/negociacao-recrutador` e
`artemis/negociacao-feedback`). Sem Langfuse ou LLM configurados, o simulador informa
indisponibilidade em vez de gerar negociação ou avaliação fictícia.
"""

from __future__ import annotations

import html
import logging
import os
import re
import unicodedata
from typing import Any

from langchain_core.runnables.config import patch_config
from pydantic import BaseModel, Field

from src.agentes.adapters.llm import FontePrompt, PromptLangfuse, prompt_template
from src.agentes.domain.negociacao import (
    MSG_AVALIACAO_INDISPONIVEL,
    MSG_TURNO_NEUTRO,
    STATUS_VALIDOS,
    ContextoNegociacao,
    MensagemNegociacao,
    SimuladorIndisponivel,
    StatusNegociacao,
    TurnoNegociador,
    formatar_reais,
)

NOME_PROMPT_NEGOCIADOR = "artemis/negociacao-recrutador"
NOME_PROMPT_FEEDBACK = "artemis/negociacao-feedback"
NOME_GERACAO_NEGOCIADOR = "negociar-turno"
NOME_GERACAO_FEEDBACK = "negociar-feedback"

MAX_CHARS_FALA = 600
MAX_CHARS_CARGO = 80
MAX_CHARS_RESPOSTA = 2000
MAX_FALAS_HISTORICO = 20
MAX_CHARS_HISTORICO = 6000

UFS_VALIDAS: frozenset[str] = frozenset({
    "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT",
    "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO",
})

_RE_ROTULO_INICIO = re.compile(r"^(Recrutador|Usu[áa]ria|User|Human|System|Assistant)\s*:", re.IGNORECASE)
_RE_FALA_USUARIA = re.compile(r"^\s*(Usu[áa]ria|User|Human)\s*:", re.IGNORECASE)

log = logging.getLogger(__name__)


class SaidaEstruturadaNegociador(BaseModel):
    """Esquema de saída estruturada exigido do modelo a cada turno do recrutador."""

    resposta_recrutador: str = Field(description="Fala do recrutador exibida para a usuária.")
    status_negociacao: StatusNegociacao = Field(
        description="Estado atual: em_andamento, acordo_fechado, impasse ou encerrado_pela_usuaria."
    )


def validar_uf(uf: str) -> str:
    """Aceita apenas as 27 siglas oficiais de UF do Brasil; qualquer outra entrada vira `BR`."""
    limpa = unicodedata.normalize("NFKC", str(uf or "")).strip().upper()
    return limpa if len(limpa) == 2 and limpa.isascii() and limpa in UFS_VALIDAS else "BR"


def higienizar_texto(texto: str, limite: int, trocar_rotulos: bool = False) -> str:
    """Normaliza, remove controle/invisíveis, achata quebras de linha, escapa XML e trunca."""
    normalizado = unicodedata.normalize("NFKC", str(texto or ""))
    sem_quebras = normalizado.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    sem_controle = "".join(ch for ch in sem_quebras if unicodedata.category(ch) not in ("Cc", "Cf"))
    colapsado = " ".join(sem_controle.split())
    if trocar_rotulos:
        colapsado = _RE_ROTULO_INICIO.sub(r"\1 -", colapsado)
    escapado = html.escape(colapsado, quote=False)
    return escapado[:limite]


def formatar_historico_xml(historico: list[MensagemNegociacao]) -> str:
    """Delimita cada fala em `<fala n="..." autora="...">...</fala>` com limites de quantidade e tamanho."""
    if not historico:
        return "(início da simulação)"
    recorte = historico[-MAX_FALAS_HISTORICO:]
    inicio_n = max(1, len(historico) - len(recorte) + 1)
    linhas: list[str] = []
    for idx, msg in enumerate(recorte, start=inicio_n):
        autora = "recrutador" if msg.papel == "recrutador" else "usuaria"
        conteudo = higienizar_texto(msg.conteudo, limite=MAX_CHARS_FALA, trocar_rotulos=True)
        linhas.append(f'<fala n="{idx}" autora="{autora}">{conteudo}</fala>')

    resultado: list[str] = []
    total = 0
    for linha in reversed(linhas):
        custo = len(linha) + (1 if resultado else 0)
        if total + custo > MAX_CHARS_HISTORICO and resultado:
            break
        resultado.append(linha)
        total += custo
    return "\n".join(reversed(resultado))


def _variaveis_comuns(contexto: ContextoNegociacao, historico: list[MensagemNegociacao]) -> dict[str, str]:
    ref = contexto.referencia
    referencia_txt = (
        f"piso {formatar_reais(ref.piso)}, mediana {formatar_reais(ref.mediana)}, "
        f"teto {formatar_reais(ref.teto)} ({ref.fonte}, {validar_uf(ref.uf)})"
        if ref
        else "não disponível"
    )
    cargo_limpo = higienizar_texto(contexto.cargo, limite=MAX_CHARS_CARGO) or "Profissional"
    return {
        "cenario": contexto.cenario,
        "perfil_recrutador": contexto.perfil,
        "cargo": cargo_limpo,
        "uf": validar_uf(contexto.uf),
        "referencia_salarial": referencia_txt,
        "salario_alvo": formatar_reais(contexto.salario_alvo) if contexto.salario_alvo else "não informado",
        "historico": formatar_historico_xml(historico),
    }


def _limpar_resposta_recrutador(texto: str) -> str:
    linhas_validas: list[str] = []
    for linha in texto.splitlines():
        if _RE_FALA_USUARIA.match(linha):
            break
        linhas_validas.append(linha)
    limpa = "\n".join(linhas_validas).strip()
    return limpa[:MAX_CHARS_RESPOSTA].strip()


class NegociadorGemini:
    """Conduz cada turno da negociação com Structured Output e prompt do Langfuse."""

    def __init__(self, modelo: Any, prompts: FontePrompt) -> None:
        self._modelo = modelo
        self._prompts = prompts

    def responder(
        self,
        contexto: ContextoNegociacao,
        historico: list[MensagemNegociacao],
        config: Any = None,
    ) -> TurnoNegociador:
        try:
            prompt = self._prompts.obter()
        except Exception as erro:
            log.warning("Prompt %s indisponível (%s).", NOME_PROMPT_NEGOCIADOR, type(erro).__name__)
            raise SimuladorIndisponivel("Prompt de negociação indisponível no Langfuse.") from erro

        modelo_estruturado = self._modelo.with_structured_output(SaidaEstruturadaNegociador)
        cadeia = prompt_template(prompt) | modelo_estruturado.with_config(run_name=NOME_GERACAO_NEGOCIADOR)
        try:
            saida = cadeia.invoke(_variaveis_comuns(contexto, historico), config=patch_config(config))
        except Exception as erro:
            log.warning("Falha ao gerar turno do negociador (%s).", type(erro).__name__)
            return TurnoNegociador(resposta_recrutador=MSG_TURNO_NEUTRO, status_negociacao="em_andamento")

        if saida is None:
            return TurnoNegociador(resposta_recrutador=MSG_TURNO_NEUTRO, status_negociacao="em_andamento")
        texto_bruto = getattr(saida, "resposta_recrutador", None)
        status = getattr(saida, "status_negociacao", None)
        if not isinstance(texto_bruto, str) or status not in STATUS_VALIDOS:
            return TurnoNegociador(resposta_recrutador=MSG_TURNO_NEUTRO, status_negociacao="em_andamento")
        texto_limpo = _limpar_resposta_recrutador(texto_bruto)
        if not texto_limpo:
            return TurnoNegociador(resposta_recrutador=MSG_TURNO_NEUTRO, status_negociacao="em_andamento")
        return TurnoNegociador(resposta_recrutador=texto_limpo, status_negociacao=status)


class AvaliadorGemini:
    """Gera o diagnóstico final em 4 blocos usando o prompt do Langfuse."""

    def __init__(self, modelo: Any, prompts: FontePrompt) -> None:
        self._modelo = modelo
        self._prompts = prompts

    def avaliar(
        self,
        contexto: ContextoNegociacao,
        historico: list[MensagemNegociacao],
        status: StatusNegociacao,
        config: Any = None,
    ) -> str:
        try:
            prompt = self._prompts.obter()
        except Exception as erro:
            log.warning("Prompt %s indisponível (%s).", NOME_PROMPT_FEEDBACK, type(erro).__name__)
            return MSG_AVALIACAO_INDISPONIVEL
        cadeia = prompt_template(prompt) | self._modelo.with_config(run_name=NOME_GERACAO_FEEDBACK)
        variaveis = {**_variaveis_comuns(contexto, historico), "status_negociacao": status}
        try:
            resposta = cadeia.invoke(variaveis, config=patch_config(config))
        except Exception as erro:
            log.warning("Falha ao gerar avaliação final (%s).", type(erro).__name__)
            return MSG_AVALIACAO_INDISPONIVEL
        texto = getattr(resposta, "text", None)
        if not isinstance(texto, str) or not texto.strip():
            return MSG_AVALIACAO_INDISPONIVEL
        return texto.strip()


def negociacao_de_ambiente() -> tuple[NegociadorGemini, AvaliadorGemini] | None:
    """Cria negociador e avaliador com Gemini + Langfuse; retorna `None` se faltarem chaves."""
    chave, modelo = os.getenv("LLM_API_KEY"), os.getenv("LLM_MODEL")
    langfuse = os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")
    if not chave or not modelo or not langfuse:
        return None
    from langchain_openai import ChatOpenAI
    from langfuse import get_client

    llm = ChatOpenAI(
        model=modelo,
        api_key=chave,
        base_url=os.getenv("LLM_BASE_URL"),
        temperature=0.3,
        timeout=60,
        max_retries=1,
    )
    cliente_langfuse = get_client()
    return (
        NegociadorGemini(llm, PromptLangfuse(cliente_langfuse, nome=NOME_PROMPT_NEGOCIADOR)),
        AvaliadorGemini(llm, PromptLangfuse(cliente_langfuse, nome=NOME_PROMPT_FEEDBACK)),
    )
