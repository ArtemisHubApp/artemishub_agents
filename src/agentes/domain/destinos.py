"""Tabela de destinos do Orquestrador: função pura que decide para onde a leitura da pergunta vai."""

from __future__ import annotations

from typing import Literal

from src.agentes.domain.leitura import Leitura

Destino = Literal[
    "consulta", "curriculo", "anexar_curriculo", "negociacao", "perguntar", "fora_de_escopo"
]

# Textos provisórios: aguardam a aprovação da dona do produto.
MSG_ANEXAR_CURRICULO = (
    'Para analisar o seu currículo, anexe-o em "Meu currículo" e me pergunte de novo.'
)
MSG_NEGOCIACAO_INDISPONIVEL = (
    "A simulação de negociação ainda não está disponível por aqui. Enquanto isso, posso "
    "mostrar o que a RAIS diz sobre o salário da sua área e orientar sobre os seus direitos."
)


def decidir_destino(
    leitura: Leitura, *, tem_curriculo: bool, cargo_reconhecido: bool
) -> Destino:
    """O primeiro destino que valer, na ordem: currículo, negociação, salário/direitos."""
    assuntos = leitura.assuntos
    if "curriculo" in assuntos:
        return "curriculo" if tem_curriculo else "anexar_curriculo"
    if "negociacao" in assuntos:
        return "negociacao"
    if "salario" in assuntos and not cargo_reconhecido and "direitos" not in assuntos:
        return "perguntar"
    if "salario" in assuntos or "direitos" in assuntos:
        return "consulta"
    return "fora_de_escopo"
