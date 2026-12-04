import pytest

mlflow = pytest.importorskip("mlflow")

from src.modelo_salarial.adapters.cli import main  # noqa: E402


@pytest.fixture(scope="module")
def pacote_salvo(tmp_path_factory):
    """Um pacote treinado rápido em dados sintéticos, salvo em <tmp>/modelo."""
    from src.modelo_salarial.adapters.armazem_modelos import salvar_pacote
    from tests.modelo_salarial.test_estimar import treinar_rapido

    return salvar_pacote(treinar_rapido(), tmp_path_factory.mktemp("cli") / "modelo")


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
    assert pacote.metadados["versao_dados"] == "feedbeef" and pacote.metadados["ano"] == 2025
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
    # nos detalhes, referência e mercado aparecem também os dois na jornada dela
    detalhes = saida[saida.index("Detalhes"):]
    assert "Na sua jornada de 30 h:" in detalhes and "Referência: R$" in detalhes and "Mercado:    R$" in detalhes


@pytest.mark.parametrize(("argumentos", "mensagem"), [
    (["--cbo", "999999"], "CBO desconhecida"),
    (["--uf", "XX"], "UF desconhecida"),
    (["--escolaridade", "pos"], "escolaridade desconhecida"),
    (["--mes", "2026-13"], "mês de 01 a 12"),
])
def test_cli_estimar_entrada_invalida_mostra_so_a_mensagem(argumentos, mensagem, pacote_salvo, capsys):
    base = {"--cbo": "212405", "--uf": "DF", "--escolaridade": "superior_completo", "--experiencia": "5"}
    base |= dict(zip(argumentos[::2], argumentos[1::2], strict=True))
    with pytest.raises(SystemExit) as saida:
        main(["estimar", *[x for par in base.items() for x in par], "--pasta-modelo", str(pacote_salvo)])
    assert mensagem in str(saida.value) and str(saida.value).startswith("Erro:")


def test_cli_estimar_sem_modelo_pede_para_treinar(tmp_path):
    with pytest.raises(SystemExit, match="treinar"):
        main(["estimar", "--cbo", "212405", "--uf", "DF", "--escolaridade", "superior_completo",
              "--experiencia", "5", "--pasta-modelo", str(tmp_path / "nada")])


def test_cli_estimar_avisa_quando_o_ano_nao_bate_com_o_modelo(pacote_salvo, monkeypatch):
    import src.modelo_salarial.adapters.cli as cli

    monkeypatch.setattr(cli, "RAIZ", pacote_salvo.parent.parent)  # models/faixa_salarial_2026 → o de 2025
    destino = pacote_salvo.parent.parent / "models" / "faixa_salarial_2026"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.symlink_to(pacote_salvo)
    with pytest.raises(SystemExit, match="RAIS 2025, não 2026"):
        main(["estimar", "--cbo", "212405", "--uf", "DF", "--escolaridade", "superior_completo",
              "--experiencia", "5", "--ano", "2026"])


def test_pacote_antigo_pede_para_treinar_de_novo(pacote_salvo, tmp_path):
    import joblib

    from src.modelo_salarial.adapters.armazem_modelos import PacoteDesatualizado, carregar_pacote

    antigo = tmp_path / "antigo"
    antigo.mkdir()
    joblib.dump({"modelo": "sem tabelas"}, antigo / "modelo.joblib")
    with pytest.raises(PacoteDesatualizado, match="treinar"):
        carregar_pacote(antigo)
