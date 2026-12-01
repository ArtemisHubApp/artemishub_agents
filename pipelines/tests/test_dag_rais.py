import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from airflow.dag_processing.dagbag import DagBag
from airflow.sdk import Asset

from pipelines.fixtures_rais import CBO_FAMILIA_NOME, CBO_OCUPACAO_NOME, gerar_entrada_sintetica
from src.rais_brasil import REGIOES
from src.salarios import N_MINIMO, carregar_tabela, consultar

REPO_ROOT = Path(__file__).resolve().parents[2]
DAGS_DIR = REPO_ROOT / "pipelines" / "dags"


def _carregar_dag_rais():
    dagbag = DagBag(dag_folder=str(DAGS_DIR))
    assert dagbag.import_errors == {}
    assert "dag_rais" in dagbag.dags
    return dagbag.dags["dag_rais"]


def test_gerar_entrada_sintetica_cria_seis_regioes_e_cbo_com_minimo_30_por_recorte(tmp_path):
    gerar_entrada_sintetica(tmp_path)

    assert (tmp_path / CBO_OCUPACAO_NOME).exists()
    assert (tmp_path / CBO_FAMILIA_NOME).exists()
    for regiao in REGIOES:
        arquivo = tmp_path / f"RAIS_VINC_PUB_{regiao.upper()}.COMT"
        assert arquivo.exists()
        linhas = arquivo.read_text(encoding="latin-1").strip().splitlines()
        # cabeçalho + >= 30 feminino + >= 30 masculino
        assert len(linhas) >= 1 + 2 * N_MINIMO


def test_dagbag_carrega_dag_rais_sem_erros():
    dag = _carregar_dag_rais()
    assert dag.dag_id == "dag_rais"


def test_dag_rais_define_ordem_param_ano_mapping_e_asset():
    dag = _carregar_dag_rais()

    assert dag.params["ano"] == 2025
    assert "entrada_dir" in dag.params
    assert "saida_dir" in dag.params

    listar = dag.get_task("listar_regioes")
    processar = dag.get_task("processar_regiao")
    juntar = dag.get_task("juntar_brasil")
    gerar = dag.get_task("gerar_agregados")
    validar = dag.get_task("validar_saida")

    assert "processar_regiao" in listar.downstream_task_ids
    assert "juntar_brasil" in processar.downstream_task_ids
    assert "gerar_agregados" in juntar.downstream_task_ids
    assert "validar_saida" in gerar.downstream_task_ids

    assert getattr(processar, "is_mapped", False) is True
    assert Asset("artemis://rais/agregados") in validar.outlets


def test_dag_rais_falha_quando_entrada_vazia_ou_incompleta(tmp_path):
    from pipelines.dags.dag_rais import descobrir_regioes

    with pytest.raises(FileNotFoundError):
        descobrir_regioes(str(tmp_path))

    # Cria apenas parte das regiões e CBO: ainda deve falhar indicando as faltantes
    gerar_entrada_sintetica(tmp_path)
    (tmp_path / "RAIS_VINC_PUB_SUL.COMT").unlink()
    with pytest.raises(FileNotFoundError, match="sul"):
        descobrir_regioes(str(tmp_path))


def test_dag_rais_executa_ponta_a_ponta_com_ano_parametrizado_e_n_minimo_30(tmp_path):
    entrada = tmp_path / "entrada"
    saida = tmp_path / "saida"
    gerar_entrada_sintetica(entrada)

    tabela_git = REPO_ROOT / "data" / "agregados" / "salarios_rais_2025.csv"
    conteudo_git_antes = tabela_git.read_bytes()

    airflow_home = tmp_path / "airflow_home"
    airflow_home.mkdir()
    airflow_bin = Path(sys.executable).parent / "airflow"
    env = {
        **os.environ,
        "AIRFLOW_HOME": str(airflow_home),
        "AIRFLOW__DATABASE__SQL_ALCHEMY_CONN": f"sqlite:///{airflow_home}/airflow.db",
        "AIRFLOW__CORE__DAGS_FOLDER": str(DAGS_DIR),
        "AIRFLOW__CORE__LOAD_EXAMPLES": "False",
        "PYTHONPATH": str(REPO_ROOT),
    }

    migrate = subprocess.run([str(airflow_bin), "db", "migrate"], env=env, capture_output=True, text=True)
    assert migrate.returncode == 0, migrate.stderr + migrate.stdout

    conf = json.dumps({"ano": 2024, "entrada_dir": str(entrada), "saida_dir": str(saida)})
    execucao = subprocess.run(
        [str(airflow_bin), "dags", "test", "dag_rais", "--conf", conf],
        env=env,
        capture_output=True,
        text=True,
    )
    assert execucao.returncode == 0, execucao.stderr + execucao.stdout

    processed = saida / "processed"
    for regiao in REGIOES:
        assert (processed / f"rais_stem_2024_{regiao}.parquet").exists()
        assert (processed / f"rais_stem_2024_{regiao}.json").exists()
    assert (processed / "rais_stem_2024_brasil.parquet").exists()
    assert (processed / "rais_stem_2024_brasil.json").exists()

    caminho_tabela = saida / "agregados" / "salarios_rais_2024.csv"
    assert caminho_tabela.exists()
    assert (saida / "agregados" / "ocupacoes_cbo.csv").exists()

    tabela = carregar_tabela(2024, caminho=caminho_tabela)
    assert not tabela.empty
    assert (tabela["ano"] == 2024).all()
    assert (tabela["n"] >= N_MINIMO).all()
    assert consultar("2124", "DF", tabela=tabela, ano=2024)["suficiente"] is True
    assert tabela_git.read_bytes() == conteudo_git_antes
