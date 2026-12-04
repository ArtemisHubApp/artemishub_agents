"""Tipos e regras puras da `estimar_faixa` (#53): perfil, faixa, IPCA e combinação por pesos."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime

from src.modelo_salarial.domain.modelos import SEMANAS_POR_MES, GrupoReferencia

HORAS_BASE = 40
"""Os valores mensais saem na base de 40 h por semana, como na página de arquitetura."""

FONTE = "RAIS Vínculos {ano}, MTE/PDET"


@dataclass(frozen=True)
class Perfil:
    """O que a usuária informa. Não tem sexo, raça nem idade (RNF-14; CF, art. 7º, XXX)."""

    cbo: str
    uf: str
    escolaridade: str
    experiencia_anos: float
    horas_semanais: float | None = None
    tempo_empresa_anos: float | None = None
    setor: str | None = None
    porte: str | None = None

    def __post_init__(self) -> None:
        # `nan` passaria pelas comparações (com ele, toda comparação é falsa): por isso o isfinite antes
        if not math.isfinite(self.experiencia_anos) or self.experiencia_anos < 0:
            raise ValueError("A experiência precisa ser um número de anos, zero ou mais.")
        if self.horas_semanais is not None and not (
            math.isfinite(self.horas_semanais) and 1 <= self.horas_semanais <= 80
        ):
            raise ValueError("A jornada precisa estar entre 1 e 80 horas por semana.")
        if self.tempo_empresa_anos is not None and not (
            math.isfinite(self.tempo_empresa_anos) and self.tempo_empresa_anos >= 0
        ):
            raise ValueError("O tempo de empresa precisa ser um número de anos, zero ou mais.")


@dataclass(frozen=True)
class Faixa:
    """P25, P50 e P75 em reais por mês. É o que a usuária vê (o intervalo de 80% fica só no critério de go)."""

    p25: float
    p50: float
    p75: float

    def na_jornada(self, horas_semanais: float) -> Faixa:
        return self.vezes(horas_semanais / HORAS_BASE)

    def vezes(self, fator: float) -> Faixa:
        return Faixa(self.p25 * fator, self.p50 * fator, self.p75 * fator)


@dataclass(frozen=True)
class DiferencaPorRaca:
    raca: str
    diferenca: float
    abrangencia: str
    n_mulheres: int
    tipo: str = "bruta"


@dataclass(frozen=True)
class CorrecaoIpca:
    fator: float
    mes: str
    aviso: str | None = None


@dataclass(frozen=True)
class EstimativaFaixa:
    perfil: Perfil
    grupo_referencia: GrupoReferencia
    referencia: Faixa
    """Faixa do grupo de referência com o mesmo perfil, base de 40 h. É o alvo para negociar."""
    mercado: Faixa
    """Faixa das mulheres (todas as raças) com o mesmo perfil, base de 40 h."""
    diferenca: float
    """Quanto o P50 de referência passa o de mercado, em fração (0,15 = 15%)."""
    referencia_na_jornada: Faixa | None
    mercado_na_jornada: Faixa | None
    diferenca_bruta_por_raca: tuple[DiferencaPorRaca, ...]
    aviso_diferenca_bruta: str
    mes_referencia: str
    fator_ipca: float
    n_vinculos_recorte: int
    avisos: tuple[str, ...]
    fonte: str
    ano: int

    @property
    def base(self) -> dict[str, object]:
        """Em que base estão os números, para a tela rotular o bloco sem misturar com a RAIS agregada bruta.

        A RAIS agregada (P25, mediana e P75 por família da CBO e UF) é bruta, do ano dela e de qualquer jornada; a
        faixa é mensal na base de 40 h, a preços do mês do IPCA, e depende do perfil (escolaridade e experiência).
        """
        return {
            "periodo": "mensal",
            "horas_semanais": HORAS_BASE,
            "precos_de": self.mes_referencia,
            "corrigido_pelo_ipca": True,
            "ano_dos_dados": self.ano,
            "fonte": self.fonte,
            "recorte": "perfil (CBO, UF, escolaridade e experiência)",
        }


def mensal_40h(log_salario_hora: float) -> float:
    """Do log do salário por hora para reais por mês, na base de 40 h."""
    return math.exp(log_salario_hora) * HORAS_BASE * SEMANAS_POR_MES


def combinar_por_pesos(valores: Mapping[str, float], pesos: Mapping[str, float]) -> float:
    """Média ponderada (em log, aproxima o quantil da mistura). Só entram grupos com valor e peso."""
    comuns = [g for g in valores if pesos.get(g, 0) > 0]
    if not comuns:
        raise ValueError("Nenhum grupo com valor e peso para combinar.")
    total = sum(pesos[g] for g in comuns)
    return sum(valores[g] * pesos[g] for g in comuns) / total


def _mes_valido(mes: str) -> bool:
    """`AAAA-MM` com mês de verdade: recusa "2026-13", "2025-00" e "2026-1" (que o strptime sozinho aceitaria)."""
    if not re.fullmatch(r"\d{4}-\d{2}", mes):
        return False
    try:
        datetime.strptime(mes, "%Y-%m")
    except ValueError:
        return False
    return True


ATRASO_MAXIMO_IPCA = 3  # meses; o IBGE divulga o IPCA de um mês por volta do dia 10 do seguinte


def _meses_entre(mes: str, hoje: date) -> int:
    ano, numero = (int(parte) for parte in mes.split("-"))
    return (hoje.year - ano) * 12 + hoje.month - numero


def corrigir_pelo_ipca(
    indices: Mapping[str, float], ano_base: int, mes_referencia: str | None, hoje: date | None = None
) -> CorrecaoIpca:
    """Leva reais do ano base ao mês de referência: IPCA(mês) ÷ média do IPCA dos 12 meses do ano base.

    Com `hoje`, avisa quando a tabela (mantida à mão) está mais de 3 meses atrás: sem o aviso, em dezembro a resposta
    diria "valores de set/2026" sem ninguém perceber que falta atualizar.
    """
    do_ano = [v for mes, v in indices.items() if mes.startswith(f"{ano_base}-")]
    if len(do_ano) != 12:
        raise ValueError(f"A tabela do IPCA precisa dos 12 meses de {ano_base} para a base da correção.")
    base = sum(do_ano) / 12
    ultimo = max(indices)
    if mes_referencia is None:
        atrasada = hoje is not None and _meses_entre(ultimo, hoje) > ATRASO_MAXIMO_IPCA
        aviso = (f"A tabela do IPCA vai só até {ultimo}; os valores podem estar defasados. "
                 "Atualize config/ipca_numero_indice.csv.") if atrasada else None
        return CorrecaoIpca(indices[ultimo] / base, ultimo, aviso)
    if not _mes_valido(mes_referencia):
        raise ValueError(f"Mês de referência no formato AAAA-MM, com mês de 01 a 12: {mes_referencia!r}")
    if mes_referencia > ultimo:
        aviso = f"O IPCA de {mes_referencia} ainda não está na tabela; os valores usam o último mês, {ultimo}."
        return CorrecaoIpca(indices[ultimo] / base, ultimo, aviso)
    if mes_referencia not in indices:
        raise ValueError(f"Mês fora da tabela do IPCA: {mes_referencia} (a tabela começa em {min(indices)}).")
    return CorrecaoIpca(indices[mes_referencia] / base, mes_referencia)
