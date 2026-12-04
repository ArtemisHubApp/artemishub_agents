"""Linha de comando do modelo salarial: `uv run python -m src.modelo_salarial {baseline,comparar,treinar,estimar}`."""

from __future__ import annotations

import argparse
import os
import time
from pathlib import Path

from dotenv import load_dotenv

from src.modelo_salarial.adapters.arquivos import (
    RAIZ,
    ler_anos_estudo,
    ler_configuracao,
    ler_configuracao_modelo,
    ler_criterio_go,
    ler_ipca,
    ler_nomes_cbo,
    ler_rais,
    ler_referencia,
    md5_do_dvc,
)
from src.modelo_salarial.adapters.registro_mlflow import RegistroMlflow
from src.modelo_salarial.application.comparacao import comparar_modelos, tabela_markdown
from src.modelo_salarial.application.experimento_baseline import BASELINE_MENSAL, executar_baseline

GRUPOS = {("masculino", "branca"): "homens brancos", ("masculino", "todas"): "homens de todas as raças"}
REGIOES = {
    "norte": "Norte", "nordeste": "Nordeste", "centro_oeste": "Centro-Oeste", "sudeste": "Sudeste", "sul": "Sul",
    "brasil": "Brasil",
}
RACAS = {"nao_identificado": "raça não identificada", "indigena": "indígena", "ignorado": "raça não informada"}


def main(argv: list[str] | None = None) -> None:
    argumentos = _parser().parse_args(argv)
    if argumentos.comando == "baseline":
        _baseline(argumentos)
    elif argumentos.comando == "comparar":
        _comparar(argumentos)
    elif argumentos.comando == "treinar":
        _treinar(argumentos)
    elif argumentos.comando == "estimar":
        _estimar(argumentos)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m src.modelo_salarial", description=__doc__)
    comandos = parser.add_subparsers(dest="comando", required=True)
    baseline = comandos.add_parser("baseline", help="mede os baselines no teste e registra no MLflow")
    comparar = comandos.add_parser("comparar", help="compara famílias de modelos com o LazyPredict, numa amostra")
    treinar = comandos.add_parser("treinar", help="treina o modelo quantílico, calibra, avalia e decide o go/no-go")
    for comando in (baseline, comparar, treinar):
        comando.add_argument("--parquet", type=Path, help="padrão: data/processed/rais_stem_<ano>_brasil.parquet")
        comando.add_argument("--ano", type=int, default=2025)
    comparar.add_argument("--amostra-treino", type=int, default=40_000, help="pessoas sorteadas do treino")
    comparar.add_argument("--amostra-teste", type=int, default=10_000, help="pessoas sorteadas do teste")
    comparar.add_argument("--modelos", help="só estes modelos, separados por vírgula (padrão: todos)")
    comparar.add_argument("--saida", type=Path, help="também grava a tabela em Markdown neste arquivo")
    treinar.add_argument("--amostra-treino", type=int, help="treina com só N pessoas do treino (ensaio rápido)")
    treinar.add_argument("--pasta-modelo", type=Path, help="padrão: models/faixa_salarial_<ano>")
    treinar.add_argument("--pasta-agregados", type=Path, help="padrão: data/agregados")

    estimar = comandos.add_parser("estimar", help="faixa salarial para um perfil (sem sexo, raça ou idade)")
    estimar.add_argument("--cbo", required=True, help="código da ocupação, 6 dígitos (ex.: 212405)")
    estimar.add_argument("--uf", required=True, help="sigla do estado (ex.: DF)")
    estimar.add_argument("--escolaridade", required=True, help="ex.: medio_completo, superior_completo, mestrado")
    estimar.add_argument("--experiencia", type=float, required=True, help="anos de experiência na carreira")
    estimar.add_argument("--horas", type=float, help="jornada semanal contratada")
    estimar.add_argument("--tempo-empresa", type=float, help="anos na empresa atual")
    estimar.add_argument("--setor", help="divisão da CNAE, 2 dígitos (ex.: 62)")
    estimar.add_argument("--porte", help="faixa de tamanho do estabelecimento na RAIS (ex.: 05)")
    estimar.add_argument("--mes", help="mês de referência do IPCA, AAAA-MM (padrão: o último da tabela)")
    estimar.add_argument("--ano", type=int, default=2025, help="ano da RAIS do modelo (padrão: 2025)")
    estimar.add_argument("--pasta-modelo", type=Path, help="padrão: models/faixa_salarial_<ano>")
    return parser


def _baseline(argumentos: argparse.Namespace) -> None:
    dados, config, registro, versao = _carregar(argumentos)
    resultado = executar_baseline(dados, ler_anos_estudo(), config, registro, versao_dados=versao)
    for nome, metricas in resultado.items():
        geral = metricas["geral"]
        print(
            f"{nome}: MAE {_reais(geral.mae)} · MAPE {_br(f'{geral.mape:.1%}')} · "
            f"R² em log {_br(f'{geral.r2_log:.3f}')} · n {_br(f'{geral.n:,}')}"
        )
    # Mesmo critério do `treinar`, lido de [go] na configuração, para os dois não divergirem
    meta = (1 - ler_criterio_go().ganho_minimo) * resultado[BASELINE_MENSAL]["geral"].mae
    print(f"Meta do go (#52): MAE do modelo ≤ {_reais(meta)}")


def _comparar(argumentos: argparse.Namespace) -> None:
    from src.modelo_salarial.adapters.comparador_lazypredict import ComparadorLazyPredict

    dados, config, registro, versao = _carregar(argumentos)
    modelos = [m.strip() for m in argumentos.modelos.split(",")] if argumentos.modelos else None
    print("Comparando modelos, um de cada vez. Com a amostra padrão, leva alguns minutos...")
    tabela = comparar_modelos(
        dados,
        ler_anos_estudo(),
        config,
        ComparadorLazyPredict(semente=config.semente, modelos=modelos),
        registro,
        versao_dados=versao,
        n_treino=argumentos.amostra_treino,
        n_teste=argumentos.amostra_teste,
    )
    markdown = tabela_markdown(tabela)
    print(markdown)
    if argumentos.saida:
        argumentos.saida.write_text(markdown, encoding="utf-8")
        print(f"Tabela gravada em {argumentos.saida}")


def _treinar(argumentos: argparse.Namespace) -> None:
    from src.modelo_salarial.adapters.armazem_modelos import salvar_pacote
    from src.modelo_salarial.adapters.quantilico_hgb import QuantilicoHistGradientBoosting
    from src.modelo_salarial.application.experimento_modelo import treinar_e_avaliar

    inicio = time.monotonic()
    dados, config, registro, versao = _carregar(argumentos)
    config_modelo, min_grupo = ler_configuracao_modelo()
    criterio = ler_criterio_go()
    amostra = f" (amostra de {_br(f'{argumentos.amostra_treino:,}')} no treino)" if argumentos.amostra_treino else ""
    print(f"Treinando {len(config_modelo.quantis)} modelos quantílicos{amostra}. Pode levar vários minutos...")
    r = treinar_e_avaliar(
        dados,
        ler_anos_estudo(),
        config,
        config_modelo,
        criterio,
        min_grupo,
        QuantilicoHistGradientBoosting(config_modelo, semente=config.semente),
        registro,
        versao_dados=versao,
        referencia=ler_referencia(),
        amostra_treino=argumentos.amostra_treino,
        ano=argumentos.ano,
    )
    pasta = argumentos.pasta_modelo or RAIZ / "models" / f"faixa_salarial_{argumentos.ano}"
    salvar_pacote(r.pacote, pasta)
    # Agregado com no mínimo 30 vínculos por célula: pode ser versionado, como os de src/salarios.py
    agregado = (argumentos.pasta_agregados or RAIZ / "data" / "agregados") / f"diferenca_raca_{argumentos.ano}.csv"
    agregado.parent.mkdir(parents=True, exist_ok=True)
    r.pacote.tabelas.diferenca_bruta.to_csv(agregado, index=False)

    geral = r.metricas["geral"]
    meta = (1 - criterio.ganho_minimo) * r.mae_baseline
    cobertura_minima = criterio.cobertura_minima - criterio.tolerancia_cobertura
    print(f"MAE do modelo (P50):      {_reais(geral.mae)}   (baseline {_reais(r.mae_baseline)}, meta ≤ {_reais(meta)})")
    print(f"Ganho sobre o baseline:   {_br(f'{r.ganho:.1%}')}   (mínimo {_br(f'{criterio.ganho_minimo:.0%}')})")
    print(f"MAPE · R² em log:         {_br(f'{geral.mape:.1%}')} · {_br(f'{geral.r2_log:.3f}')}")
    print(
        f"Cobertura da faixa de 80%: {_br(f'{r.cobertura_80:.1%}')}   (mínimo {_br(f'{cobertura_minima:.1%}')}; "
        f"sem calibrar: {_br(f'{r.cobertura_80_sem_calibrar:.1%}')})"
    )
    print(f"Cobertura da faixa de 50%: {_br(f'{r.cobertura_50:.1%}')}")
    print(f"MAE sem a jornada:        {_reais(r.mae_sem_jornada)}   (com a jornada típica da CBO × UF)")
    print(f"Modelo salvo em {pasta}   ·   diferença por raça em {agregado}")
    print(f"Tempo total: {_br(f'{time.monotonic() - inicio:.0f}')} s")
    print(f"Veredito: {'GO ✅' if r.go else 'NO-GO ❌'}")


def _estimar(argumentos: argparse.Namespace) -> None:
    """Entrada inválida (CBO, UF, escolaridade, mês, pasta) mostra só a mensagem, sem o rastro do Python."""
    try:
        _mostrar_estimativa(argumentos)
    except (ValueError, FileNotFoundError) as erro:
        raise SystemExit(f"Erro: {erro}") from None


def _mostrar_estimativa(argumentos: argparse.Namespace) -> None:
    from src.modelo_salarial.adapters.armazem_modelos import carregar_pacote
    from src.modelo_salarial.application.estimar import estimar_faixa
    from src.modelo_salarial.domain.estimativa import Faixa, Perfil

    perfil = Perfil(
        cbo=argumentos.cbo,
        uf=argumentos.uf.upper(),
        escolaridade=argumentos.escolaridade,
        experiencia_anos=argumentos.experiencia,
        horas_semanais=argumentos.horas,
        tempo_empresa_anos=argumentos.tempo_empresa,
        setor=argumentos.setor,
        porte=argumentos.porte,
    )
    pasta = argumentos.pasta_modelo or RAIZ / "models" / f"faixa_salarial_{argumentos.ano}"
    pacote = carregar_pacote(pasta)
    ano_do_modelo = int(pacote.metadados["ano"])
    if argumentos.pasta_modelo is None and ano_do_modelo != argumentos.ano:
        raise ValueError(f"O modelo em {pasta} foi treinado com a RAIS {ano_do_modelo}, não {argumentos.ano}.")
    e = estimar_faixa(pacote, perfil, ler_ipca(), mes_referencia=argumentos.mes)

    def faixa(f: Faixa) -> str:
        return f"{_reais(f.p25, 0)} a {_reais(f.p75, 0)} (meio: {_reais(f.p50, 0)})"

    nome = ler_nomes_cbo().get(perfil.cbo, "")
    anos = _br(f"{perfil.experiencia_anos:g}")
    escolaridade = perfil.escolaridade.replace("_", " ")
    print(f"{nome} (CBO {perfil.cbo}) · {perfil.uf} · {escolaridade} · {anos} anos de experiência")
    vinculos = _br(f"{e.n_vinculos_recorte:,}")
    print(f"Valores de {e.mes_referencia} corrigidos pelo IPCA, base de 40 h por semana")
    print(f"Base: {vinculos} vínculos dessa profissão nesse estado na RAIS {e.ano} (treino)\n")
    horas = _br(f"{perfil.horas_semanais:g}") if perfil.horas_semanais else None
    print(f"Faixa para negociar: {faixa(e.referencia)}")
    if e.referencia_na_jornada:
        print(f"Na sua jornada de {horas} h: {faixa(e.referencia_na_jornada)}")

    referencia = (e.grupo_referencia.sexo, e.grupo_referencia.raca)
    grupo = GRUPOS.get(referencia, " ".join(referencia))
    print("\nDetalhes")
    print(f"  Referência ({grupo}, mesmo perfil): {faixa(e.referencia)}")
    print(f"  Mercado (mulheres, mesmo perfil):   {faixa(e.mercado)}")
    if e.referencia_na_jornada and e.mercado_na_jornada:  # as duas na mesma base, para comparar
        print(f"  Na sua jornada de {horas} h:")
        print(f"    Referência: {faixa(e.referencia_na_jornada)}")
        print(f"    Mercado:    {faixa(e.mercado_na_jornada)}")
    print(f"  A referência passa o mercado em {_br(f'{e.diferenca:.1%}')} no meio da faixa.")
    if e.diferenca_bruta_por_raca:
        print(f"  Diferença bruta por raça na família da CBO {perfil.cbo[:4]}, mulheres contra {grupo}:")
        for linha in e.diferenca_bruta_por_raca:
            onde = REGIOES.get(linha.abrangencia, linha.abrangencia)
            mulheres = _br(f"{linha.n_mulheres:,}")
            raca = RACAS.get(linha.raca, linha.raca)
            print(f"    {raca}: {_br(f'{linha.diferenca:+.1%}')} ({onde}, {mulheres} mulheres)")
        print(f"  {e.aviso_diferenca_bruta}")
    print("\nAvisos")
    for aviso in e.avisos:
        print(f"  - {aviso}")
    print(f"\nFonte: {e.fonte}")


def _carregar(argumentos: argparse.Namespace):
    load_dotenv()
    parquet = argumentos.parquet or RAIZ / "data" / "processed" / f"rais_stem_{argumentos.ano}_brasil.parquet"
    config, experimento, uri_padrao = ler_configuracao()
    registro = RegistroMlflow(os.getenv("MLFLOW_TRACKING_URI") or uri_padrao, experimento)
    versao = md5_do_dvc(parquet.with_name(parquet.name + ".dvc"))
    return ler_rais(parquet), config, registro, versao


def _reais(valor: float, casas: int = 2) -> str:
    return "R$ " + _br(f"{valor:,.{casas}f}")


def _br(numero: str) -> str:
    """Troca a pontuação americana (1,234.5) pela brasileira (1.234,5)."""
    return numero.replace(",", "_").replace(".", ",").replace("_", ".")
