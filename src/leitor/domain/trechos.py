"""Sugestão de trechos com dados pessoais, para a tela de conferência destacar.

É só uma sugestão: o backend aplica a máscara obrigatória (e-mail, telefone, CPF e CEP) de qualquer jeito. Por isso
as regras preferem marcar a mais a deixar passar. Cada trecho aparece literalmente no texto lido.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Categoria = Literal["email", "telefone", "cpf", "cep", "nome", "endereco"]

MAX_TRECHOS = 50
MAX_TAMANHO = 300

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Em foto, o OCR troca o "@" por uma ou duas letras ("pradoGexemplo", "teles(Dexemplo"), por espaço ou some com
# ele, e às vezes lê ".com.br" como "com br". Então também conta como e-mail qualquer trecho de até 3 palavras
# que termina em domínio. Isso marca sites também (github.com): para a conferência, marcar a mais é o lado seguro.
# Cada pedaço precisa ter uma letra (ou o símbolo que o "@" virou), para não engolir telefone e CPF da mesma linha.
_PEDACO = r"(?=[\w.+()©®@-]*?(?:[^\W\d_]|[©®@]))"
_TECNOLOGIA = re.compile(r"\.NET$")  # ASP.NET, VB.NET: competência, não e-mail
_EMAIL_OCR = re.compile(
    r"(?<![\w.@()-])" + _PEDACO + r"[\w.+()©®@-]{2,}(?: " + _PEDACO + r"[\w.+()©®@-]+){0,2}?"
    # ".com", ".com.br" ou, com o ponto perdido, " com br" (" com" sozinho é a preposição: não conta)
    r"(?:\.(?i:com|org|net|edu|gov)(?:[. ]?(?i:br))?| (?i:com|org|net|edu|gov)[. ](?i:br))(?!\w)"
)
_CPF = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
_CEP = re.compile(r"(?<![\d.-])\d{5}-?\d{3}(?![\d-])")
# (61) 9 9876-5432 | +55 61 98765-4321 | 61987654321 | 61 3344-9087 | (21) 3555-0192
_TELEFONE = re.compile(r"(?<!\d)(?:\+?55[\s-]?)?(?:\(\d{2}\)|\d{2})[\s-]?(?:9[\s-]?)?\d{4}[\s-]?\d{4}(?!\d)")
_INICIO_ENDERECO = re.compile(
    r"^\s*(?:Rua|R\.|Avenida|Av\.|Travessa|Quadra|SQN|SQS|SHIS|QNM|QI|QL|Alameda|Rodovia)\b", re.IGNORECASE
)


@dataclass(frozen=True)
class TrechoPessoal:
    categoria: Categoria
    texto: str


def cpf_valido(cpf: str) -> bool:
    """Confere os dígitos verificadores: separa um CPF sem pontuação de um celular com DDD (os dois têm 11 dígitos)."""
    d = [int(c) for c in re.sub(r"\D", "", cpf)]
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for n in (9, 10):
        resto = sum(d[i] * (n + 1 - i) for i in range(n)) * 10 % 11 % 10
        if resto != d[n]:
            return False
    return True


def _nome(texto: str) -> str | None:
    """Nome = a primeira linha não vazia, com 2 a 6 palavras e nenhum dígito (o topo de quase todo currículo)."""
    for linha in texto.splitlines():
        linha = linha.strip()
        if linha:
            palavras = linha.split()
            if 2 <= len(palavras) <= 6 and not any(c.isdigit() for c in linha) and "@" not in linha:
                return linha
            return None
    return None


def trechos_pessoais(texto: str) -> list[TrechoPessoal]:
    achados: list[TrechoPessoal] = []
    vistos: set[tuple[str, str]] = set()

    def guardar(categoria: Categoria, trecho: str) -> None:
        trecho = trecho.strip()[:MAX_TAMANHO]
        if trecho and (categoria, trecho) not in vistos and len(achados) < MAX_TRECHOS:
            vistos.add((categoria, trecho))
            achados.append(TrechoPessoal(categoria, trecho))

    nome = _nome(texto)
    if nome:
        guardar("nome", nome)
    for email in _EMAIL.finditer(texto):
        guardar("email", email.group())
    sem_email = _EMAIL.sub(" ", texto)  # dígitos de e-mail não viram telefone
    for email in _EMAIL_OCR.finditer(sem_email):
        if not _TECNOLOGIA.search(email.group()):
            guardar("email", email.group())
    sem_email = _EMAIL_OCR.sub(lambda m: m.group() if _TECNOLOGIA.search(m.group()) else " ", sem_email)
    cpfs = [m.group() for m in _CPF.finditer(sem_email) if not m.group().isdigit() or cpf_valido(m.group())]
    for cpf in cpfs:
        guardar("cpf", cpf)
    for m in _TELEFONE.finditer(sem_email):
        if re.sub(r"\D", "", m.group()) not in {re.sub(r"\D", "", c) for c in cpfs}:
            guardar("telefone", m.group())
    for m in _CEP.finditer(sem_email):
        guardar("cep", m.group())
    for linha in texto.splitlines():
        if _INICIO_ENDERECO.match(linha) or (_CEP.search(linha) and "@" not in linha):
            guardar("endereco", linha)
    return achados
