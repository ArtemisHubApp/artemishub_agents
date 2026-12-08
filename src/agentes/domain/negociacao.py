"""Domínio da simulação de negociação salarial (RF-09): tipos e regras puras."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Literal

from src.agentes.domain.modelos import FaixaSalarial

CenarioNegociacao = Literal["aumento_promocao", "nova_vaga"]
PerfilRecrutador = Literal["colaborativo", "realista", "rigido"]
StatusNegociacao = Literal[
    "em_andamento",
    "acordo_fechado",
    "impasse",
    "encerrado_pela_usuaria",
    "limite_turnos",
]
PapelMensagem = Literal["recrutador", "usuaria"]

STATUS_LLM_VALIDOS: frozenset[str] = frozenset(
    {"em_andamento", "acordo_fechado", "impasse", "encerrado_pela_usuaria"}
)
STATUS_VALIDOS: frozenset[str] = STATUS_LLM_VALIDOS | {"limite_turnos"}

MAX_TURNOS = 10
PERFIL_PADRAO: PerfilRecrutador = "realista"
MSG_FECHAMENTO_LIMITE = "Vou levar sua proposta para a diretoria e retornamos em seguida."
MSG_SIMULADOR_INDISPONIVEL = (
    "Simulação de negociação indisponível no momento (requer LLM e Langfuse configurados)."
)
MSG_TURNO_NEUTRO = "Não consegui processar a resposta agora. Pode repetir ou reformular sua última fala?"
MSG_AVALIACAO_INDISPONIVEL = (
    "Não foi possível gerar a avaliação da IA no momento (serviço indisponível)."
)
COMANDOS_ENCERRAR = frozenset({"/encerrar", "/sair", "/fim"})
UFS_VALIDAS: frozenset[str] = frozenset({
    "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT",
    "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO",
})


def validar_uf(uf: str) -> str:
    """Aceita apenas as 27 siglas oficiais de UF do Brasil; qualquer outra entrada vira `BR`."""
    limpa = unicodedata.normalize("NFKC", str(uf or "")).strip().upper()
    return limpa if len(limpa) == 2 and limpa.isascii() and limpa in UFS_VALIDAS else "BR"


class SimuladorIndisponivel(RuntimeError):
    """Lançada quando o simulador não tem LLM ou Langfuse disponíveis para operar."""


@dataclass(frozen=True)
class ReferenciaSalarial:
    """Faixa salarial de referência (Oaxaca-Blinder: piso=p25, mediana=p50, teto=p75) para a simulação."""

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
    valido: bool = True


def referencia_de_faixa_salarial(faixa: FaixaSalarial | None, uf: str) -> ReferenciaSalarial | None:
    """Extrai piso, mediana e teto da faixa de referência Oaxaca-Blinder (`EstimadorDeFaixa`).

    Prioriza a faixa ajustada para a jornada informada (`na_jornada.referencia`) e, na ausência
    dela, usa a base padrão de 40 h (`referencia`). Nunca depende do sexo da usuária.
    """
    if not faixa:
        return None
    na_jornada = faixa.get("na_jornada") or {}
    bloco = na_jornada.get("referencia") or faixa.get("referencia")
    if not isinstance(bloco, dict) or not {"p25", "p50", "p75"} <= bloco.keys():
        return None
    fonte_base = str(faixa.get("fonte") or "RAIS")
    mes = faixa.get("mes_referencia")
    fonte = f"{fonte_base} (Oaxaca-Blinder, ref. {mes})" if mes else f"{fonte_base} (Oaxaca-Blinder)"
    return ReferenciaSalarial(
        piso=float(bloco["p25"]),
        mediana=float(bloco["p50"]),
        teto=float(bloco["p75"]),
        fonte=fonte,
        uf=uf,
    )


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
    return TurnoNegociador(resposta_recrutador=MSG_FECHAMENTO_LIMITE, status_negociacao="limite_turnos")


def formatar_reais(valor: float) -> str:
    """Formata um valor numérico em reais no padrão brasileiro (`R$ 9.000,00`)."""
    inteiro, _, centavos = f"{valor:,.2f}".partition(".")
    return f"R$ {inteiro.replace(',', '.')},{centavos}"
