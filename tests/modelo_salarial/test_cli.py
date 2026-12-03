import pytest

mlflow = pytest.importorskip("mlflow")

from src.modelo_salarial.adapters.cli import main  # noqa: E402


def test_cli_baseline_ponta_a_ponta(tmp_path, monkeypatch, capsys, dados_sinteticos):
    parquet = tmp_path / "rais_stem_2025_brasil.parquet"
    dados_sinteticos.to_parquet(parquet)
    (tmp_path / "rais_stem_2025_brasil.parquet.dvc").write_text("outs:\n- md5: feedbeef\n  path: x\n")
    uri = f"sqlite:///{tmp_path}/mlflow.db"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", uri)

    main(["baseline", "--parquet", str(parquet)])

    mlflow.set_tracking_uri(uri)
    runs = mlflow.search_runs(experiment_names=["modelo-faixa-salarial"])
    assert set(runs["tags.mlflow.runName"]) == {"baseline-mediana-cbo-uf", "baseline-mediana-hora"}
    assert runs["metrics.geral__mae"].notna().all()
    assert set(runs["params.versao_dados"]) == {"feedbeef"}
    saida = capsys.readouterr().out
    assert "baseline-mediana-cbo-uf" in saida and "Meta do go" in saida
