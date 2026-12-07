"""Resposta final, formatada pelo Orquestrador (sem agente de Comunicação e sem chamada extra ao LLM)."""

from __future__ import annotations

import re
import unicodedata

from src.agentes.domain.formatacao import brl
from src.agentes.domain.guardrail import verificar_entrada
from src.agentes.domain.modelos import DadosSalariais, Evidencia, Intencao
from src.agentes.domain.perfil import ROTULO_ESCOLARIDADE, PerfilInformado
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
        if dados.get("faixa"):
            faixa = dados["faixa"]
            linhas.append(f"- Faixa para negociar: modelo do Artemis treinado com a {faixa['fonte']} "
                          f"(valores de {faixa['mes_referencia']}, corrigidos pelo IPCA).")
    return linhas


# Oferta em pergunta no fim da resposta (lista fechada: a Artemis sabe responder as duas; texto aprovado em 03/12).
OFERTA_APOS_SALARIO = "Quer que eu mostre o que a lei diz sobre receber menos que um colega na mesma função?"
OFERTA_APOS_DIREITOS = "Quer que eu mostre quanto se ganha na sua área?"
# Frase acolhedora padrão (aprovada em 03/12): vale quando o redator não manda a sua ou a dele não passa na conferência.
ACOLHIMENTO_PADRAO = (
    "Conhecer esse número ajuda na sua próxima conversa de salário ou reajuste. Cada trajetória profissional é "
    "única, e reconhecer o valor do próprio trabalho é um passo importante."
)
_MARCA_CONSIDEREI = "**Considerei:**"
_MARCA_OFERTA = "Quer que eu mostre"


_LINHA_ACOLHIMENTO = re.compile(r"^\s*[*_]*\s*acolhimento\s*[*_]*\s*:\s*[*_]*\s*(.*?)\s*$", re.IGNORECASE)
_PROIBIDAS = re.compile(
    r"\b(?:lei|leis|direit\w*|artigo\w*|obrigatori\w*|multa\w*|garant\w*|promet\w*|certeza|melhor\w*|pior\w*|"
    r"injust\w*|discrimin\w*|ilegal|legal|crime\w*|process\w*|justic\w*|tribunal|advogad\w*|demiss\w*|acima|"
    r"abaixo|media|mediana|rais|homens|mulheres|empresa\w*|dev\w*|precis\w*|exij\w*|sempre|nunca|cento|mil|milh\w*|"
    r"cpf|senha|acolhimento|fonte\w*|segundo|confirma\w*|comprova\w*|prova|ministerio|governo|salario\w*|valor|"
    r"mercado|pagar|pague|peca|mande|envie|digite|clique|acesse)\b"
)
# Só letras (com acento do português), espaço e , . ! ? - ; uma frase só, com o ponto final no fim.
_FRASE_PERMITIDA = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ ,\-]*[.!?]$")


def separar_acolhimento(rascunho: str) -> tuple[str, str | None]:
    """Tira do rascunho a última linha `ACOLHIMENTO: <frase>` (se for a última não vazia) e devolve a frase."""
    linhas = rascunho.rstrip().split("\n")
    achada = _LINHA_ACOLHIMENTO.match(linhas[-1]) if linhas and linhas[-1].strip() else None
    if not achada:
        return rascunho, None
    return "\n".join(linhas[:-1]).rstrip(), achada.group(1)


def acolhimento_valido(frase: str) -> bool:
    """Conferência rígida da frase do redator, que aparece sem citação: uma frase genérica e impessoal.

    Só letras, espaço e `, . ! ? -`; uma única frase de 20 a 120 caracteres, só a primeira letra maiúscula (sem nomes
    nem siglas) e nenhuma palavra de dado, lei, comando, fonte, dinheiro ou pedido de dado pessoal.
    """
    if frase != frase.strip() or not 20 <= len(frase) <= 120 or not _FRASE_PERMITIDA.match(frase):
        return False
    if not frase[0].isupper() or any(c.isupper() for c in frase[1:]):
        return False
    texto = unicodedata.normalize("NFKD", frase).encode("ascii", "ignore").decode().lower()
    return not _PROIBIDAS.search(texto) and verificar_entrada(frase) is None


_CONVITE = {"escolaridade": "a sua escolaridade", "experiencia": "há quanto tempo você atua na área"}


def linha_considerei(grupo: str, uf: str, salario_informado: float | None, *, estado_pedido: bool = False,
                     perfil: PerfilInformado | None = None, faltando: tuple[str, ...] = ()) -> str:
    """O que a Artemis entendeu: grupo da CBO, local, salário e perfil. Só usa dados já conferidos, nunca o texto dela.

    `faltando` (#54) é o que o modelo ainda precisa para a faixa do perfil: vira um convite, sem travar a conversa.
    """
    brasil = uf == "BR"
    partes = [grupo.lower(), "Brasil" if brasil else uf]
    if salario_informado is not None:
        partes.append(f"salário de {brl(salario_informado)}")
    if perfil and perfil.horas_semanais is not None:
        partes.append(f"{perfil.horas_semanais:g} h por semana".replace(".", ","))
    if perfil and perfil.experiencia_anos is not None:
        anos = perfil.experiencia_anos
        partes.append("sem experiência" if anos == 0 else f"{anos:g} {'ano' if anos == 1 else 'anos'} de experiência"
                      .replace(".", ","))
    if perfil and perfil.escolaridade is not None:
        partes.append(ROTULO_ESCOLARIDADE.get(perfil.escolaridade, perfil.escolaridade.replace("_", " ")))
    linha = f"{_MARCA_CONSIDEREI} {' · '.join(partes)}."
    if brasil and not estado_pedido:
        linha += " Me diga o seu estado e eu refino."
    pedir = [_CONVITE[f] for f in faltando if f in _CONVITE]
    if pedir:
        linha += f" Se me disser {' e '.join(pedir)}, eu calculo a faixa para negociar do seu perfil."
    return linha


def oferta_da_resposta(salario: bool, direitos: bool) -> str | None:
    """Oferta de próxima pergunta; resposta mista ou fora desses casos não oferece nada."""
    if salario and not direitos:
        return OFERTA_APOS_SALARIO
    if direitos and not salario:
        return OFERTA_APOS_DIREITOS
    return None


def formatar_resposta(
    rascunho: str, evidencias: list[Evidencia], dados: DadosSalariais | None, *, contexto: Intencao | None = None,
    acolhimento: str | None = None, perfil: PerfilInformado | None = None,
) -> str:
    """Texto aprovado pela Validação, sem alteração, seguido de linha acolhedora, Considerei, limites, fontes e oferta.

    As linhas novas só entram com `contexto`.
    """
    secoes = [rascunho.strip()]
    if contexto and contexto.salario and dados and dados.get("suficiente"):
        secoes.append(acolhimento if acolhimento and acolhimento_valido(acolhimento) else ACOLHIMENTO_PADRAO)
        informado = (dados.get("salario_informado") or {}).get("valor")
        secoes.append(linha_considerei(dados["cbo_familia_nome"], dados["uf_usada"], informado,
                                       estado_pedido=dados.get("uf_pedida", "BR") != "BR", perfil=perfil,
                                       faltando=tuple(dados.get("faixa_faltando") or ())))
    avisos = [*(dados or {}).get("avisos", []), *((dados or {}).get("faixa") or {}).get("avisos", [])]
    if avisos and "[RAIS]" in rascunho:
        secoes.append("**Limites dos dados**\n" + "\n".join(f"- {aviso}" for aviso in avisos))
    fontes = _fontes(rascunho, evidencias, dados)
    if fontes:
        secoes.append("**Fontes**\n" + "\n".join(fontes))
    oferta = oferta_da_resposta(contexto.salario, contexto.direitos) if contexto else None
    if oferta:
        secoes.append(oferta)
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


_SECOES_FINAIS = (f"\n\n{_MARCA_CONSIDEREI}", "\n\n**Limites dos dados**", "\n\n**Fontes**", f"\n\n{_MARCA_OFERTA}")


def cortar_resposta(texto: str, limite: int) -> str:
    """Encurta o corpo para caber no limite, sem perder os limites dos dados nem as fontes."""
    if len(texto) <= limite:
        return texto
    # rfind: as seções que o Orquestrador anexou são as últimas, mesmo que o rascunho imite o título.
    inicios = [posicao for marca in _SECOES_FINAIS if (posicao := texto.rfind(marca)) >= 0]
    final = texto[min(inicios):] if inicios else ""
    sobra = limite - len(final) - 1
    return texto[:sobra] + "…" + final if sobra > 0 else texto[:limite]
