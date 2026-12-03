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
    mae = runs.loc[runs["tags.mlflow.runName"] == "baseline-mediana-cbo-uf", "metrics.geral__mae"].iloc[0]
    meta = f"{0.85 * mae:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    assert f"Meta do go (#52): MAE do modelo ≤ R$ {meta}" in saida


def test_cli_comparar_ponta_a_ponta(tmp_path, monkeypatch, capsys, dados_sinteticos):
    pytest.importorskip("lazypredict")
    parquet = tmp_path / "rais_stem_2025_brasil.parquet"
    dados_sinteticos.to_parquet(parquet)
    (tmp_path / "rais_stem_2025_brasil.parquet.dvc").write_text("outs:\n- md5: feedbeef\n  path: x\n")
    uri = f"sqlite:///{tmp_path}/mlflow.db"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", uri)
    saida = tmp_path / "comparacao.md"

    main(["comparar", "--parquet", str(parquet), "--amostra-treino", "300", "--amostra-teste", "100",
          "--modelos", "DummyRegressor,Ridge", "--saida", str(saida)])

    mlflow.set_tracking_uri(uri)
    runs = mlflow.search_runs(experiment_names=["modelo-faixa-salarial"])
    assert list(runs["tags.mlflow.runName"]) == ["comparacao-lazypredict"]
    assert runs["metrics.Ridge__r2"].notna().all()
    assert "| 1 | Ridge |" in saida.read_text(encoding="utf-8")
    assert "| # | Modelo |" in capsys.readouterr().out


def test_cli_treinar_ponta_a_ponta(tmp_path, monkeypatch, capsys, dados_sinteticos):
    from src.modelo_salarial.adapters.armazem_modelos import carregar_pacote

    parquet = tmp_path / "rais_stem_2025_brasil.parquet"
    dados_sinteticos.to_parquet(parquet)
    (tmp_path / "rais_stem_2025_brasil.parquet.dvc").write_text("outs:\n- md5: feedbeef\n  path: x\n")
    uri = f"sqlite:///{tmp_path}/mlflow.db"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", uri)
    pasta = tmp_path / "modelo"

    main(["treinar", "--parquet", str(parquet), "--pasta-modelo", str(pasta), "--pasta-agregados", str(tmp_path)])

    mlflow.set_tracking_uri(uri)
    runs = mlflow.search_runs(experiment_names=["modelo-faixa-salarial"])
    assert list(runs["tags.mlflow.runName"]) == ["hgb-quantilico-conformal"]
    assert runs["metrics.cobertura_80"].between(0, 1).all()
    assert runs["params.go"].isin(["GO", "NO-GO"]).all()
    pacote = carregar_pacote(pasta)
    assert pacote.metadados["versao_dados"] == "feedbeef"
    assert (pasta / "metadados.json").exists()
    assert (tmp_path / "diferenca_raca_2025.csv").exists()
    assert "Veredito:" in capsys.readouterr().out


def test_cli_estimar_mostra_a_faixa_para_negociar_e_os_detalhes(tmp_path, monkeypatch, capsys, dados_sinteticos):
    parquet = tmp_path / "rais_stem_2025_brasil.parquet"
    dados_sinteticos.to_parquet(parquet)
    (tmp_path / "rais_stem_2025_brasil.parquet.dvc").write_text("outs:\n- md5: feedbeef\n  path: x\n")
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"sqlite:///{tmp_path}/mlflow.db")
    pasta = tmp_path / "modelo"
    main(["treinar", "--parquet", str(parquet), "--pasta-modelo", str(pasta), "--pasta-agregados", str(tmp_path)])
    capsys.readouterr()

    main(["estimar", "--cbo", "212405", "--uf", "df", "--escolaridade", "superior_completo", "--experiencia", "5",
          "--horas", "30", "--mes", "2026-09", "--pasta-modelo", str(pasta)])

    saida = capsys.readouterr().out
    assert "Analista de desenvolvimento de sistemas" in saida
    assert "Faixa para negociar: R$" in saida and "Na sua jornada de 30 h" in saida
    assert "Mercado (mulheres, mesmo perfil)" in saida and "2026-09" in saida
    assert "vínculos dessa profissão nesse estado" in saida
    assert saida.index("Faixa para negociar") < saida.index("Detalhes") < saida.index("Mercado")
