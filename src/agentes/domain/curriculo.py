"""Análise de currículo: quando a pergunta é sobre ele, o que é aceito do LLM e como vira resposta.

O LLM só propõe. O código confere que cada competência aponta um trecho que existe de verdade no currículo e
descarta o resto, o que vale contra invenção e contra instrução escondida no texto.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from src.agentes.domain.intencao import interpretar

MAX_COMPETENCIAS = 12
MAX_ITENS = 5
MAX_NOME, MAX_EVIDENCIA, MAX_ITEM = 100, 500, 300

MSG_INDISPONIVEL = "Não consigo analisar o seu currículo agora. Tente de novo daqui a pouco."
MSG_SEM_EVIDENCIA = (
    "Não encontrei no seu currículo trechos que sustentem uma análise com segurança. "
    "Confira se o texto foi lido direito em \"Meu currículo\"."
)

_CITA_CURRICULO = re.compile(r"\b(curr[ií]culo|cv)\b", re.IGNORECASE)
_SOBRE_O_PERFIL = re.compile(
    r"\b(compet[êe]ncias?|habilidades?|pontos?\s+fortes?|meu\s+perfil|lacunas?|minhas?\s+experi[êe]ncias?)\b",
    re.IGNORECASE,
)
# O que falta, o que melhorar, o que eu preciso: com isso, falar do perfil é pedir a análise mesmo citando salário.
_LACUNA_OU_MELHORIA = re.compile(
    r"\b(falta|faltam|faltando|melhor(?:ar|ia|ias|es)|preciso\s+(?:desenvolver|melhorar|aprender))\b", re.IGNORECASE)
# Link ou marcação de link: bloqueado também em evidências literais contra injeção/phishing.
_LINK = re.compile(r"https?://|www\.|\]\(", re.IGNORECASE)
# Link, marcação de link, valor ou percentual em texto livre: não vieram de dado conferido.
_NAO_CONFERIVEL = re.compile(rf"{_LINK.pattern}|R\$|\d\s?%|\breais\b", re.IGNORECASE)


@dataclass(frozen=True)
class Competencia:
    nome: str
    evidencia: str
    inferida: bool


@dataclass(frozen=True)
class Analise:
    competencias: tuple[Competencia, ...]
    pontos_fortes: tuple[str, ...]
    lacunas: tuple[str, ...]
    sugestoes: tuple[str, ...]


def pede_analise(pergunta: str) -> bool:
    """Cita o currículo, ou fala do perfil sem ser pergunta de salário ou de direitos.

    Pergunta de salário que pede o que falta ou melhorar no perfil ("o que falta de competências para ganhar
    mais?") também vale; salário puro e direitos continuam fora.
    """
    if _CITA_CURRICULO.search(pergunta):
        return True
    if not _SOBRE_O_PERFIL.search(pergunta):
        return False
    intencao = interpretar(pergunta)
    if intencao.fora_de_escopo:
        return True
    return not intencao.direitos and bool(_LACUNA_OU_MELHORIA.search(pergunta))


def _limpo(texto: object, maximo: int) -> str:
    return " ".join(texto.split())[:maximo] if isinstance(texto, str) else ""


def _chave(texto: str) -> str:
    return " ".join(texto.split()).casefold().strip(" .;:,")


def _itens(valor: object) -> tuple[str, ...]:
    if not isinstance(valor, list):
        return ()
    limpos = (_limpo(item, MAX_ITEM) for item in valor)
    return tuple(i for i in limpos if i and not _NAO_CONFERIVEL.search(i))[:MAX_ITENS]


def interpretar_saida(saida: str, curriculo: str) -> Analise | None:
    """None se a saída não é o JSON pedido. Competência sem trecho literal no currículo é descartada."""
    try:
        dados = json.loads(saida.strip().removeprefix("```json").removeprefix("```").removesuffix("```"))
        propostas = dados["competencias"]
        if not isinstance(propostas, list):
            return None
    except (ValueError, TypeError, KeyError, RecursionError):
        return None
    original = _chave(curriculo)
    competencias: list[Competencia] = []
    for proposta in propostas:
        if not isinstance(proposta, dict):
            continue
        nome = _limpo(proposta.get("nome"), MAX_NOME)
        evidencia = _limpo(proposta.get("evidencia"), MAX_EVIDENCIA)
        if (
            nome
            and len(_chave(evidencia)) >= 3
            and _chave(evidencia) in original
            and not _NAO_CONFERIVEL.search(nome)
            and not _LINK.search(evidencia)
        ):
            competencias.append(Competencia(nome, evidencia, proposta.get("tipo") != "escrito"))
    return Analise(tuple(competencias[:MAX_COMPETENCIAS]), _itens(dados.get("pontos_fortes")),
                   _itens(dados.get("lacunas")), _itens(dados.get("sugestoes")))


def formatar_analise(analise: Analise) -> str:
    linhas = [
        f"- **{c.nome}**{' (inferência)' if c.inferida else ''}: \"{c.evidencia}\"" for c in analise.competencias
    ]
    secoes = ["**Competências e o trecho do seu currículo que mostra cada uma**\n" + "\n".join(linhas)]
    for titulo, itens in (("Pontos fortes", analise.pontos_fortes), ("O que pode estar faltando", analise.lacunas),
                          ("Sugestões", analise.sugestoes)):
        if itens:
            secoes.append(f"**{titulo}**\n" + "\n".join(f"- {item}" for item in itens))
    secoes.append("Os trechos foram conferidos no seu texto. O restante é interpretação da Artemis: confira antes "
                  "de usar.")
    return "\n\n".join(secoes)
