"""Resposta clara (agents#96): linha "Considerei", sugestão de próxima pergunta e ordem das seções."""

import pytest

from src.agentes.domain.intencao import cargo_dito
from src.agentes.domain.modelos import Intencao
from src.agentes.domain.resposta import (
    cortar_resposta,
    formatar_resposta,
    linha_considerei,
    sugestao_de_pergunta,
)
from tests.agentes.test_dominio import DADOS, EVIDENCIAS

SO_SALARIO = Intencao(salario=True, direitos=False)
SO_DIREITOS = Intencao(salario=False, direitos=True)
MISTA = Intencao(salario=True, direitos=True)
TEXTO_RAIS = "A mediana das mulheres é **R$ 7.000,00** [RAIS]."
TEXTO_LEI = "A Lei 14.611 exige igualdade [FONTE 1]."
COM_SALARIO = {**DADOS, "salario_informado": {"valor": 3000.0}}
PERGUNTA_LEI = "O que a lei diz sobre receber menos que um colega na mesma função?"


def test_considerei_com_uf_e_salario():
    linha = linha_considerei("Analistas de tecnologia da informação", "DF", 3000.0)
    assert linha == "**Considerei:** analistas de tecnologia da informação · DF · salário de R$ 3.000,00."


def test_considerei_brasil_convida_a_dizer_o_estado():
    linha = linha_considerei("Analistas de tecnologia da informação", "BR", 3000.0)
    assert linha == ("**Considerei:** analistas de tecnologia da informação · Brasil · salário de R$ 3.000,00. "
                     "Me diga o seu estado e eu refino.")


def test_considerei_sem_salario_omite_o_trecho():
    assert linha_considerei("Analistas", "SP", None) == "**Considerei:** analistas · SP."
    assert linha_considerei("Analistas", "BR", None) == (
        "**Considerei:** analistas · Brasil. Me diga o seu estado e eu refino.")


def test_considerei_so_com_dados_suficientes():
    com = formatar_resposta(TEXTO_RAIS, EVIDENCIAS, COM_SALARIO, contexto=SO_SALARIO)
    assert "**Considerei:** analistas de tecnologia da informação · DF · salário de R$ 3.000,00." in com
    sem = formatar_resposta(TEXTO_RAIS, EVIDENCIAS, {**DADOS, "suficiente": False}, contexto=SO_SALARIO)
    assert "Considerei" not in sem
    assert "Considerei" not in formatar_resposta(TEXTO_RAIS, EVIDENCIAS, DADOS)  # sem contexto, como antes


def test_resposta_de_direitos_nao_tem_considerei():
    assert "Considerei" not in formatar_resposta(TEXTO_LEI, EVIDENCIAS, None, contexto=SO_DIREITOS)


def test_sugestao_depois_de_salario():
    assert sugestao_de_pergunta(True, False) == PERGUNTA_LEI
    resposta = formatar_resposta(TEXTO_RAIS, EVIDENCIAS, DADOS, contexto=SO_SALARIO)
    assert resposta.endswith(f"**Que tal perguntar:** “{PERGUNTA_LEI}”")


def test_sugestao_depois_de_direitos():
    assert sugestao_de_pergunta(False, True) == "Quanto se ganha na minha área?"
    resposta = formatar_resposta(TEXTO_LEI, EVIDENCIAS, None, contexto=SO_DIREITOS)
    assert resposta.endswith("**Que tal perguntar:** “Quanto se ganha na minha área?”")


def test_sem_sugestao_em_resposta_mista_pergunta_e_abstencao():
    assert sugestao_de_pergunta(True, True) is None
    assert sugestao_de_pergunta(False, False) is None
    resposta = formatar_resposta(TEXTO_RAIS + "\n\n" + TEXTO_LEI, EVIDENCIAS, DADOS, contexto=MISTA)
    assert "Que tal perguntar" not in resposta and "**Considerei:**" in resposta


def test_ordem_das_secoes():
    resposta = formatar_resposta(TEXTO_RAIS, EVIDENCIAS, DADOS, contexto=SO_SALARIO)
    marcas = ["mediana das mulheres", "**Considerei:**", "**Limites dos dados**", "**Fontes**",
              "**Que tal perguntar:**"]
    posicoes = [resposta.index(m) for m in marcas]
    assert posicoes == sorted(posicoes)


def test_cortar_resposta_preserva_considerei_e_sugestao():
    corpo = "Texto longo. " * 200 + "[RAIS]."
    resposta = formatar_resposta(corpo, EVIDENCIAS, COM_SALARIO, contexto=SO_SALARIO)
    cortada = cortar_resposta(resposta, 600)
    assert len(cortada) <= 600
    assert "**Considerei:**" in cortada and "**Limites dos dados**" in cortada
    assert "**Fontes**" in cortada and cortada.endswith(f"“{PERGUNTA_LEI}”")


def test_considerei_nao_convida_quando_ela_citou_um_estado_sem_dados():
    dados = {**COM_SALARIO, "uf_pedida": "SP", "uf_usada": "BR"}
    resposta = formatar_resposta(TEXTO_RAIS, EVIDENCIAS, dados, contexto=SO_SALARIO)
    assert "**Considerei:** analistas de tecnologia da informação · Brasil · salário de R$ 3.000,00.\n" in resposta
    assert "Me diga o seu estado" not in resposta
    sem_estado = {**COM_SALARIO, "uf_pedida": "BR", "uf_usada": "BR"}
    assert "Me diga o seu estado e eu refino." in formatar_resposta(TEXTO_RAIS, EVIDENCIAS, sem_estado,
                                                                    contexto=SO_SALARIO)


@pytest.mark.parametrize("pergunta", [
    "Quanto eu deveria ganhar?", "Quanto ganho, será?", "Qual o salário médio?", "qual a media salarial",
    "quanto devo ganhar", "tô ganhando pouco?", "é normal ganhar isso?", "quanto uma pessoa ganha",
    "Quanto ganha uma mulher em SP?", "Quanto ganha uma pessoa promovida?",
])
def test_cargo_dito_falso_sem_cargo(pergunta):
    assert cargo_dito(pergunta) is False


@pytest.mark.parametrize("pergunta", [
    "quanto ganha uma astronauta?", "sou astronauta em SP", "atuo como cientista de dados",
    "sou engenheira de dados", "sou dev em sp", "quanto ganha uma enfermeira?", "sou gerente e ganho 9 mil",
    "trabalho como veterinária",
    "quanto ganha uma analista?", "atuo como astronauta", "cargo de astronauta, quanto ganha?",
])
def test_cargo_dito_verdadeiro_com_marcador_e_cargo(pergunta):
    assert cargo_dito(pergunta) is True


@pytest.mark.parametrize("pergunta", [
    "como saber se meu salario ta justo?", "como posso saber quanto ganhar?", "como funciona o salario?",
    "como estou de salario?", "quanto uma jovem ganha", "sou nova na empresa, ganho bem?", "sou muito mal paga?",
    "sou negra e ganho pouco", "uma colega ganha mais", "uma vaga de dados paga quanto",
])
def test_cargo_dito_falso_em_perguntas_comuns_com_como_e_adjetivos(pergunta):
    assert cargo_dito(pergunta) is False
