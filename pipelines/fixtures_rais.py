"""Gerador de microdados sintéticos da RAIS e tabelas CBO para aprendizado local do Airflow.

Produz arquivos pequenos e determinísticos sem nenhum dado pessoal real (LGPD),
com volume mínimo por recorte (>= 30 vínculos por sexo) compatível com `N_MINIMO = 30`
em `src.salarios`.

Uso:
    PYTHONPATH=. uv run --project pipelines python -m pipelines.fixtures_rais --destino data/airflow_local/entrada
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from src.rais_brasil import REGIOES
from src.rais_dataset import CBO_FAMILIA, CBO_OCUPACAO, COLUNAS
from src.salarios import N_MINIMO

REPO_ROOT = Path(__file__).resolve().parents[1]
CBO_OCUPACAO_NOME = CBO_OCUPACAO.name
CBO_FAMILIA_NOME = CBO_FAMILIA.name

MUNICIPIO_POR_REGIAO: dict[str, str] = {
    "norte": "130260",        # Manaus - AM
    "nordeste": "292740",     # Salvador - BA
    "centro_oeste": "530010", # Brasília - DF
    "mg_es_rj": "310620",     # Belo Horizonte - MG
    "sp": "355030",           # São Paulo - SP
    "sul": "431490",          # Porto Alegre - RS
}

SALARIO_MINIMO_REF = 1518.0


def _linha_sintetica(municipio: str, sexo_codigo: str, remuneracao: float) -> dict[str, str]:
    return {
        "CBO 2002 Ocupação - Código": "212405",
        "CNAE 2.0 Classe - Código": "62015",
        "Ind Vínculo Ativo 31/12 - Código": "1",
        "Ind Vínculo Abandonado - Código": "0",
        "Tipo Vínculo - Código": "10",
        "Escolaridade Após 2005 - Código": "9",
        "Qtd Hora Contr": "40",
        "Idade": "30",
        "Tempo Emprego": "24.0",
        "Município Trab - Código": municipio,
        "Município - Código": municipio,
        "Raça Cor - Código": "8",
        "Sexo - Código": sexo_codigo,
        "Tamanho Estabelecimento - Código": "7",
        "Vl Rem Média Nom": f"{remuneracao:.2f}",
        "Vl Rem Média (SM)": f"{remuneracao / SALARIO_MINIMO_REF:.2f}",
    }


def _linhas_regiao(regiao: str, linhas_por_sexo: int) -> list[dict[str, str]]:
    municipio = MUNICIPIO_POR_REGIAO[regiao]
    linhas: list[dict[str, str]] = []
    for indice in range(linhas_por_sexo):
        base_fem = 6500.0 + indice * 50.0
        base_masc = 7500.0 + indice * 50.0
        linhas.append(_linha_sintetica(municipio, "2", base_fem))
        linhas.append(_linha_sintetica(municipio, "1", base_masc))
    return linhas


def gerar_entrada_sintetica(destino: Path, linhas_por_sexo: int = N_MINIMO) -> Path:
    """Gera os 6 CSVs regionais da RAIS e os 2 CSVs de CBO sintéticos em `destino`."""
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)

    (destino / CBO_OCUPACAO_NOME).write_text(
        "CODIGO;TITULO\n212405;Analista de desenvolvimento de sistemas\n",
        encoding="latin-1",
    )
    (destino / CBO_FAMILIA_NOME).write_text(
        "CODIGO;TITULO\n2124;Analistas de tecnologia da informacao\n",
        encoding="latin-1",
    )

    colunas = list(COLUNAS)
    for regiao in REGIOES:
        df = pd.DataFrame(_linhas_regiao(regiao, linhas_por_sexo), columns=colunas)
        arquivo = destino / f"RAIS_VINC_PUB_{regiao.upper()}.COMT"
        df.to_csv(arquivo, index=False, encoding="latin-1")

    return destino


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--destino",
        type=Path,
        default=Path("data/airflow_local/entrada"),
        help="Pasta de saída (relativa à raiz do repositório ou absoluta)",
    )
    parser.add_argument("--linhas-por-sexo", type=int, default=N_MINIMO)
    args = parser.parse_args()

    destino = args.destino if args.destino.is_absolute() else REPO_ROOT / args.destino
    gerar_entrada_sintetica(destino, linhas_por_sexo=args.linhas_por_sexo)
    print(f"Entrada sintética da RAIS gerada em {destino} ({len(REGIOES)} regiões)")


if __name__ == "__main__":
    main()
