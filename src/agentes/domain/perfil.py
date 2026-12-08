"""Jornada, experiência e escolaridade ditas na pergunta (#54), para a `estimar_faixa` do modelo salarial.

Lidas sempre por regras, nas duas leituras (LLM e regras): são números e categorias fechadas, conferidos aqui, e o
prompt do classificador não muda. Nunca sexo, raça nem idade: "tenho 30 anos" não é experiência e não é lido.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, fields, replace

HORAS_MINIMAS, HORAS_MAXIMAS = 1.0, 80.0  # os mesmos limites do `Perfil` do modelo
EXPERIENCIA_MAXIMA = 60.0
DIAS_POR_SEMANA = 5  # "8 horas por dia" vira 40 h
DIVISOR_MENSAL = 5  # convenção da CLT: 220 horas mensais equivalem a 44 semanais

ESCOLARIDADES = (
    "analfabeto", "fundamental_i_incompleto", "fundamental_i_completo", "fundamental_ii_incompleto",
    "fundamental_completo", "medio_incompleto", "medio_completo", "superior_incompleto", "superior_completo",
    "mestrado", "doutorado",
)
"""As categorias da RAIS (`src.rais_dataset.ESCOLARIDADE`), que são as que o modelo conhece."""

ROTULO_ESCOLARIDADE = {
    "fundamental_completo": "fundamental completo", "medio_incompleto": "médio incompleto",
    "medio_completo": "médio completo", "superior_incompleto": "superior incompleto",
    "superior_completo": "superior completo", "mestrado": "mestrado", "doutorado": "doutorado",
}


@dataclass(frozen=True)
class PerfilInformado:
    """O que a usuária disse sobre ela, além da ocupação e da UF. Cada campo é None quando não foi dito."""

    horas_semanais: float | None = None
    experiencia_anos: float | None = None
    escolaridade: str | None = None

    def __post_init__(self) -> None:
        if self.horas_semanais is not None and not HORAS_MINIMAS <= self.horas_semanais <= HORAS_MAXIMAS:
            raise ValueError("A jornada precisa estar entre 1 e 80 horas por semana.")
        if self.experiencia_anos is not None and not 0 <= self.experiencia_anos <= EXPERIENCIA_MAXIMA:
            raise ValueError("A experiência precisa estar entre 0 e 60 anos.")
        if self.escolaridade is not None and self.escolaridade not in ESCOLARIDADES:
            raise ValueError(f"escolaridade desconhecida: {self.escolaridade!r}")

    @property
    def vazio(self) -> bool:
        return all(getattr(self, campo.name) is None for campo in fields(self))

    def completar_com(self, outro: PerfilInformado | None) -> PerfilInformado:
        """Este perfil, com o que faltar vindo de `outro` (o lembrado da conversa). O dito agora sempre vale mais."""
        if outro is None:
            return self
        faltando = {c.name: getattr(outro, c.name) for c in fields(self) if getattr(self, c.name) is None}
        return replace(self, **faltando)


_NUMEROS_POR_EXTENSO = {
    "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8,
    "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "quatorze": 14, "catorze": 14, "quinze": 15,
    "vinte": 20, "trinta": 30,
}
_NUMERO = rf"(\d{{1,3}}(?:[.,]\d)?|{'|'.join(_NUMEROS_POR_EXTENSO)})"

# "40h", "30 horas semanais", "jornada de 44 horas", "6 horas por dia", "220 horas mensais"
_JORNADA = re.compile(
    rf"(?:\bjornada\s+(?:de\s+)?)?\b{_NUMERO}\s*(?:h\b|hs\b|horas?\b)"
    r"(?:\s*(?P<semana>semanais|por\s+semana|/\s*semana|na\s+semana|semanal)"
    r"|\s*(?P<dia>por\s+dia|diarias|ao\s+dia|/\s*dia|diarios)"
    r"|\s*(?P<mes>mensais|por\s+mes|/\s*mes|no\s+mes|mensal))?"
)
# "5 anos de experiência", "2 anos na área", "atuo há 3 anos", "8 meses de experiência"
_UNIDADE = r"(anos?|mes(?:es)?)"
_EXPERIENCIA = (
    re.compile(rf"\b{_NUMERO}\s+{_UNIDADE}\s+(?:de\s+)?(?:experiencia|carreira|atuacao|profissao|mercado)\b"),
    re.compile(rf"\b{_NUMERO}\s+{_UNIDADE}\s+(?:na|de)\s+(?:area|profissao)\b"),
    re.compile(rf"\b(?:atuo|trabalho|atuando|trabalhando|estou\s+na\s+area)\s+(?:na\s+area\s+|como\s+(?:\w+\s+){{1,4}})?"
               rf"(?:ha|faz)\s+{_NUMERO}\s+{_UNIDADE}"),
)
_HA_TEMPO = re.compile(rf"\b(?:ha|faz)\s+{_NUMERO}\s+{_UNIDADE}")  # só o tempo: "como analista" é o cargo
# trainee é início de carreira (#111): 0 ano, ou o tempo dito ("sou trainee há 8 meses")
_TRAINEE = re.compile(r"\btrainees?\b")
_SEM_EXPERIENCIA = re.compile(r"\bsem\s+(?:nenhuma\s+)?experiencia\b|\bnao\s+tenho\s+(?:nenhuma\s+)?experiencia\b"
                              r"|\bprimeiro\s+emprego\b|\brecem[\s-]formad[oa]\b")
# "não tenho ensino superior", "ainda não tenho 5 anos de experiência", "sem mestrado": o trecho não vale
_NEGACAO = re.compile(r"\b(?:nao|sem|nunca|nem)\b")
_FIM_DE_ORACAO = re.compile(r"[,.;:!?\n]")
_JANELA_DA_NEGACAO = 40  # caracteres antes do trecho, sem passar de uma vírgula ou ponto

# Da mais alta para a mais baixa; o que está em curso conta como o nível anterior.
_ESCOLARIDADE = (
    ("mestrado", re.compile(r"\bdoutorand[oa]\b|\b(?:cursando|fazendo)\s+(?:o\s+)?doutorado\b")),
    ("doutorado", re.compile(r"\bdoutorad[oa]\b|\bphd\b|\bdoutora?\b(?=\s+em\b)")),
    ("superior_completo", re.compile(r"\bmestrand[oa]\b|\b(?:cursando|fazendo)\s+(?:o\s+)?mestrado\b")),
    ("mestrado", re.compile(r"\bmestrad[oa]\b|\bmestre\b(?=\s+em\b)")),
    ("superior_incompleto", re.compile(
        r"\bsuperior\s+incompleto\b|\bfaculdade\s+incompleta\b|\bgraduacao\s+incompleta\b|\bgraduand[oa]\b"
        r"|\b(?:cursando|fazendo)\s+(?:a\s+)?(?:faculdade|graduacao)\b")),
    ("superior_completo", re.compile(
        r"\bsuperior\s+completo\b|\bensino\s+superior\b|\bpos[\s-]graduad[oa]\b|\bpos[\s-]graduacao\b"
        r"|\bespecializacao\b|\bmba\b|\bgraduad[oa]\b|\bformad[oa]\s+em\b|\bbacharel\b|\blicenciad[oa]\b"
        r"|\b(?:fiz|tenho)\s+(?:uma\s+)?(?:faculdade|graduacao)\b")),
    ("medio_incompleto", re.compile(r"\b(?:ensino\s+)?medio\s+incompleto\b")),
    ("medio_completo", re.compile(r"\b(?:ensino\s+)?medio\s+completo\b|\bensino\s+medio\b")),
    ("fundamental_completo", re.compile(r"\b(?:ensino\s+)?fundamental\s+completo\b")),
)


def _dobrar(texto: str) -> str:
    """Minúsculas sem acento, um caractere por caractere: as posições batem com as do texto original."""
    letras = []
    for letra in texto:
        base = unicodedata.normalize("NFKD", letra)[:1] or letra
        letras.append(base.lower() if base.isascii() and len(base.lower()) == 1 else letra)
    return "".join(letras)


def _numero(texto: str) -> float:
    return float(_NUMEROS_POR_EXTENSO.get(texto) or texto.replace(",", "."))


_HORARIO = re.compile(r"(?:\b(?:as|das|ate|a)\s*$)")  # "das 9h às 18h" é horário, não jornada
_MINIMO_SEM_UNIDADE = 12  # "8h" sozinho é quase sempre horário; jornada semanal tão curta precisa dizer a unidade


def _negado(texto: str, inicio: int) -> bool:
    """Há "não", "sem", "nunca" ou "nem" antes do trecho, na mesma oração?

    Na dúvida, descartar é o lado seguro: o dado cai no convite, em vez de inflar a faixa com algo que ela negou.
    """
    antes = texto[max(0, inicio - _JANELA_DA_NEGACAO):inicio]
    oracao = _FIM_DE_ORACAO.split(antes)[-1]
    return bool(_NEGACAO.search(oracao))


def _jornada(texto: str) -> float | None:
    for achado in _JORNADA.finditer(texto):
        if _negado(texto, achado.start()):
            continue
        antes, depois = texto[:achado.start()], texto[achado.end():]
        tem_unidade = any(achado.group(g) for g in ("semana", "dia", "mes"))
        if not tem_unidade and (_HORARIO.search(antes) or re.match(r"\s*(?:as|ate|a)\b", depois)):
            continue
        horas = _numero(achado.group(1))
        if achado.group("dia"):
            horas *= DIAS_POR_SEMANA
        elif achado.group("mes"):
            horas /= DIVISOR_MENSAL
        elif not tem_unidade and horas < _MINIMO_SEM_UNIDADE and not achado.group(0).startswith("jornada"):
            continue
        if HORAS_MINIMAS <= horas <= HORAS_MAXIMAS:
            return horas
    return None


def _experiencia(texto: str) -> float | None:
    padroes = (*_EXPERIENCIA, _HA_TEMPO) if _TRAINEE.search(texto) else _EXPERIENCIA
    for padrao in padroes:
        achado = next((a for a in padrao.finditer(texto) if not _negado(texto, a.start())), None)
        if achado:
            numero, unidade = achado.group(1), achado.group(2)
            anos = _numero(numero) / (12 if unidade.startswith("mes") else 1)
            return round(anos, 2) if anos <= EXPERIENCIA_MAXIMA else None
    return 0.0 if _SEM_EXPERIENCIA.search(texto) or _TRAINEE.search(texto) else None


def _escolaridade(texto: str) -> str | None:
    for nivel, padrao in _ESCOLARIDADE:
        if any(not _negado(texto, a.start()) for a in padrao.finditer(texto)):
            return nivel
    return None


def faltando_para_faixa(uf: str, perfil: PerfilInformado) -> tuple[str, ...]:
    """O que o modelo precisa e a usuária ainda não disse. A jornada não entra: sem ela, a faixa sai na base de 40 h."""
    return tuple(nome for nome, falta in (("estado", uf == "BR"), ("escolaridade", perfil.escolaridade is None),
                                          ("experiencia", perfil.experiencia_anos is None)) if falta)


def extrair_perfil(pergunta: str) -> PerfilInformado:
    """Jornada semanal, experiência em anos e escolaridade da pergunta; o que não foi dito fica None."""
    texto = _dobrar(pergunta)
    return PerfilInformado(_jornada(texto), _experiencia(texto), _escolaridade(texto))


def sem_perfil(pergunta: str) -> str:
    """A pergunta sem os trechos de jornada e experiência, para não virarem ocupação nem tema de direitos.

    "jornada de 30 horas" não é pergunta sobre jornada (direitos), e "anos" e "horas" não fazem parte do cargo.
    O resto do texto fica como estava (maiúsculas e acentos), porque a UF e o salário saem dele.
    A escolaridade fica: "formada em estatística" pode ser tudo o que ela disse sobre a área.
    """
    dobrado = _dobrar(pergunta)
    padroes = (_JORNADA, *_EXPERIENCIA[:2], _HA_TEMPO, _SEM_EXPERIENCIA)
    trechos = [achado.span() for padrao in padroes for achado in padrao.finditer(dobrado)]
    texto = list(pergunta)
    for inicio, fim in trechos:
        texto[inicio:fim] = " " * (fim - inicio)
    return "".join(texto)
