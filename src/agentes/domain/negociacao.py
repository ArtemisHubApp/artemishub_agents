"""Domínio da simulação de negociação salarial (RF-09): tipos e regras puras."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from src.agentes.domain.modelos import DadosSalariais

CenarioNegociacao = Literal["aumento_promocao", "nova_vaga"]
PerfilRecrutador = Literal["colaborativo", "realista", "rigido"]
StatusNegociacao = Literal["em_andamento", "acordo_fechado", "impasse", "encerrado_pela_usuaria"]
PapelMensagem = Literal["recrutador", "usuaria"]

STATUS_VALIDOS: frozenset[str] = frozenset(
    {"em_andamento", "acordo_fechado", "impasse", "encerrado_pela_usuaria"}
)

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


class SimuladorIndisponivel(RuntimeError):
    """Lançada quando o simulador não tem LLM ou Langfuse disponíveis para operar."""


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


def formatar_reais(valor: float) -> str:
    """Formata um valor numérico em reais no padrão brasileiro (`R$ 9.000,00`)."""
    inteiro, _, centavos = f"{valor:,.2f}".partition(".")
    return f"R$ {inteiro.replace(',', '.')},{centavos}"
