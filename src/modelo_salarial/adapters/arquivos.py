"""Leitura do parquet da RAIS, da configuração, da tabela de anos de estudo e do md5 do `.dvc`."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pandas as pd

from src.modelo_salarial.domain.modelos import ConfiguracaoModelo, ConfiguracaoPreparo, CriterioGo, GrupoReferencia

RAIZ = Path(__file__).resolve().parents[3]
CONFIGURACAO = RAIZ / "config" / "modelo_salarial.toml"
ANOS_ESTUDO = RAIZ / "config" / "anos_estudo.csv"
IPCA = RAIZ / "config" / "ipca_numero_indice.csv"
OCUPACOES = RAIZ / "data" / "agregados" / "ocupacoes_cbo.csv"

COLUNAS = [
    "cbo", "uf", "escolaridade_codigo", "idade", "tempo_emprego_meses", "cnae_classe", "tamanho_estabelecimento",
    "horas_contratuais", "remuneracao_media", "sexo", "raca_cor",
]


def ler_rais(caminho: Path) -> pd.DataFrame:
    return pd.read_parquet(caminho, columns=COLUNAS)


def ler_anos_estudo(caminho: Path = ANOS_ESTUDO) -> dict[int, int]:
    tabela = pd.read_csv(caminho)
    return dict(zip(tabela["escolaridade_codigo"].astype(int), tabela["anos_estudo"].astype(int), strict=True))


def ler_ipca(caminho: Path = IPCA) -> dict[str, float]:
    """Número-índice do IPCA por mês (`AAAA-MM`), da tabela 1737 do SIDRA/IBGE, atualizado à mão."""
    tabela = pd.read_csv(caminho, dtype={"mes": str})
    return dict(zip(tabela["mes"], tabela["numero_indice"].astype(float), strict=True))


def ler_nomes_cbo(caminho: Path = OCUPACOES) -> dict[str, str]:
    """Nome de cada CBO de 6 dígitos, para mostrar na tela. Vazio se o arquivo não existir."""
    if not caminho.exists():
        return {}
    tabela = pd.read_csv(caminho, dtype={"cbo": str})
    return dict(zip(tabela["cbo"], tabela["cbo_nome"], strict=True))


def ler_configuracao(caminho: Path = CONFIGURACAO) -> tuple[ConfiguracaoPreparo, str, str]:
    """Devolve a configuração do preparo, o nome do experimento e a URI padrão do MLflow."""
    with caminho.open("rb") as arquivo:
        bruto = tomllib.load(arquivo)
    preparo, divisao, mlflow = bruto["preparo"], bruto["divisao"], bruto["mlflow"]
    config = ConfiguracaoPreparo(
        horas_minimas=preparo["horas_minimas"],
        n_minimo=preparo["n_minimo"],
        proporcao_treino=divisao["treino"],
        proporcao_calibracao=divisao["calibracao"],
        proporcao_teste=divisao["teste"],
        semente=divisao["semente"],
    )
    return config, mlflow["experimento"], mlflow["uri_padrao"]


def ler_configuracao_modelo(caminho: Path = CONFIGURACAO) -> tuple[ConfiguracaoModelo, int]:
    """Devolve os hiperparâmetros do modelo quantílico e o tamanho mínimo de grupo do conformal."""
    with caminho.open("rb") as arquivo:
        bruto = tomllib.load(arquivo)
    modelo = bruto["modelo"]
    config = ConfiguracaoModelo(
        quantis=tuple(modelo["quantis"]),
        max_iteracoes=modelo["max_iteracoes"],
        taxa_aprendizado=modelo["taxa_aprendizado"],
        max_folhas=modelo["max_folhas"],
        min_amostras_folha=modelo["min_amostras_folha"],
        paradas_sem_melhora=modelo["paradas_sem_melhora"],
        fracao_validacao=modelo["fracao_validacao"],
    )
    return config, bruto["conformal"]["min_grupo"]


def ler_criterio_go(caminho: Path = CONFIGURACAO) -> CriterioGo:
    with caminho.open("rb") as arquivo:
        go = tomllib.load(arquivo)["go"]
    return CriterioGo(go["ganho_minimo"], go["cobertura_minima"], go["tolerancia_cobertura"])


def ler_referencia(caminho: Path = CONFIGURACAO) -> GrupoReferencia:
    with caminho.open("rb") as arquivo:
        referencia = tomllib.load(arquivo)["referencia"]
    return GrupoReferencia(referencia["sexo"], referencia["raca"])


def md5_do_dvc(caminho: Path) -> str:
    """Lê o md5 do arquivo `.dvc`, que identifica a versão dos dados usada no experimento."""
    encontrado = re.search(r"md5:\s*([0-9a-fA-F]+)", caminho.read_text(encoding="utf-8"))
    if not encontrado:
        raise ValueError(f"Nenhuma linha md5 em {caminho}")
    return encontrado.group(1)
