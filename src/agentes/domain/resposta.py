"""Resposta final, formatada pelo Orquestrador (sem agente de Comunicação e sem chamada extra ao LLM)."""

from __future__ import annotations

from src.agentes.domain.modelos import DadosSalariais, Evidencia
from src.agentes.domain.validacao import CITACAO

MSG_FORA_DE_ESCOPO = (
    "Por enquanto eu respondo sobre salário em carreiras STEM, com dados da RAIS, e sobre seus direitos no trabalho, "
    "como a igualdade salarial. Você pode perguntar, por exemplo: \"Quanto ganha uma analista de sistemas no DF e "
    "quais são meus direitos?\""
)

_PERGUNTA_DE_CARGO = "Para te ajudar com o salário, me conta: qual é o seu cargo e em que estado você trabalha?"
_PEDIDO_DE_SALARIO = " Se quiser, diga também quanto você ganha hoje."


def mensagem_de_pergunta(salario_conhecido: bool) -> str:
    """Texto fixo (aprovado em 03/12) para quando falta o cargo; só pede o salário se ainda não o conhecemos."""
    return _PERGUNTA_DE_CARGO if salario_conhecido else _PERGUNTA_DE_CARGO + _PEDIDO_DE_SALARIO


def _referencia(evidencia: Evidencia) -> str:
    partes = [evidencia.titulo]
    if evidencia.artigo:
        partes.append(evidencia.artigo)
    if evidencia.pagina:
        partes.append(f"página {evidencia.pagina}")
    return f"{evidencia.id}: {', '.join(partes)}. {evidencia.url}"


def _fontes(texto: str, evidencias: list[Evidencia], dados: DadosSalariais | None) -> list[str]:
    citadas = {c.replace("  ", " ") for c in CITACAO.findall(texto)}
    linhas = [f"- {_referencia(e)}" for e in evidencias if e.id in citadas]
    if "RAIS" in citadas and dados:
        linhas.append(f"- RAIS: {dados['fonte']}, {dados['ano']}.")
    return linhas


def formatar_resposta(rascunho: str, evidencias: list[Evidencia], dados: DadosSalariais | None) -> str:
    """Texto aprovado pela Validação, sem alteração, seguido dos limites dos dados e das fontes citadas."""
    secoes = [rascunho.strip()]
    if dados and dados.get("avisos") and "[RAIS]" in rascunho:
        secoes.append("**Limites dos dados**\n" + "\n".join(f"- {aviso}" for aviso in dados["avisos"]))
    fontes = _fontes(rascunho, evidencias, dados)
    if fontes:
        secoes.append("**Fontes**\n" + "\n".join(fontes))
    return "\n\n".join(secoes)


def formatar_abstencao(evidencias: list[Evidencia], dados: DadosSalariais | None) -> str:
    """Quando a Validação reprova duas vezes: avisa e mostra o que foi encontrado.

    O motivo da reprovação não entra no texto, porque pode repetir o número ou a fonte inventada;
    ele fica no estado (`validacao`) e no rastreio.
    """
    secoes = [
        "Não consegui confirmar todas as informações com segurança. "
        "Para não te passar nada errado, preferi não montar a resposta."
    ]
    encontrado = [f"- {_referencia(e)}" for e in evidencias]
    if dados and dados.get("suficiente"):
        encontrado.append(f"- RAIS: {dados['fonte']}, {dados['ano']}.")
    if encontrado:
        secoes.append("**O que encontrei para você conferir**\n" + "\n".join(encontrado))
    return "\n\n".join(secoes)


_SECOES_FINAIS = ("\n\n**Limites dos dados**", "\n\n**Fontes**")


def cortar_resposta(texto: str, limite: int) -> str:
    """Encurta o corpo para caber no limite, sem perder os limites dos dados nem as fontes."""
    if len(texto) <= limite:
        return texto
    # rfind: as seções que o Orquestrador anexou são as últimas, mesmo que o rascunho imite o título.
    inicios = [posicao for marca in _SECOES_FINAIS if (posicao := texto.rfind(marca)) >= 0]
    final = texto[min(inicios):] if inicios else ""
    sobra = limite - len(final) - 1
    return texto[:sobra] + "…" + final if sobra > 0 else texto[:limite]
