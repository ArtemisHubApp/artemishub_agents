"""DAG fina da RAIS para aprendizado local de Apache Airflow 3 (issue artemishub_agents#78).

Orquestra as funções já existentes em `src/rais_dataset.py`, `src/rais_brasil.py` e
`src/salarios.py`, exercitando:
- parâmetro `ano` (`Param`),
- uma tarefa por região via dynamic task mapping (`.expand(regiao=...)`),
- declaração de `Asset` de saída para encadeamento futuro com a `dag_salarial` (ADR-012).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from airflow.sdk import Asset, Param, dag, task

from src.rais_brasil import REGIOES, juntar
from src.rais_dataset import CBO_FAMILIA, CBO_OCUPACAO, construir
from src.salarios import N_MINIMO, carregar_tabela, gerar

REPO_ROOT = Path(__file__).resolve().parents[2]
ASSET_RAIS_AGREGADOS = Asset("artemis://rais/agregados")
CBO_OCUPACAO_NOME = CBO_OCUPACAO.name
CBO_FAMILIA_NOME = CBO_FAMILIA.name


def _resolver_caminho(caminho: str) -> Path:
    alvo = Path(caminho)
    return alvo if alvo.is_absolute() else REPO_ROOT / alvo


def _exigir_params(params: dict[str, Any] | None) -> dict[str, Any]:
    if params is None:
        raise ValueError("Parâmetros da DAG ausentes.")
    return params


def descobrir_regioes(entrada_dir: str) -> list[str]:
    """Valida a pasta de entrada (6 regiões + 2 tabelas CBO) e devolve `REGIOES`."""
    pasta = _resolver_caminho(entrada_dir)
    if not pasta.is_dir():
        raise FileNotFoundError(f"Diretório de entrada não encontrado: {pasta}")

    faltando: list[str] = []
    for nome_cbo in (CBO_OCUPACAO_NOME, CBO_FAMILIA_NOME):
        if not (pasta / nome_cbo).is_file():
            faltando.append(nome_cbo)

    for regiao in REGIOES:
        arquivo = pasta / f"RAIS_VINC_PUB_{regiao.upper()}.COMT"
        if not arquivo.is_file():
            faltando.append(f"{regiao} ({arquivo.name})")

    if faltando:
        raise FileNotFoundError(
            f"Arquivos obrigatórios ausentes em {pasta}: {', '.join(faltando)}"
        )

    return list(REGIOES)


@dag(
    dag_id="dag_rais",
    description="Pipeline fino da RAIS STEM (aprendizado local: Param ano, dynamic task mapping e Asset)",
    schedule=None,
    catchup=False,
    tags=["artemis", "rais", "aprendizado"],
    params={
        "ano": Param(2025, type="integer", description="Ano de referência da RAIS"),
        "entrada_dir": Param(
            "data/airflow_local/entrada",
            type="string",
            description="Pasta com os CSVs regionais da RAIS e tabelas CBO (relativa à raiz do repo)",
        ),
        "saida_dir": Param(
            "data/airflow_local/saida",
            type="string",
            description="Pasta de saída local para Parquets e agregados (fora de data/agregados/)",
        ),
    },
)
def dag_rais() -> None:
    @task
    def listar_regioes(params: dict[str, Any] | None = None) -> list[str]:
        parametros = _exigir_params(params)
        return descobrir_regioes(str(parametros["entrada_dir"]))

    @task
    def processar_regiao(regiao: str, params: dict[str, Any] | None = None) -> str:
        parametros = _exigir_params(params)
        ano = int(parametros["ano"])
        entrada = _resolver_caminho(str(parametros["entrada_dir"]))
        processed = _resolver_caminho(str(parametros["saida_dir"])) / "processed"
        arquivo = entrada / f"RAIS_VINC_PUB_{regiao.upper()}.COMT"
        destino, _ = construir(
            arquivo,
            ano,
            saida_dir=processed,
            cbo_ocupacao=entrada / CBO_OCUPACAO_NOME,
            cbo_familia=entrada / CBO_FAMILIA_NOME,
        )
        return str(destino)

    @task
    def juntar_brasil(arquivos_regiao: list[str], params: dict[str, Any] | None = None) -> str:
        if len(arquivos_regiao) != len(REGIOES):
            raise ValueError(
                f"Esperadas {len(REGIOES)} regiões processadas, recebidas {len(arquivos_regiao)}."
            )
        parametros = _exigir_params(params)
        ano = int(parametros["ano"])
        processed = _resolver_caminho(str(parametros["saida_dir"])) / "processed"
        destino, _ = juntar(ano, pasta=processed, regioes=REGIOES)
        return str(destino)

    @task
    def gerar_agregados(parquet_brasil: str, params: dict[str, Any] | None = None) -> str:
        parametros = _exigir_params(params)
        ano = int(parametros["ano"])
        agregados = _resolver_caminho(str(parametros["saida_dir"])) / "agregados"
        caminho_tabela, _, _ = gerar(ano, parquet=Path(parquet_brasil), destino=agregados)
        return str(caminho_tabela)

    @task(outlets=[ASSET_RAIS_AGREGADOS])
    def validar_saida(caminho_tabela: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        parametros = _exigir_params(params)
        ano = int(parametros["ano"])
        tabela = carregar_tabela(ano, caminho=Path(caminho_tabela))
        if tabela.empty:
            raise ValueError(f"Tabela agregada vazia: {caminho_tabela}")
        if not (tabela["ano"] == ano).all():
            raise ValueError(f"Tabela contém ano diferente de {ano}: {caminho_tabela}")
        if not (tabela["n"] >= N_MINIMO).all():
            raise ValueError(f"Tabela viola sigilo mínimo (n < {N_MINIMO}): {caminho_tabela}")
        ufs = int(tabela["uf"].nunique())
        if ufs < 1:
            raise ValueError(f"Tabela sem UFs válidas: {caminho_tabela}")
        return {
            "ano": ano,
            "linhas": len(tabela),
            "ufs": ufs,
            "arquivo": caminho_tabela,
        }

    regioes = listar_regioes()
    parquets_regionais = processar_regiao.expand(regiao=regioes)
    parquet_brasil = juntar_brasil(parquets_regionais)
    tabela_agregada = gerar_agregados(parquet_brasil)
    validar_saida(tabela_agregada)


dag_rais()
