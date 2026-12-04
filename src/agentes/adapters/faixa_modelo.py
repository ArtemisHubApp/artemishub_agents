"""O modelo de faixa salarial (#53) atrás da porta `EstimadorDeFaixa` do agente (#54).

O pacote do modelo (`models/faixa_salarial_<ano>/`, gerado por `modelo_salarial treinar`) não vai para o Git. Sem
ele, `de_ambiente` devolve None e o agente segue só com os números da RAIS, como antes.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from src.agentes.domain.modelos import FaixaSalarial
from src.agentes.domain.perfil import PerfilInformado
from src.modelo_salarial.application.estimar import AVISO_SEM_JORNADA, estimar_faixa
from src.modelo_salarial.application.experimento_modelo import PacoteModelo
from src.modelo_salarial.domain.estimativa import EstimativaFaixa, Faixa, Perfil

RAIZ = Path(__file__).resolve().parents[3]
PASTA_PADRAO = RAIZ / "models" / "faixa_salarial_2025"  # outro ano: ARTEMIS_MODELO_FAIXA
GRUPOS = {("masculino", "branca"): "homens brancos", ("masculino", "todas"): "homens de todas as raças"}
AVISO_COMPARACAO_40H = ("Sem a sua jornada, os valores estão na base de 40 h por semana, e a comparação com o seu "
                        "salário também supõe 40 h.")
log = logging.getLogger(__name__)


class EstimadorModelo:
    """Chama a `estimar_faixa` e devolve um dicionário simples, pronto para o estado do grafo."""

    def __init__(self, pacote: PacoteModelo, indices_ipca: dict[str, float]) -> None:
        self._pacote, self._ipca = pacote, indices_ipca

    @classmethod
    def de_ambiente(cls) -> EstimadorModelo | None:
        """O estimador com o pacote de `ARTEMIS_MODELO_FAIXA` (padrão: `models/faixa_salarial_2025`), ou None."""
        pasta = Path(os.getenv("ARTEMIS_MODELO_FAIXA") or PASTA_PADRAO)
        if not pasta.is_dir():
            log.info("Modelo de faixa salarial não encontrado em %s; respostas só com a RAIS.", pasta)
            return None
        from src.modelo_salarial.adapters.armazem_modelos import carregar_pacote
        from src.modelo_salarial.adapters.arquivos import ler_ipca

        try:
            return cls(carregar_pacote(pasta), ler_ipca())
        except Exception as erro:  # pacote de outra versão ou corrompido: o agente segue sem o modelo
            log.warning("Modelo de faixa salarial não carregou (%s); respostas só com a RAIS.", type(erro).__name__)
            return None

    def estimar(self, cbo: str, uf: str, perfil: PerfilInformado, salario: float | None) -> FaixaSalarial | None:
        if perfil.escolaridade is None or perfil.experiencia_anos is None:
            return None
        try:
            estimativa = estimar_faixa(self._pacote, Perfil(
                cbo=cbo, uf=uf, escolaridade=perfil.escolaridade, experiencia_anos=perfil.experiencia_anos,
                horas_semanais=perfil.horas_semanais,
            ), self._ipca)
        except ValueError as erro:  # CBO fora do treino, UF "BR"...: a resposta segue só com a RAIS
            log.info("Modelo de faixa salarial não estimou: %s", erro)
            return None
        return faixa_para_o_agente(estimativa, salario)


def faixa_para_o_agente(e: EstimativaFaixa, salario: float | None) -> FaixaSalarial:
    """A estimativa em tipos simples, com valores arredondados como a resposta mostra."""
    horas = e.perfil.horas_semanais
    na_jornada = None
    if e.referencia_na_jornada and e.mercado_na_jornada:
        na_jornada = {"referencia": _faixa(e.referencia_na_jornada), "mercado": _faixa(e.mercado_na_jornada)}
    avisos = list(e.avisos)
    if salario is not None and horas is None:  # um aviso só, que fala da base e da comparação
        avisos = [a for a in avisos if a != AVISO_SEM_JORNADA] + [AVISO_COMPARACAO_40H]
    referencia = (e.grupo_referencia.sexo, e.grupo_referencia.raca)
    return {
        "referencia": _faixa(e.referencia),
        "mercado": _faixa(e.mercado),
        "na_jornada": na_jornada,
        "horas_semanais": horas,
        "diferenca_pct": round(e.diferenca * 100, 1),
        "grupo_referencia": GRUPOS.get(referencia, " ".join(referencia)),
        "diferenca_bruta_por_raca": [
            {"raca": d.raca, "diferenca_pct": round(d.diferenca * 100, 1), "abrangencia": d.abrangencia,
             "n_mulheres": d.n_mulheres, "tipo": d.tipo}
            for d in e.diferenca_bruta_por_raca
        ],
        "aviso_diferenca_bruta": e.aviso_diferenca_bruta,
        "salario_informado": _comparacao(e, salario),
        "avisos": avisos,
        "mes_referencia": e.mes_referencia,
        "fonte": e.fonte,
        "ano": e.ano,
        "base": e.base,  # para a tela rotular a faixa sem misturar com a RAIS agregada bruta
    }


def _faixa(f: Faixa) -> dict[str, float]:
    return {"p25": round(f.p25, 2), "p50": round(f.p50, 2), "p75": round(f.p75, 2)}


def _comparacao(e: EstimativaFaixa, salario: float | None) -> dict[str, Any] | None:
    """O salário dela contra o meio das duas faixas, na jornada dela (ou na de 40 h, sem a jornada)."""
    if salario is None:
        return None
    referencia = e.referencia_na_jornada or e.referencia
    mercado = e.mercado_na_jornada or e.mercado
    return {
        "valor": salario,
        "vs_referencia_pct": round((salario / referencia.p50 - 1) * 100, 1),
        "vs_mercado_pct": round((salario / mercado.p50 - 1) * 100, 1),
        "base": "jornada" if e.referencia_na_jornada else "40h",
    }
