"""Garante que a imagem Docker dos agents empacote o modelo de faixa salarial e o IPCA (#122)."""

from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[2]


def test_dockerignore_libera_modelo_de_faixa_e_nao_bloqueia_config() -> None:
    linhas = [linha.strip() for linha in (RAIZ / ".dockerignore").read_text(encoding="utf-8").splitlines()]
    assert "models" not in linhas
    assert "models/*" in linhas
    assert "!models/faixa_salarial_2025" in linhas
    assert "config" not in linhas
    assert "config/*" not in linhas
    assert "config/ipca_numero_indice.csv" not in linhas


def test_agents_dockerfile_copia_ipca_e_modelo_de_faixa() -> None:
    conteudo = (RAIZ / "agents.Dockerfile").read_text(encoding="utf-8")
    assert "COPY config/ipca_numero_indice.csv ./config/ipca_numero_indice.csv" in conteudo
    assert "COPY models/faixa_salarial_2025 ./models/faixa_salarial_2025" in conteudo


def test_workflow_imagem_baixa_modelo_dvc_e_valida_health_antes_do_push() -> None:
    workflow = yaml.safe_load((RAIZ / ".github" / "workflows" / "image.yml").read_text(encoding="utf-8"))
    eventos = workflow.get("on") if "on" in workflow else workflow[True]
    paths_pr = eventos["pull_request"]["paths"]
    assert "models/*.dvc" in paths_pr
    assert "config/ipca_numero_indice.csv" in paths_pr

    passos = workflow["jobs"]["images"]["steps"]
    passo_dvc = next(
        (i, p)
        for i, p in enumerate(passos)
        if "dvc pull models/faixa_salarial_2025.dvc" in p.get("run", "")
    )
    assert "matrix.nome == 'agents'" in passo_dvc[1].get("if", "")

    passo_health = next(
        (i, p)
        for i, p in enumerate(passos)
        if "/health" in p.get("run", "") and "modelo_faixa" in p.get("run", "")
    )
    assert "matrix.nome == 'agents'" in passo_health[1].get("if", "")
    assert passo_dvc[0] < passo_health[0]

    passos_push_agents = [
        (i, p)
        for i, p in enumerate(passos)
        if p.get("uses", "").startswith("docker/build-push-action")
        and p.get("with", {}).get("push") in (True, "true")
        and "matrix.nome == 'agents'" in p.get("if", "")
    ]
    assert len(passos_push_agents) == 1
    assert passo_health[0] < passos_push_agents[0][0]
