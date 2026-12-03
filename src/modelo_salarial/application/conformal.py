"""Calibração conformal das faixas (CQR, Romano, Patterson e Candès, 2019), separada por sexo × raça.

Para cada par de quantis (P10–P90 e P25–P75), mede no conjunto de calibração quanto a faixa "erra para fora"
(o escore `max(baixo − y, y − alto)`) e alarga a faixa pelo quantil desses escores, corrigido para amostra
finita. Margem negativa estreita a faixa. Feito por grupo (conformal "Mondrian"), a cobertura prometida vale
dentro de cada grupo, e não só na média. Grupo com menos de `min_grupo` vínculos na calibração usa a margem
do sexo; sexo pequeno ou desconhecido usa a margem geral.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

GERAL = "geral"
SEM_VALOR = "ignorado"


@dataclass(frozen=True)
class ParDeQuantis:
    nome: str
    baixo: float
    alto: float
    cobertura: float


PARES_PADRAO = (ParDeQuantis("80", 0.10, 0.90, 0.80), ParDeQuantis("50", 0.25, 0.75, 0.50))


@dataclass(frozen=True)
class CalibracaoConformal:
    pares: tuple[ParDeQuantis, ...]
    margens: dict[str, dict[str, float]]
    """Por par: chaves `sexo__raca`, `sexo:<sexo>` e `geral`. Só grupos com pelo menos `min_grupo` vínculos."""
    tamanhos: dict[str, int]
    """Vínculos na calibração por chave de grupo, para registrar de onde veio cada margem."""

    @classmethod
    def ajustar(
        cls,
        previsto: pd.DataFrame,
        y: pd.Series,
        grupos: pd.DataFrame,
        min_grupo: int,
        pares: Sequence[ParDeQuantis] = PARES_PADRAO,
    ) -> CalibracaoConformal:
        grupo, sexo = _chaves(grupos)
        conjuntos = {GERAL: np.ones(len(y), dtype=bool)}
        conjuntos |= {f"sexo:{s}": (sexo == s).to_numpy() for s in sexo.unique()}
        conjuntos |= {g: (grupo == g).to_numpy() for g in grupo.unique()}
        tamanhos = {chave: int(mascara.sum()) for chave, mascara in conjuntos.items()}

        margens = {}
        for par in pares:
            escores = np.maximum(previsto[par.baixo] - y, y - previsto[par.alto]).to_numpy()
            margens[par.nome] = {
                chave: _quantil_conformal(escores[mascara], par.cobertura)
                for chave, mascara in conjuntos.items()
                if chave == GERAL or tamanhos[chave] >= min_grupo
            }
        return cls(pares=tuple(pares), margens=margens, tamanhos=tamanhos)

    def margens_usadas(self, grupos: pd.DataFrame, par: str) -> pd.Series:
        """A margem que cada vínculo recebe: a do grupo, senão a do sexo, senão a geral."""
        margens = self.margens[par]
        grupo, sexo = _chaves(grupos)
        do_sexo = ("sexo:" + sexo).map(margens)
        return grupo.map(margens).fillna(do_sexo).fillna(margens[GERAL]).astype(float)

    def aplicar(self, previsto: pd.DataFrame, grupos: pd.DataFrame) -> pd.DataFrame:
        """Faixas calibradas (na mesma escala do modelo), aninhadas: baixo_80 ≤ baixo_50 ≤ p50 ≤ alto_50 ≤ alto_80."""
        faixa = pd.DataFrame(index=previsto.index)
        faixa["p50"] = previsto[0.50]
        for par in self.pares:
            margem = self.margens_usadas(grupos, par.nome).to_numpy()
            faixa[f"baixo_{par.nome}"] = previsto[par.baixo] - margem
            faixa[f"alto_{par.nome}"] = previsto[par.alto] + margem
        # A margem pode estreitar demais e inverter a ordem; só alargar mantém a cobertura prometida.
        faixa["baixo_50"] = np.minimum(faixa["baixo_50"], faixa["p50"])
        faixa["alto_50"] = np.maximum(faixa["alto_50"], faixa["p50"])
        faixa["baixo_80"] = np.minimum(faixa["baixo_80"], faixa["baixo_50"])
        faixa["alto_80"] = np.maximum(faixa["alto_80"], faixa["alto_50"])
        return faixa[["baixo_80", "baixo_50", "p50", "alto_50", "alto_80"]]


def _chaves(grupos: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    sexo = grupos["sexo"].astype("string").fillna(SEM_VALOR).astype(str)
    raca = grupos["raca_cor"].astype("string").fillna(SEM_VALOR).astype(str)
    return sexo + "__" + raca, sexo


def _quantil_conformal(escores: np.ndarray, cobertura: float) -> float:
    """O k-ésimo menor escore, com k = ⌈(n + 1) × cobertura⌉; o maior, se k passar de n."""
    n = len(escores)
    k = min(math.ceil((n + 1) * cobertura), n)
    return float(np.partition(escores, k - 1)[k - 1])
