"""Resposta final, formatada pelo Orquestrador (sem agente de Comunicação e sem chamada extra ao LLM)."""

from __future__ import annotations

from src.agentes.domain.formatacao import brl
from src.agentes.domain.modelos import DadosSalariais, Evidencia, Intencao
from src.agentes.domain.validacao import CITACAO

MSG_FORA_DE_ESCOPO = (
    "Por enquanto eu respondo sobre salário em carreiras STEM, com dados da RAIS, e sobre seus direitos no trabalho, "
    "como a igualdade salarial. Você pode perguntar, por exemplo: \"Quanto ganha uma analista de sistemas no DF e "
    "quais são meus direitos?\""
)

_PERGUNTA_DE_CARGO = "Para te ajudar com o salário, me conta: qual é o seu cargo e em que estado você trabalha?"
_PEDIDO_DE_SALARIO = " Se quiser, diga também quanto você ganha hoje."


MSG_CARGO_NAO_ENCONTRADO = (
    "Não encontrei esse cargo entre as ocupações que eu consulto. Pode me dizer outro nome para ele ou a área em que "
    "você atua, como dados, engenharia ou sistemas? Se quiser, diga também o estado."
)


def mensagem_de_pergunta(salario_conhecido: bool, cargo_dito: bool = False) -> str:
    """Texto fixo (aprovado em 03/12) para quando falta o cargo ou ele não está na base.

    Cargo dito e não encontrado pergunta de volta, sem repetir o texto da usuária. Cargo não dito pede cargo e estado
    (e o salário, só se ainda não o conhecemos).
    """
    if cargo_dito:
        return MSG_CARGO_NAO_ENCONTRADO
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


# Perguntas sugeridas ao fim da resposta (lista fechada: a Artemis sabe responder as duas).
SUGESTAO_APOS_SALARIO = "O que a lei diz sobre receber menos que um colega na mesma função?"
SUGESTAO_APOS_DIREITOS = "Quanto se ganha na minha área?"
_MARCA_CONSIDEREI = "**Considerei:**"
_MARCA_SUGESTAO = "**Que tal perguntar:**"


def linha_considerei(grupo: str, uf: str, salario_informado: float | None, *, estado_pedido: bool = False) -> str:
    """O que a Artemis entendeu: grupo da CBO, local e salário. Só usa dados da consulta, nunca o texto da usuária."""
    brasil = uf == "BR"
    partes = [grupo.lower(), "Brasil" if brasil else uf]
    if salario_informado is not None:
        partes.append(f"salário de {brl(salario_informado)}")
    linha = f"{_MARCA_CONSIDEREI} {' · '.join(partes)}."
    return linha + " Me diga o seu estado e eu refino." if brasil and not estado_pedido else linha


def sugestao_de_pergunta(salario: bool, direitos: bool) -> str | None:
    """Próxima pergunta sugerida; resposta mista ou fora desses casos não sugere nada."""
    if salario and not direitos:
        return SUGESTAO_APOS_SALARIO
    if direitos and not salario:
        return SUGESTAO_APOS_DIREITOS
    return None


def formatar_resposta(
    rascunho: str, evidencias: list[Evidencia], dados: DadosSalariais | None, *, contexto: Intencao | None = None
) -> str:
    """Texto aprovado pela Validação, sem alteração, com Considerei, limites, fontes e a sugestão (se `contexto`)."""
    secoes = [rascunho.strip()]
    if contexto and contexto.salario and dados and dados.get("suficiente"):
        informado = (dados.get("salario_informado") or {}).get("valor")
        secoes.append(linha_considerei(dados["cbo_familia_nome"], dados["uf_usada"], informado,
                                       estado_pedido=dados.get("uf_pedida", "BR") != "BR"))
    if dados and dados.get("avisos") and "[RAIS]" in rascunho:
        secoes.append("**Limites dos dados**\n" + "\n".join(f"- {aviso}" for aviso in dados["avisos"]))
    fontes = _fontes(rascunho, evidencias, dados)
    if fontes:
        secoes.append("**Fontes**\n" + "\n".join(fontes))
    sugestao = sugestao_de_pergunta(contexto.salario, contexto.direitos) if contexto else None
    if sugestao:
        secoes.append(f"{_MARCA_SUGESTAO} “{sugestao}”")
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


_SECOES_FINAIS = (f"\n\n{_MARCA_CONSIDEREI}", "\n\n**Limites dos dados**", "\n\n**Fontes**", f"\n\n{_MARCA_SUGESTAO}")


def cortar_resposta(texto: str, limite: int) -> str:
    """Encurta o corpo para caber no limite, sem perder os limites dos dados nem as fontes."""
    if len(texto) <= limite:
        return texto
    # rfind: as seções que o Orquestrador anexou são as últimas, mesmo que o rascunho imite o título.
    inicios = [posicao for marca in _SECOES_FINAIS if (posicao := texto.rfind(marca)) >= 0]
    final = texto[min(inicios):] if inicios else ""
    sobra = limite - len(final) - 1
    return texto[:sobra] + "…" + final if sobra > 0 else texto[:limite]
