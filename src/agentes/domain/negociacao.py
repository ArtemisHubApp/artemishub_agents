"""Domínio da simulação de negociação salarial (RF-09): tipos, regras puras e fallback determinístico."""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass
from typing import Literal, get_args

from src.agentes.domain.modelos import DadosSalariais

CenarioNegociacao = Literal["aumento_promocao", "nova_vaga"]
PerfilRecrutador = Literal["colaborativo", "realista", "rigido"]
StatusNegociacao = Literal["em_andamento", "acordo_fechado", "impasse", "encerrado_pela_usuaria"]
PapelMensagem = Literal["recrutador", "usuaria"]

MAX_TURNOS = 10
PERFIL_PADRAO: PerfilRecrutador = "realista"
MSG_FECHAMENTO_LIMITE = "Vou levar sua proposta para a diretoria e retornamos em seguida."
COMANDOS_ENCERRAR = frozenset({"/encerrar", "/sair", "/fim"})

MAX_CHARS_FALA = 600
MAX_CHARS_CARGO = 80
MAX_CHARS_UF = 2
MAX_CHARS_RESPOSTA = 1500
MAX_CHARS_HISTORICO = 8000
MAX_FALAS_HISTORICO = 20
HISTORICO_VAZIO = "(início da simulação)"
MSG_PEDIR_REPETICAO = "Desculpe, não consegui acompanhar. Pode repetir a sua última fala?"
STATUS_VALIDOS = frozenset(get_args(StatusNegociacao))

_AUTORA_NO_HISTORICO: dict[PapelMensagem, str] = {"recrutador": "recrutador", "usuaria": "usuaria"}
_ROTULOS = r"recrutador|recrutadora|usu[aá]ri[ao]|artemis|system|assistant|human|user|ai"
_ROTULO_NO_INICIO = re.compile(rf"^({_ROTULOS})\s*:\s*", re.IGNORECASE)
_ROTULO_DA_USUARIA_EM_LINHA = re.compile(r"^\s*(usu[aá]ri[ao]|user|human)\s*:", re.IGNORECASE)
_INICIO_DE_TAG_FALA = re.compile(r"^\s*</?fala\b", re.IGNORECASE)
_ENTIDADE_CORTADA = re.compile(r"&[a-z]{0,3}$")


@dataclass(frozen=True)
class ReferenciaSalarial:
    """Faixa salarial de mercado (piso=p25, mediana=p50, teto=p75) usada como âncora da simulação."""

    piso: float
    mediana: float
    teto: float
    fonte: str
    uf: str


@dataclass(frozen=True)
class ContextoNegociacao:
    """Configuração inicial da simulação informada pela usuária ou herdada da análise."""

    cenario: CenarioNegociacao
    cargo: str
    uf: str
    referencia: ReferenciaSalarial | None = None
    salario_alvo: float | None = None
    perfil: PerfilRecrutador = PERFIL_PADRAO


@dataclass(frozen=True)
class MensagemNegociacao:
    """Uma fala registrada no histórico da simulação."""

    papel: PapelMensagem
    conteudo: str


@dataclass(frozen=True)
class TurnoNegociador:
    """Saída estruturada produzida pelo agente negociador a cada turno."""

    resposta_recrutador: str
    status_negociacao: StatusNegociacao


def referencia_de_dados_salariais(dados: DadosSalariais | None) -> ReferenciaSalarial | None:
    """Extrai piso, mediana e teto a partir do retorno de `ConsultaSalarial.consultar`.

    Usa a maior mediana entre os recortes disponíveis para não ancorar a usuária para baixo
    quando há desigualdade salarial bruta na ocupação.
    """
    if not dados or not dados.get("suficiente"):
        return None
    por_sexo = dados.get("por_sexo") or {}
    recortes = [v for v in por_sexo.values() if isinstance(v, dict) and "p50" in v]
    if not recortes:
        return None
    piso = min(float(r["p25"]) for r in recortes)
    mediana = max(float(r["p50"]) for r in recortes)
    teto = max(float(r["p75"]) for r in recortes)
    uf = str(dados.get("uf_usada") or dados.get("uf_pedida") or "BR")
    fonte = str(dados.get("fonte") or "RAIS")
    return ReferenciaSalarial(piso=piso, mediana=mediana, teto=teto, fonte=fonte, uf=uf)


def eh_comando_encerrar(texto: str) -> bool:
    """True quando a usuária pediu explicitamente para encerrar a simulação."""
    return texto.strip().lower() in COMANDOS_ENCERRAR


def aplicar_trava_de_turnos(
    turno: TurnoNegociador,
    turnos: int,
    max_turnos: int = MAX_TURNOS,
) -> TurnoNegociador:
    """Garante encerramento ao atingir `max_turnos` caso o modelo ainda mantenha a conversa aberta."""
    if turno.status_negociacao != "em_andamento" or turnos < max_turnos:
        return turno
    return TurnoNegociador(resposta_recrutador=MSG_FECHAMENTO_LIMITE, status_negociacao="impasse")


def higienizar_fala(texto: str, limite: int = MAX_CHARS_FALA) -> str:
    """Prepara texto não confiável (fala, cargo) para entrar delimitado no prompt.

    Remove caracteres de controle e invisíveis, junta quebras de linha e tabs em um espaço (o texto
    nunca abre uma nova "linha"), escapa `&`, `<` e `>` (não fecha nem forja tag), troca os dois-pontos
    de um rótulo de autor no início (`Recrutador:`) por hífen e trunca em `limite` caracteres.

    Isto reduz o risco, mas não é uma fronteira de segurança: o modelo ainda lê o texto da usuária.
    A defesa completa também exige que o prompt trate o conteúdo delimitado como dado e que a saída
    seja validada como não confiável.
    """
    texto = unicodedata.normalize("NFKC", texto)
    texto = "".join(
        " " if c.isspace() else c for c in texto if c.isspace() or unicodedata.category(c) not in ("Cc", "Cf")
    )
    texto = " ".join(texto.split())
    texto = _ROTULO_NO_INICIO.sub(lambda m: f"{m.group(1)} - ", texto)
    texto = html.escape(texto, quote=False)[:limite]
    return _ENTIDADE_CORTADA.sub("", texto).rstrip()


def higienizar_uf(texto: str) -> str:
    """A UF como duas letras ASCII em maiúsculas; qualquer outra coisa vira `BR` (Brasil todo)."""
    sigla = texto.strip()
    if len(sigla) == MAX_CHARS_UF and sigla.isascii() and sigla.isalpha():
        return sigla.upper()
    return "BR"


def formatar_historico(historico: list[MensagemNegociacao], max_chars: int = MAX_CHARS_HISTORICO) -> str:
    """Uma linha `<fala n autora>` por turno, só as últimas falas, com tamanho total limitado.

    A autora vem de um conjunto fixo, nunca do texto; o conteúdo passa por `higienizar_fala`.
    """
    primeiro = max(len(historico) - MAX_FALAS_HISTORICO, 0)
    linhas = [
        f'<fala n="{primeiro + i}" autora="{_AUTORA_NO_HISTORICO[m.papel]}">{higienizar_fala(m.conteudo)}</fala>'
        for i, m in enumerate(historico[primeiro:], start=1)
    ]
    while linhas and len("\n".join(linhas)) > max_chars:
        linhas.pop(0)
    return "\n".join(linhas) or HISTORICO_VAZIO


def cortar_fala_da_usuaria(resposta: str) -> str:
    """Corta a resposta do modelo na primeira linha em que ele fala pela usuária e limita o tamanho."""
    mantidas: list[str] = []
    for linha in resposta.splitlines():
        if _ROTULO_DA_USUARIA_EM_LINHA.match(linha) or _INICIO_DE_TAG_FALA.match(linha):
            break
        mantidas.append(linha)
    return "\n".join(mantidas).strip()[:MAX_CHARS_RESPOSTA].rstrip()


def formatar_reais(valor: float) -> str:
    """Formata um valor numérico em reais no padrão brasileiro (`R$ 9.000,00`)."""
    inteiro, _, centavos = f"{valor:,.2f}".partition(".")
    return f"R$ {inteiro.replace(',', '.')},{centavos}"


def resposta_padrao_recrutador(
    contexto: ContextoNegociacao,
    historico: list[MensagemNegociacao],
    turnos: int,
) -> TurnoNegociador:
    """Resposta determinística para execução sem LLM/Langfuse (testes e modo offline)."""
    if not historico:
        abertura = (
            f"Olá! Vamos conversar sobre sua solicitação de aumento/promoção como {contexto.cargo} ({contexto.uf}). "
            "Quais resultados recentes e faixa salarial você gostaria de apresentar?"
            if contexto.cenario == "aumento_promocao"
            else f"Olá! Obrigada pelo interesse na vaga de {contexto.cargo} ({contexto.uf}). "
            "Qual é a sua pretensão salarial e o que fundamenta esse valor?"
        )
        return TurnoNegociador(resposta_recrutador=abertura, status_negociacao="em_andamento")

    if turnos >= 2:
        alvo = formatar_reais(contexto.salario_alvo) if contexto.salario_alvo else "a faixa apresentada"
        return TurnoNegociador(
            resposta_recrutador=f"Seus argumentos são consistentes. Podemos fechar em {alvo}.",
            status_negociacao="acordo_fechado",
        )
    return TurnoNegociador(
        resposta_recrutador=(
            "Entendo seu ponto, mas nosso orçamento atual está próximo da mediana. Como você justifica?"
        ),
        status_negociacao="em_andamento",
    )


def feedback_padrao(
    contexto: ContextoNegociacao,
    historico: list[MensagemNegociacao],
    status: StatusNegociacao,
) -> str:
    """Gera diagnóstico estruturado nos 4 blocos quando o avaliador LLM não está configurado."""
    ref = contexto.referencia
    faixa = (
        f"piso {formatar_reais(ref.piso)}, mediana {formatar_reais(ref.mediana)}, teto {formatar_reais(ref.teto)} "
        f"({ref.fonte}, {ref.uf})"
        if ref
        else "referência salarial da RAIS não disponível para este recorte"
    )
    alvo_txt = formatar_reais(contexto.salario_alvo) if contexto.salario_alvo else "não informado"
    falas_usuaria = [m.conteudo for m in historico if m.papel == "usuaria"]
    primeira_fala = falas_usuaria[0] if falas_usuaria else "(nenhuma fala registrada)"
    mediana_ref = formatar_reais(ref.mediana) if ref else "R$ [Mediana]"
    alvo_ref = formatar_reais(contexto.salario_alvo) if contexto.salario_alvo else "R$ [Alvo]"

    return "\n\n".join([
        (
            "1. Resultado da Negociação vs. Referência de Mercado\n"
            f"- Cargo/UF: {contexto.cargo} ({contexto.uf}) | Desfecho: {status}\n"
            f"- Valor alvo informado: {alvo_txt}\n"
            f"- Referência de mercado Artemis: {faixa}"
        ),
        (
            "2. Pontos Fortes (O que funcionou)\n"
            "- Você manteve a conversa estruturada dentro do contexto da posição e buscou defender sua remuneração."
        ),
        (
            "3. Pontos de Atenção (Onde perdeu força)\n"
            "- Sempre conecte cada pedido salarial a entregas mensuráveis e à mediana de mercado antes de ceder."
        ),
        (
            '4. Reescrita Prática ("Como dizer da próxima vez")\n'
            f'- O que você disse: "{primeira_fala}"\n'
            f'- Como reformular: "Considerando as entregas que liderei recentemente e a mediana de {mediana_ref} '
            f'para {contexto.cargo} ({contexto.uf}), busco um pacote de {alvo_ref}."'
        ),
    ])
