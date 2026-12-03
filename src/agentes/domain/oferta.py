"""Sim e não depois de uma oferta da Artemis, sem guardar estado: só a última resposta do histórico conta."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from src.agentes.domain.resposta import OFERTA_APOS_DIREITOS, OFERTA_APOS_SALARIO

PERGUNTA_DE_DIREITOS = "O que a lei diz sobre receber menos que um colega na mesma função?"
PERGUNTA_DE_SALARIO = "Quanto se ganha na minha área?"
MSG_RECUSA_DA_OFERTA = "Tudo bem! Se mudar de ideia, é só me perguntar."  # rascunho: a dona do produto revisa

# Só o final exato da resposta conta; a oferta de salário leva à pergunta de direitos e vice-versa.
_PERGUNTA_DA_OFERTA = {OFERTA_APOS_SALARIO: PERGUNTA_DE_DIREITOS, OFERTA_APOS_DIREITOS: PERGUNTA_DE_SALARIO}
_AFIRMACOES = {"sim", "quero", "pode", "pode sim", "claro", "por favor", "com certeza", "ok", "aceito",
               "quero sim", "sim quero", "sim por favor", "sim pode", "claro que sim"}
_NEGATIVAS = {"nao", "agora nao", "nao precisa", "deixa pra la", "nao obrigada", "nao obrigado"}


def _normalizada(mensagem: str) -> str:
    texto = unicodedata.normalize("NFKD", mensagem).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texto).split())


def resolver_resposta_a_oferta(
    mensagem: str, ultima_resposta: str | None
) -> tuple[Literal["aceita", "recusa"], str | None] | None:
    """("aceita", pergunta oferecida), ("recusa", None) ou None quando não se aplica."""
    if not ultima_resposta:
        return None
    final = ultima_resposta.strip()
    pergunta = next((q for oferta, q in _PERGUNTA_DA_OFERTA.items() if final.endswith(oferta)), None)
    if pergunta is None:
        return None
    dita = _normalizada(mensagem)
    if dita in _AFIRMACOES:
        return "aceita", pergunta
    if dita in _NEGATIVAS:
        return "recusa", None
    return None
