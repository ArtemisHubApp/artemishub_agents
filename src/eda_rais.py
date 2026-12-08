"""Análise Exploratória de Dados (EDA) do Dataset RAIS STEM 2025 (issues #3 e #101).

Alinhado com o dataset gerado em `src.rais_dataset` e `src.rais_brasil` (PR #19):
- Vínculos formais em ocupações STEM do setor privado no Brasil (ano-base 2025).
- 65 famílias da CBO em 3 níveis (gestão, superior, técnico) e 13 áreas STEM.
- Colunas: remuneracao_media, sexo, raca_cor, escolaridade, idade, tempo_emprego_meses,
  horas_contratuais, uf, stem_area, nivel, cbo_familia, tipo_contrato, etc.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data" / "processed"
STEM_CBO_PATH = CONFIG_DIR / "stem_cbo.csv"
SALARIO_MINIMO_2025 = 1518.00


def calcular_percentil(valores_ordenados: list[float], p: float) -> float:
    """Interpolação linear para cálculo de percentis."""
    if not valores_ordenados:
        return 0.0
    n = len(valores_ordenados)
    if n == 1:
        return valores_ordenados[0]
    rank = (p / 100.0) * (n - 1)
    k = int(rank)
    d = rank - k
    if k + 1 < n:
        return valores_ordenados[k] + d * (valores_ordenados[k + 1] - valores_ordenados[k])
    return valores_ordenados[-1]


def estatisticas_descritivas(valores: list[float]) -> dict[str, float]:
    """Sumário estatístico completo (média, desvio, mediana, percentis, IQR e assimetria)."""
    if not valores:
        return {
            "n": 0,
            "media": 0,
            "desvio": 0,
            "mediana": 0,
            "p10": 0,
            "p25": 0,
            "p75": 0,
            "p90": 0,
            "iqr": 0,
            "assimetria": 0,
        }

    vals = sorted(valores)
    n = len(vals)
    media = sum(vals) / n
    var = sum((x - media) ** 2 for x in vals) / (n - 1) if n > 1 else 0.0
    desvio = math.sqrt(var)

    p10 = calcular_percentil(vals, 10)
    p25 = calcular_percentil(vals, 25)
    mediana = calcular_percentil(vals, 50)
    p75 = calcular_percentil(vals, 75)
    p90 = calcular_percentil(vals, 90)
    iqr = p75 - p25

    if desvio > 0 and n > 2:
        assimetria = (n / ((n - 1) * (n - 2))) * sum(((x - media) / desvio) ** 3 for x in vals)
    else:
        assimetria = 0.0

    return {
        "n": n,
        "media": round(media, 2),
        "desvio": round(desvio, 2),
        "mediana": round(mediana, 2),
        "p10": round(p10, 2),
        "p25": round(p25, 2),
        "p75": round(p75, 2),
        "p90": round(p90, 2),
        "iqr": round(iqr, 2),
        "assimetria": round(assimetria, 2),
    }


def carregar_familias_stem(caminho: Path = STEM_CBO_PATH) -> dict[str, dict[str, str]]:
    """Lê as 65 famílias STEM de config/stem_cbo.csv."""
    familias: dict[str, dict[str, str]] = {}
    if caminho.exists():
        with open(caminho, encoding="utf-8") as f:
            linhas = f.read().splitlines()
            if linhas:
                for linha in linhas[1:]:
                    partes = [p.strip() for p in linha.split(",")]
                    if len(partes) >= 3:
                        familias[partes[0]] = {"nivel": partes[1], "area": partes[2]}
    return familias


def calcular_gap_salarial(
    salarios_homens: list[float],
    salarios_mulheres: list[float],
    min_amostra: int = 10,
) -> dict[str, Any]:
    """Calcula as métricas de disparidade salarial por sexo para o RF-08.

    - Gap Médio Não Ajustado (%): (Média_H - Média_M) / Média_H * 100
    - Gap Mediano Não Ajustado (%): (Med_H - Med_M) / Med_H * 100
    - Razão de Paridade (padrão): Med_M / Med_H (e `razao_paridade_media` pela média)
    - Supressão estatística simples quando `n < min_amostra` por sexo (sem agregação regional).
    """
    nm = len(salarios_homens)
    nw = len(salarios_mulheres)

    if nm < min_amostra or nw < min_amostra:
        return {
            "status": "amostra_insuficiente",
            "n_homens": nm,
            "n_mulheres": nw,
            "gap_medio_pct": None,
            "gap_mediano_pct": None,
            "razao_paridade": None,
            "razao_paridade_media": None,
            "confiavel": False,
        }

    st_m = estatisticas_descritivas(salarios_homens)
    st_w = estatisticas_descritivas(salarios_mulheres)

    media_m = st_m["media"]
    media_w = st_w["media"]
    med_m = st_m["mediana"]
    med_w = st_w["mediana"]

    gap_medio = round(((media_m - media_w) / media_m) * 100.0, 2) if media_m > 0 else None
    gap_mediano = round(((med_m - med_w) / med_m) * 100.0, 2) if med_m > 0 else None
    paridade_mediana = round(med_w / med_m, 4) if med_m > 0 else None
    paridade_media = round(media_w / media_m, 4) if media_m > 0 else None

    return {
        "status": "confiavel",
        "n_homens": nm,
        "n_mulheres": nw,
        "pct_mulheres": round(nw / (nm + nw) * 100.0, 1),
        "media_homens": media_m,
        "media_mulheres": media_w,
        "mediana_homens": med_m,
        "mediana_mulheres": med_w,
        "gap_medio_pct": gap_medio,
        "gap_mediano_pct": gap_mediano,
        "razao_paridade": paridade_mediana,
        "razao_paridade_media": paridade_media,
        "confiavel": True,
    }


if __name__ == "__main__":
    print("=== MÓDULO EDA RAIS STEM 2025 (ISSUES #3 / #101) ===")
    familias = carregar_familias_stem()
    print(f"Famílias STEM carregadas de config/stem_cbo.csv: {len(familias)}")
