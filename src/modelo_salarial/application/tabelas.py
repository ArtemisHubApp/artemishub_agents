"""Tabelas calculadas no treino que acompanham o modelo e servem à `estimar_faixa` (#53).

- **Pesos de raça por sexo:** a faixa de mercado é a das mulheres de todas as raças, sem perguntar a raça da
  usuária (RNF-14); as previsões por raça são combinadas por estes pesos.
- **Valores padrão por CBO × UF:** setor, porte, tempo de empresa e jornada típicos, para quando a usuária
  não informa. Também dá o número de vínculos do recorte, que gera o aviso de poucos dados.
- **Diferença bruta por raça:** mediana do salário por hora das mulheres de cada raça contra a do grupo de
  referência, por família da CBO × região e no Brasil. Só publica célula com pelo menos `n_minimo` vínculos
  de cada lado. É bruta: não controla o perfil.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from src.modelo_salarial.domain.modelos import REGIAO_DA_UF, TODAS, GrupoReferencia

BRASIL = "brasil"
SEM_VALOR = "ignorado"
COLUNAS_PADRAO = ["cnae_divisao", "tamanho_estabelecimento", "tempo_emprego_meses", "horas_contratuais"]


@dataclass(frozen=True)
class ValoresPadrao:
    por_cbo_uf: pd.DataFrame
    por_cbo: pd.DataFrame
    geral: pd.Series

    def para(self, cbo: str, uf: str) -> pd.Series:
        """Valores típicos do recorte, com recurso à CBO no Brasil e ao geral."""
        if (cbo, uf) in self.por_cbo_uf.index:
            return self.por_cbo_uf.loc[(cbo, uf)]
        if cbo in self.por_cbo.index:
            return self.por_cbo.loc[cbo]
        return self.geral

    def vinculos(self, cbo: str, uf: str) -> int:
        return int(self.por_cbo_uf.loc[(cbo, uf), "n"]) if (cbo, uf) in self.por_cbo_uf.index else 0


@dataclass(frozen=True)
class TabelasReferencia:
    referencia: GrupoReferencia
    pesos: dict[str, dict[str, float]]
    valores_padrao: ValoresPadrao
    diferenca_bruta: pd.DataFrame

    @classmethod
    def ajustar(cls, treino: pd.DataFrame, referencia: GrupoReferencia, n_minimo: int) -> TabelasReferencia:
        return cls(
            referencia=referencia,
            pesos=pesos_de_raca(treino),
            valores_padrao=valores_padrao(treino),
            diferenca_bruta=diferenca_bruta_por_raca(treino, referencia, n_minimo),
        )


def pesos_de_raca(treino: pd.DataFrame) -> dict[str, dict[str, float]]:
    sexo, raca = _texto(treino["sexo"]), _texto(treino["raca_cor"])
    proporcoes = raca.groupby(sexo).value_counts(normalize=True)
    return {s: proporcoes[s].to_dict() for s in proporcoes.index.get_level_values(0).unique()}


def valores_padrao(treino: pd.DataFrame) -> ValoresPadrao:
    dados = treino.assign(cbo=_texto(treino["cbo"]), uf=_texto(treino["uf"]))
    return ValoresPadrao(
        por_cbo_uf=_resumo(dados.groupby(["cbo", "uf"])),
        por_cbo=_resumo(dados.groupby("cbo")),
        geral=_resumo(dados.assign(_todos=BRASIL).groupby("_todos")).iloc[0],
    )


def diferenca_bruta_por_raca(treino: pd.DataFrame, referencia: GrupoReferencia, n_minimo: int) -> pd.DataFrame:
    dados = pd.DataFrame({
        "cbo_familia": _texto(treino["cbo"]).str[:4],
        "regiao": _texto(treino["uf"]).map(REGIAO_DA_UF).fillna(SEM_VALOR),
        "sexo": _texto(treino["sexo"]),
        "raca_cor": _texto(treino["raca_cor"]),
        "salario_hora": treino["salario_hora"].to_numpy(),
    })
    eh_referencia = dados["sexo"] == referencia.sexo
    if referencia.raca != TODAS:
        eh_referencia &= dados["raca_cor"] == referencia.raca
    mulheres = dados[dados["sexo"] == "feminino"]

    chave = ["cbo_familia", "regiao"]
    partes = []
    for ref, delas in (
        (dados[eh_referencia], mulheres),  # família da CBO × região
        (dados[eh_referencia].assign(regiao=BRASIL), mulheres.assign(regiao=BRASIL)),  # família da CBO no Brasil
    ):
        da_referencia = ref.groupby(chave)["salario_hora"].agg(mediana_referencia="median", n_referencia="size")
        por_raca = delas.groupby([*chave, "raca_cor"])["salario_hora"].agg(mediana_mulheres="median", n_mulheres="size")
        partes.append(por_raca.reset_index().merge(da_referencia.reset_index(), on=chave))
    tabela = pd.concat(partes, ignore_index=True)
    publicavel = (tabela["n_mulheres"] >= n_minimo) & (tabela["n_referencia"] >= n_minimo)
    tabela = tabela[publicavel].rename(columns={"regiao": "abrangencia"})
    return tabela.assign(
        diferenca=tabela["mediana_mulheres"] / tabela["mediana_referencia"] - 1, tipo="bruta"
    )[["cbo_familia", "abrangencia", "raca_cor", "diferenca", "n_mulheres", "n_referencia", "tipo"]].reset_index(
        drop=True
    )


def _resumo(grupos) -> pd.DataFrame:
    return grupos.agg(
        cnae_divisao=("cnae_divisao", _mais_comum),
        tamanho_estabelecimento=("tamanho_estabelecimento", _mais_comum),
        tempo_emprego_meses=("tempo_emprego_meses", "median"),
        horas_contratuais=("horas_contratuais", "median"),
        n=("cnae_divisao", "size"),
    )


def _mais_comum(serie: pd.Series) -> str:
    contagem = serie.astype(str).value_counts()
    return str(contagem.index[0]) if len(contagem) else SEM_VALOR


def _texto(serie: pd.Series) -> pd.Series:
    return serie.astype("string").fillna(SEM_VALOR).astype(str)
