"""`estimar_faixa` (#53): a faixa de referência e a de mercado para o perfil da usuária.

Abordagem de Oaxaca-Blinder: o modelo foi treinado com sexo e raça, mas aqui eles nunca vêm da usuária.
- **Referência:** o grupo de referência (padrão: homem branco) com o mesmo perfil. É o alvo para negociar.
- **Mercado:** mulheres com o mesmo perfil, combinando as raças pela proporção no treino (a raça da usuária
  não é perguntada).
As duas faixas são o P25–P75 calibrado, em reais por mês na base de 40 h, corrigidos pelo IPCA.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date

import pandas as pd

from src.modelo_salarial.application.experimento_modelo import PacoteModelo
from src.modelo_salarial.application.tabelas import BRASIL
from src.modelo_salarial.domain.estimativa import (
    FONTE,
    DiferencaPorRaca,
    EstimativaFaixa,
    Faixa,
    Perfil,
    combinar_por_pesos,
    corrigir_pelo_ipca,
    mensal_40h,
)
from src.modelo_salarial.domain.modelos import REGIAO_DA_UF, TODAS, GrupoReferencia
from src.rais_dataset import ESCOLARIDADE

CODIGO_DA_ESCOLARIDADE = {texto: int(codigo) for codigo, texto in ESCOLARIDADE.items()}
MULHERES = "feminino"
MINIMO_RECORTE = 30
"""O mesmo N_MINIMO de src/salarios.py: abaixo disso, a resposta avisa que há poucos dados."""

AVISO_DIFERENCA_BRUTA = (
    "A diferença por raça compara medianas sem controlar ocupação exata, escolaridade, experiência ou jornada; "
    "não é a diferença para o seu perfil."
)
AVISO_SEM_JORNADA = "Sem a sua jornada, os valores estão na base de 40 h por semana."
AVISOS_FIXOS = (
    "A faixa de referência é um piso conservador: parte da desigualdade fica 'explicada' pela própria ocupação "
    "e pelo nível em que as mulheres são enquadradas.",
    "No treino, a experiência é estimada pela idade menos os anos de estudo; a sua experiência real pode ser "
    "diferente, principalmente depois de pausas na carreira.",
    "Os dados cobrem só o emprego formal (carteira assinada) registrado na RAIS.",
)


def estimar_faixa(
    pacote: PacoteModelo,
    perfil: Perfil,
    indices_ipca: Mapping[str, float],
    mes_referencia: str | None = None,
    referencia: GrupoReferencia | None = None,
) -> EstimativaFaixa:
    """O ano da RAIS (base do IPCA e da fonte) vem do pacote, nunca de fora: um modelo de 2026 usa a base de 2026.

    `referencia` troca o grupo das faixas para análise. A diferença por raça foi calculada no treino contra o grupo
    do pacote; com outro grupo, ela não é devolvida, para o rótulo nunca ficar errado.
    """
    treinado = pacote.tabelas.referencia
    referencia = referencia or treinado
    ano_base = int(pacote.metadados["ano"])
    pesos = pacote.tabelas.pesos
    entrada = montar_entrada(pacote, perfil)

    mercado_log = _faixa_combinada(pacote, entrada, MULHERES, pesos[MULHERES])
    if referencia.raca == TODAS:
        referencia_log = _faixa_combinada(pacote, entrada, referencia.sexo, pesos[referencia.sexo])
    else:
        referencia_log = _faixa_combinada(pacote, entrada, referencia.sexo, {referencia.raca: 1.0})

    correcao = corrigir_pelo_ipca(indices_ipca, ano_base, mes_referencia, hoje=date.today())
    mercado = _em_reais(mercado_log).vezes(correcao.fator)
    faixa_referencia = _em_reais(referencia_log).vezes(correcao.fator)
    horas = perfil.horas_semanais
    n_recorte = pacote.tabelas.valores_padrao.vinculos(perfil.cbo, perfil.uf)

    return EstimativaFaixa(
        perfil=perfil,
        grupo_referencia=referencia,
        referencia=faixa_referencia,
        mercado=mercado,
        diferenca=faixa_referencia.p50 / mercado.p50 - 1,
        referencia_na_jornada=faixa_referencia.na_jornada(horas) if horas else None,
        mercado_na_jornada=mercado.na_jornada(horas) if horas else None,
        diferenca_bruta_por_raca=_diferenca_bruta(pacote, perfil) if referencia == treinado else (),
        aviso_diferenca_bruta=AVISO_DIFERENCA_BRUTA,
        mes_referencia=correcao.mes,
        fator_ipca=correcao.fator,
        n_vinculos_recorte=n_recorte,
        avisos=_avisos(pacote, perfil, n_recorte, correcao.aviso, referencia != treinado),
        fonte=FONTE.format(ano=ano_base),
        ano=ano_base,
    )


def montar_entrada(pacote: PacoteModelo, perfil: Perfil) -> dict[str, str | float]:
    """As variáveis do modelo para o perfil, sem sexo e raça. O que faltar vem do típico da CBO × UF no treino."""
    if perfil.cbo not in pacote.tabelas.valores_padrao.por_cbo.index:
        raise ValueError(f"CBO desconhecida no treino: {perfil.cbo!r} (use o código de 6 dígitos).")
    if perfil.uf not in REGIAO_DA_UF:
        raise ValueError(f"UF desconhecida: {perfil.uf!r} (use a sigla, como 'DF').")
    if perfil.escolaridade not in CODIGO_DA_ESCOLARIDADE:
        opcoes = ", ".join(CODIGO_DA_ESCOLARIDADE)
        raise ValueError(f"escolaridade desconhecida: {perfil.escolaridade!r}. Opções: {opcoes}.")
    tipico = pacote.tabelas.valores_padrao.para(perfil.cbo, perfil.uf)
    tempo = perfil.tempo_empresa_anos * 12 if perfil.tempo_empresa_anos is not None else tipico["tempo_emprego_meses"]
    return {
        "cbo": perfil.cbo,
        "uf": perfil.uf,
        "cnae_divisao": perfil.setor or tipico["cnae_divisao"],
        "escolaridade_codigo": CODIGO_DA_ESCOLARIDADE[perfil.escolaridade],
        "experiencia_potencial": perfil.experiencia_anos,
        "tempo_emprego_meses": tempo,
        "tamanho_estabelecimento": perfil.porte or tipico["tamanho_estabelecimento"],
    }


def _faixa_combinada(
    pacote: PacoteModelo, entrada: dict[str, str | float], sexo: str, pesos_raca: Mapping[str, float]
) -> dict[str, float]:
    """P25, P50 e P75 calibrados (em log do salário por hora) para o sexo, combinando as raças pelos pesos."""
    racas = list(pesos_raca)
    linhas = pd.DataFrame([entrada | {"sexo": sexo, "raca_cor": raca} for raca in racas])
    previsto = pacote.regressor.prever(pacote.codificacao.montar(linhas))
    faixa = pacote.conformal.aplicar(previsto, linhas[["sexo", "raca_cor"]])
    faixa.index = racas
    return {
        quantil: combinar_por_pesos(faixa[coluna].to_dict(), pesos_raca)
        for quantil, coluna in (("p25", "baixo_50"), ("p50", "p50"), ("p75", "alto_50"))
    }


def _em_reais(faixa_log: dict[str, float]) -> Faixa:
    return Faixa(mensal_40h(faixa_log["p25"]), mensal_40h(faixa_log["p50"]), mensal_40h(faixa_log["p75"]))


def _diferenca_bruta(pacote: PacoteModelo, perfil: Perfil) -> tuple[DiferencaPorRaca, ...]:
    """Para cada raça, a linha da região da UF; sem ela, a do Brasil. Só células com o mínimo de vínculos."""
    tabela = pacote.tabelas.diferenca_bruta
    da_familia = tabela[tabela["cbo_familia"] == perfil.cbo[:4]]
    linhas = []
    for raca in sorted(da_familia["raca_cor"].unique()):
        da_raca = da_familia[da_familia["raca_cor"] == raca].set_index("abrangencia")
        for abrangencia in (REGIAO_DA_UF[perfil.uf], BRASIL):
            if abrangencia in da_raca.index:
                linha = da_raca.loc[abrangencia]
                linhas.append(DiferencaPorRaca(raca, float(linha["diferenca"]), abrangencia, int(linha["n_mulheres"])))
                break
    return tuple(linhas)


def _avisos(
    pacote: PacoteModelo, perfil: Perfil, n_recorte: int, aviso_ipca: str | None, outra_referencia: bool
) -> tuple[str, ...]:
    avisos = list(AVISOS_FIXOS)
    if outra_referencia:
        avisos.append("A diferença por raça não aparece: ela foi calculada contra outro grupo de referência.")
    if n_recorte < MINIMO_RECORTE:
        avisos.append(
            f"Há poucos dados para essa profissão nesse estado ({n_recorte} vínculos no treino); "
            "a estimativa se apoia em profissões e estados parecidos."
        )
    if perfil.cbo not in pacote.codificacao.categorias["cbo"]:
        avisos.append("Essa profissão tem poucos vínculos no Brasil e entra no modelo junto com outras raras.")
    if perfil.horas_semanais is None:
        avisos.append(AVISO_SEM_JORNADA)
    if aviso_ipca:
        avisos.append(aviso_ipca)
    return tuple(avisos)
