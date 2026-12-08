"""Leitura determinística da pergunta: intenção (salário, direitos) e parâmetros (UF, salário, ocupação)."""

from __future__ import annotations

import re
import unicodedata
from difflib import get_close_matches

from src.agentes.domain.modelos import Intencao

GrupoDeOcupacao = tuple[str, ...]
GruposDeOcupacao = tuple[GrupoDeOcupacao, ...]

UFS = {
    "AC": "acre", "AL": "alagoas", "AP": "amapa", "AM": "amazonas", "BA": "bahia", "CE": "ceara",
    "DF": "distrito federal", "ES": "espirito santo", "GO": "goias", "MA": "maranhao", "MT": "mato grosso",
    "MS": "mato grosso do sul", "MG": "minas gerais", "PA": "para", "PB": "paraiba", "PR": "parana",
    "PE": "pernambuco", "PI": "piaui", "RJ": "rio de janeiro", "RN": "rio grande do norte",
    "RS": "rio grande do sul", "RO": "rondonia", "RR": "roraima", "SC": "santa catarina", "SP": "sao paulo",
    "SE": "sergipe", "TO": "tocantins",
}

# "igualdade salarial" é tema de direitos, não pedido de valor: por isso não basta a palavra "salarial".
_SALARIO = re.compile(
    r"\b(ganh|remunera|receb|quanto\s+(se\s+)?(ganha|recebe|paga)|mediana|m[eé]dia\s+salarial|faixa\s+salarial|justo"
    r"|meu\s+sal[aá]rio|sal[aá]rio\s+(de|d[oa]s?|m[eé]dio))"
    r"|r\$"
)
_DIREITOS = re.compile(
    r"\b(direito|lei\b|leis\b|igualdade|discrimina|diferen[cç]a\s+(para|em\s+rela[cç][aã]o\s+aos|com)\s+(os\s+)?homens"
    r"|equipara|clt|14\.?611|denunci|licen[cç]a|maternidade|paternidade|gestante|gr[aá]vida|ass[eé]dio|f[eé]rias"
    r"|jornada|hora\s+extra|demiss|demitid|rescis|fgts|transpar[eê]ncia\s+salarial|multa|teste\s+de\s+gravidez"
    r"|exame\s+(?:que\s+)?(?:confirme\s+)?gravidez)"
)
# Ganhar ou pagar diferente pela mesma função é tema de direitos (Lei 14.611/2023), mesmo usando "ganhar".
# "pelo menos" e "mais ou menos" não comparam nada.
_PAGAMENTO = re.compile(r"\b(ganh|receb|pag|remunera|sal[aá]rio)")
_MENOS = r"(?<!pelo )(?<!ou )\b(menos|menor(es)?)\b"
_COMPARADO = re.compile(r"\bmesm[ao]s?\s+(fun[cç][aã]o|cargo|trabalho|atividade|servi[cç]o)|\bcolegas?\b")
_MAIS_OU_MENOS = re.compile(rf"{_MENOS}|\bmais\b(?!\s+ou\s+menos)")
_PERMISSAO = re.compile(r"\b(posso|pode|podem|poderia|legal|permitido|crime)\b")
# Nessas perguntas, só um pedido explícito de valor traz também os números da RAIS.
_PEDIDO_DE_VALOR = re.compile(r"quanto\s+(se\s+)?(ganha|recebe|paga)|mediana|faixa\s+salarial|r\$")
# Valor em reais: com R$, ou número perto de ganho/salário (evita "Lei 14.611" e anos). Aceita "7 mil".
_NUMERO = r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?(\s*mil\b)?"
_VALOR_RS = re.compile(rf"r\$\s*{_NUMERO}")
_VALOR_SOLTO = re.compile(rf"\b(?:ganho|recebo|ganhando|recebendo|sal[aá]rio\s+(?:de|[eé]))\s+{_NUMERO}")
PISO_SALARIO = 100.0  # abaixo disso é quase sempre "7 mil" escrito sem o "mil"
# Siglas em minúsculas só depois de preposição, e só as que não são palavras comuns ("se", "pa", "to"...).
_SIGLAS_MINUSCULAS = {"df", "sp", "rj", "mg", "rs", "sc", "pr", "ba", "pb", "rn", "ms", "mt", "ro", "rr", "ap", "ac"}

# Palavras da pergunta que não fazem parte do nome da ocupação.
_PALAVRAS_DA_PERGUNTA = {
    "quanto", "ganha", "ganho", "ganham", "recebe", "recebo", "qual", "quais", "a", "o", "as", "os", "um", "uma",
    "de", "da", "do", "das", "dos", "no", "na", "nos", "nas", "em", "e", "para", "pra", "com", "sou", "como",
    "trabalho", "diferenca", "homens", "mulheres", "mulher", "homem", "meus", "minhas", "meu", "minha",
    "direitos", "direito", "sao", "esta", "justo", "salario", "salarios", "mes", "por", "r", "eu", "que",
    "sobre", "lei", "media", "mediana", "mil", "reais", "ganhando", "recebendo",
    # palavras de conversa que não fazem parte do nome de uma ocupação
    "ola", "oi", "bom", "boa", "tudo", "bem", "quero", "queria", "gostaria", "pretendo", "penso", "seguir",
    "carreira", "carreiras", "area", "profissao", "profissional", "trabalhar", "atuar", "entrar", "ser", "virar",
    "geralmente", "normalmente", "hoje", "hj", "dia", "atualmente", "agora", "essa", "esse", "isso", "nessa",
    "nesse", "ganhar", "paga", "pagam", "vale", "pena", "mercado", "brasil", "quando", "comeco", "inicio",
    "iniciante", "junior", "pleno", "senior", "trainee", "trainees", "tem", "ter", "tenho", "anos", "ano",
    "deveria", "devia", "devo", "deve", "sera", "medio", "salarial", "normal", "pouco", "pessoa", "promovida",
    "promovido", "saber", "posso", "funciona", "estou", "jovem", "muito", "mal", "nova", "negra", "colega", "mais",
    "mae", "vaga", "nao",
    # abreviações e escrita de chat
    "eh", "vc", "vcs", "pq", "tbm", "tb", "qto", "qnt", "ta",
}

_CONVERSA_LONGAS = sorted(p for p in _PALAVRAS_DA_PERGUNTA if len(p) >= 5)
_DESCRITORES_DEMOGRAFICOS = {
    "branca", "branco", "negra", "negro", "preta", "preto", "parda", "pardo", "indigena", "amarela", "amarelo",
}

# Apelidos que a CBO não conhece. "dev" é sempre desenvolvimento de sistemas; "desenvolvedor(a)" sozinho também
# (na CBO cai em "Desenvolvedor de multimídia"), mas com outra palavra ("desenvolvedor web") a ocupação é a citada.
_DESENVOLVIMENTO_DE_SISTEMAS: GruposDeOcupacao = (("desenvolvimento",), ("sistemas",))
_APELIDOS_DE_DEV = {"dev", "devs"}
_DESENVOLVEDOR = {"desenvolvedor", "desenvolvedora", "desenvolvedores", "desenvolvedoras"}
# "desenvolvedor(a) de sistemas/software" é o mesmo que "dev" (na CBO cairia em técnico, 3171)
_DE_SISTEMAS = {"sistema", "sistemo", "sistemas", "software", "softwares"}


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


def compara_pagamento(pergunta: str) -> bool:
    """Alguém ganha menos (ou outro ganha mais) pela mesma função, ou se isso é permitido."""
    texto = pergunta.lower()
    if not _PAGAMENTO.search(texto):
        return False
    if _COMPARADO.search(texto) and _MAIS_OU_MENOS.search(texto):
        return True
    return bool(_PERMISSAO.search(texto) and re.search(_MENOS, texto))


def interpretar(pergunta: str) -> Intencao:
    texto = pergunta.lower()
    if compara_pagamento(texto):
        return Intencao(salario=bool(_PEDIDO_DE_VALOR.search(texto)), direitos=True)
    return Intencao(salario=bool(_SALARIO.search(texto)), direitos=bool(_DIREITOS.search(texto)))


# Palavras da própria comparação, que não são nome de ocupação.
_PALAVRAS_DA_COMPARACAO = {
    "posso", "pode", "podem", "poderia", "legal", "permitido", "crime", "menos", "mais", "menor", "menores",
    "maior", "colega", "colegas", "mesma", "mesmo", "mesmas", "mesmos", "funcao", "cargo", "trabalho",
    "atividade", "servico", "empresa", "empresas", "quem", "se", "pagar", "receber", "fazendo", "faz", "fazer",
    "faco", "ele", "ela", "outro", "outra",
}


def extrair_uf(pergunta: str) -> str | None:
    """Sigla (`DF`; em minúsculas só depois de preposição e se não for palavra comum) ou nome do estado."""
    for sigla in re.findall(r"\b([A-Z]{2})\b", pergunta):
        if sigla in UFS:
            return sigla
    texto = f" {_sem_acento(pergunta)} "
    for sigla in re.findall(r"\b(?:em|no|na|de|do|da)\s+([a-z]{2})\b", texto):
        if sigla in _SIGLAS_MINUSCULAS:
            return sigla.upper()
    # nomes mais longos primeiro: "mato grosso do sul" antes de "mato grosso"
    for sigla, nome in sorted(UFS.items(), key=lambda item: -len(item[1])):
        if re.search(rf"\b(em|no|na|do|da|de)\s+{nome}\b", texto):
            return sigla
    return None


def extrair_salario(pergunta: str) -> float | None:
    texto = pergunta.lower()
    achado = _VALOR_RS.search(texto) or _VALOR_SOLTO.search(texto)
    if not achado:
        return None
    inteiro, centavos, mil = achado.group(1).replace(".", ""), achado.group(2) or "0", achado.group(3)
    valor = float(f"{inteiro}.{centavos}") * (1000 if mil else 1)
    return valor if valor >= PISO_SALARIO else None


def termo_de_ocupacao(pergunta: str) -> str:
    """O que sobra da pergunta sem palavras de pergunta, UF e valores: vai para `buscar_ocupacao`."""
    texto = _sem_acento(pergunta)
    for nome in sorted(UFS.values(), key=len, reverse=True):
        texto = re.sub(rf"\b{nome}\b", " ", texto)
    palavras = re.findall(r"[a-z]+", texto)
    siglas = {s.lower() for s in UFS}
    termos = [forma for p in palavras
              if p not in _PALAVRAS_DA_PERGUNTA and p not in _DESCRITORES_DEMOGRAFICOS
              and p not in siglas and not _parece_palavra_de_conversa(p)
              for forma in _formas(p)]
    if termos and set(termos) <= _DESENVOLVEDOR | _APELIDOS_DE_DEV:
        return " ".join(forma for grupo in _DESENVOLVIMENTO_DE_SISTEMAS for forma in grupo)
    return " ".join(termos)


_MARCADOR_DE_CARGO = re.compile(r"\b(?:sou|uma|um|trabalho de|trabalho como|atuo como|cargo de)\s+([a-z]+)")


def cargo_dito(pergunta: str) -> bool:
    """Se a pergunta cita um cargo: uma palavra de ocupação logo depois de "sou", "uma", "como", "cargo de"...

    Conservador de propósito: dizer "não encontrei esse cargo" sem a pessoa ter citado um é pior que pedir o cargo.
    """
    texto = _sem_acento(pergunta)
    for nome in sorted(UFS.values(), key=len, reverse=True):
        texto = re.sub(rf"\b{nome}\b", " ", texto)
    siglas = {s.lower() for s in UFS}
    return any(
        palavra not in _PALAVRAS_DA_PERGUNTA and palavra not in siglas and not _parece_palavra_de_conversa(palavra)
        for palavra in _MARCADOR_DE_CARGO.findall(texto)
    )


def grupos_de_ocupacao(pergunta: str) -> GruposDeOcupacao:
    """Os grupos da pergunta já com os apelidos aplicados ("dev", "desenvolvedora" sozinha)."""
    return _aplicar_apelidos(_grupos_sem_apelidos(pergunta))


def _grupos_sem_apelidos(pergunta: str) -> GruposDeOcupacao:
    """Extrai conceitos e preserva juntas as formas original e CBO de cada palavra.

    `termo_de_ocupacao` permanece como formato de string legado; o grafo usa estes grupos para que formas
    variantes contribuam uma única vez no ranqueamento.
    """
    texto = _sem_acento(pergunta)
    for nome in sorted(UFS.values(), key=len, reverse=True):
        texto = re.sub(rf"\b{nome}\b", " ", texto)
    palavras = re.findall(r"[a-z]+", texto)
    siglas = {s.lower() for s in UFS}
    grupos: list[GrupoDeOcupacao] = []
    vistos: set[frozenset[str]] = set()
    for palavra in palavras:
        if (palavra in _PALAVRAS_DA_PERGUNTA or palavra in _DESCRITORES_DEMOGRAFICOS or palavra in siglas
                or _parece_palavra_de_conversa(palavra)):
            continue
        variantes = tuple(dict.fromkeys((palavra, *_formas(palavra))))
        chave = frozenset(variantes)
        if chave not in vistos:
            grupos.append(variantes)
            vistos.add(chave)
    return tuple(grupos)


def _aplicar_apelidos(grupos: GruposDeOcupacao) -> GruposDeOcupacao:
    """"dev" vira desenvolvimento de sistemas; "desenvolvedor(a)" também, sozinho ou "de sistemas/software"."""
    palavras = {palavra for grupo in grupos for palavra in grupo}
    if palavras & _DESENVOLVEDOR and palavras <= _DESENVOLVEDOR | _APELIDOS_DE_DEV | _DE_SISTEMAS:
        return _DESENVOLVIMENTO_DE_SISTEMAS
    if palavras and palavras <= _DESENVOLVEDOR | _APELIDOS_DE_DEV:
        return _DESENVOLVIMENTO_DE_SISTEMAS
    return tuple(g for grupo in grupos for g in (_DESENVOLVIMENTO_DE_SISTEMAS if grupo[0] in _APELIDOS_DE_DEV
                                                  else (grupo,)))


def conceitos_da_comparacao(pergunta: str) -> GruposDeOcupacao:
    """Os grupos de ocupação de uma pergunta de comparação, sem as palavras da própria comparação."""
    grupos = tuple(g for g in _grupos_sem_apelidos(pergunta) if g[0] not in _PALAVRAS_DA_COMPARACAO)
    return _aplicar_apelidos(grupos)


def nome_cobre(nome_da_ocupacao: str, conceitos: GruposDeOcupacao) -> bool:
    """Todas as palavras que sobraram estão no nome: só então é a ocupação citada, e não palavra solta."""
    palavras = set(re.findall(r"[a-z]+", _sem_acento(nome_da_ocupacao)))
    return bool(conceitos) and all(palavras.intersection(grupo) for grupo in conceitos)


def _parece_palavra_de_conversa(palavra: str) -> bool:
    """Erro de digitação de uma palavra de conversa ("carrira" → "carreira"), só para palavras com 5+ letras."""
    return len(palavra) >= 5 and bool(get_close_matches(palavra, _CONVERSA_LONGAS, n=1, cutoff=0.85))


def _formas(palavra: str) -> list[str]:
    """A CBO nomeia as ocupações no masculino.

    "-ora" e "-eira" são quase sempre profissão no feminino e viram só o masculino ("desenvolvedora" →
    "desenvolvedor"). Outras palavras em "-a" mantêm a forma original e ganham o masculino ao lado, porque
    podem ser área ("biologia", "engenharia") e não profissão ("técnica" → "tecnica tecnico").
    """
    if palavra.endswith("ora"):
        return [palavra[:-1]]
    if palavra.endswith("eira"):
        return [palavra[:-1] + "o"]
    if palavra.endswith("a") and not palavra.endswith("ista") and len(palavra) > 4:
        return [palavra, palavra[:-1] + "o"]
    return [palavra]
