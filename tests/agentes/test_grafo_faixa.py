"""O grafo com o estimador de faixa (#54), com dublês: o que chega ao modelo, lembrança, convite e validação."""

import pytest

from src.agentes.adapters.memoria import MemoriaEmProcesso
from src.agentes.application.grafo import construir_grafo, responder
from src.agentes.domain.perfil import PerfilInformado
from src.agentes.domain.validacao import validar
from tests.agentes.test_dominio import DADOS
from tests.agentes.test_grafo import BuscadorFake, ConsultaFake, RedatorFake

FAIXA = {
    "referencia": {"p25": 5000.0, "p50": 7000.0, "p75": 9000.0},
    "mercado": {"p25": 4500.0, "p50": 6300.0, "p75": 8100.0},
    "na_jornada": None,
    "horas_semanais": None,
    "diferenca_pct": 11.1,
    "grupo_referencia": "homens brancos",
    "diferenca_bruta_por_raca": [
        {"raca": "preta", "diferenca_pct": -14.6, "abrangencia": "centro_oeste", "n_mulheres": 120, "tipo": "bruta"},
    ],
    "aviso_diferenca_bruta": "A diferença por raça compara medianas; não é a diferença para o seu perfil.",
    "salario_informado": None,
    "avisos": ["A faixa de referência é um piso conservador."],
    "mes_referencia": "2026-09",
    "fonte": "RAIS Vínculos 2025, MTE/PDET",
    "ano": 2025,
}
COMPLETA = ("Quanto ganha uma analista de sistemas no DF? Tenho mestrado, 4 anos de experiência e faço 36 horas "
            "semanais.")


class EstimadorFake:
    def __init__(self, faixa=FAIXA):
        self.chamadas, self.faixa = [], faixa

    def estimar(self, cbo, uf, perfil, salario):
        self.chamadas.append((cbo, uf, perfil, salario))
        return self.faixa


def _grafo(estimador, memoria=None):
    return construir_grafo(BuscadorFake(), ConsultaFake(), RedatorFake(), memoria=memoria, estimador=estimador)


def test_jornada_experiencia_e_escolaridade_chegam_ao_modelo():
    estimador = EstimadorFake()
    estado = responder(_grafo(estimador), COMPLETA)
    assert estimador.chamadas == [("212405", "DF", PerfilInformado(36.0, 4.0, "mestrado"), None)]
    parametros = estado["parametros"]
    assert (parametros.horas_semanais, parametros.experiencia_anos, parametros.escolaridade) == (36.0, 4.0, "mestrado")
    assert estado["validacao"].aprovado and "R$ 7.000,00" in estado["resposta_final"]


def test_rastreio_nao_leva_os_valores_do_perfil():
    class Rastreador:
        def __init__(self):
            self.etapas = []

        def etapa(self, nome, tipo, entrada):
            self.etapas.append((nome, entrada))
            return _Etapa()

    class _Etapa:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def registrar(self, *_):
            pass

    rastreador = Rastreador()
    grafo = construir_grafo(BuscadorFake(), ConsultaFake(), RedatorFake(), rastreador, estimador=EstimadorFake())
    responder(grafo, COMPLETA)
    entrada = dict(rastreador.etapas)["estimar-faixa"]
    assert entrada["perfil_informado"] == ["horas_semanais", "experiencia_anos", "escolaridade"]
    assert "36" not in str(entrada) and "mestrado" not in str(entrada)


def test_sem_escolaridade_e_experiencia_nao_chama_o_modelo_e_convida():
    estimador = EstimadorFake()
    estado = responder(_grafo(estimador), "Quanto ganha uma analista de sistemas no DF?")
    assert estimador.chamadas == []
    assert estado["dados_salariais"]["faixa_faltando"] == ["escolaridade", "experiencia"]
    resposta = estado["resposta_final"]
    assert "Se me disser a sua escolaridade e há quanto tempo você atua na área" in resposta
    assert "Referência provisória" not in resposta  # o redator padrão não usa; o prompt da Análise vê a linha


def test_sem_modelo_o_fluxo_e_o_de_antes():
    estado = responder(_grafo(None), COMPLETA)
    assert "faixa" not in estado["dados_salariais"] and estado["validacao"].aprovado


def test_modelo_que_nao_estima_mantem_a_rais():
    estado = responder(_grafo(EstimadorFake(faixa=None)), COMPLETA)
    assert estado["dados_salariais"]["faixa"] is None and estado["dados_salariais"]["por_sexo"]
    assert "o modelo não estimou" in " ".join(estado["passos"])


def test_perfil_lembrado_na_mesma_ocupacao():
    estimador, memoria = EstimadorFake(), MemoriaEmProcesso()
    grafo = _grafo(estimador, memoria)
    responder(grafo, COMPLETA, sessao="s1")
    responder(grafo, "Quanto ganha uma analista de sistemas em SP?", sessao="s1")
    assert estimador.chamadas[-1] == ("212405", "SP", PerfilInformado(36.0, 4.0, "mestrado"), None)


def test_dito_agora_vale_mais_que_o_lembrado():
    estimador, memoria = EstimadorFake(), MemoriaEmProcesso()
    grafo = _grafo(estimador, memoria)
    responder(grafo, COMPLETA, sessao="s1")
    responder(grafo, "e se eu fizer 40h, quanto ganha uma analista de sistemas no DF?", sessao="s1")
    assert estimador.chamadas[-1][2] == PerfilInformado(40.0, 4.0, "mestrado")


def test_perfil_nao_passa_para_ocupacao_nova():
    estimador, memoria = EstimadorFake(), MemoriaEmProcesso()
    grafo = _grafo(estimador, memoria)
    responder(grafo, COMPLETA, sessao="s1")
    responder(grafo, "Quanto ganha uma cientista de dados no DF?", sessao="s1")  # cargo que o dublê não acha
    assert len(estimador.chamadas) == 1


def test_lembranca_guarda_o_perfil_e_o_cbo():
    estado = responder(_grafo(EstimadorFake()), COMPLETA)
    lembranca = estado["lembranca_nova"]
    assert lembranca.cbo == "212405" and lembranca.perfil == PerfilInformado(36.0, 4.0, "mestrado")


@pytest.mark.parametrize(("texto", "aprovado"), [
    ("Mulheres pretas ganham 14,6% menos nessa família [RAIS].", False),
    ("Mulheres pretas ganham 14,6% menos nessa família, numa diferença bruta [RAIS].", True),
])
def test_diferenca_por_raca_tambem_precisa_ser_bruta(texto, aprovado):
    dados = {**DADOS, "diferenca_bruta_mediana_pct": None, "faixa": FAIXA}
    assert validar(texto, [], dados).aprovado is aprovado


def test_validacao_aceita_os_numeros_da_faixa_e_recusa_os_inventados():
    dados = {**DADOS, "faixa": FAIXA}
    certo = "A faixa para negociar vai de R$ 5.000,00 a R$ 9.000,00, diferença bruta [RAIS]."
    assert validar(certo, [], dados).aprovado
    assert not validar("A faixa para negociar vai até R$ 9.500,00, diferença bruta [RAIS].", [], dados).aprovado


def test_resposta_mostra_so_a_faixa_para_negociar():
    """Decisão do grupo (#102): o grupo de referência e o mercado ficam para quando ela pedir detalhes."""
    resposta = responder(_grafo(EstimadorFake()), COMPLETA)["resposta_final"]
    assert "faixa para negociar vai de R$ 5.000,00 a R$ 9.000,00" in resposta
    assert "homens brancos" not in resposta and "R$ 6.300,00" not in resposta  # 6.300 é o meio do mercado


def test_prompt_da_analise_marca_os_detalhes():
    from src.agentes.domain.rascunho import _linhas_da_faixa

    linhas = _linhas_da_faixa(FAIXA)
    assert "homens brancos" not in linhas[0]
    assert all("só se ela pedir" in linha for linha in linhas if "homens brancos" in linha or "mercado" in linha)


# #110: mensagem só com dado do perfil, sem cargo, continua a conversa em vez de trocar a ocupação
EDIFICACOES = {"cbo": "312320", "cbo_nome": "Técnico em edificações", "cbo_familia": "3123",
               "cbo_familia_nome": "Técnicos em construção civil (edificações)"}


class ConsultaQueAchaQualquerCoisa(ConsultaFake):
    """Como a busca aproximada da CBO real: qualquer palavra que não é analista cai numa ocupação qualquer."""

    def buscar_ocupacao(self, termo):
        return super().buscar_ocupacao(termo) or [EDIFICACOES]

    def buscar_ocupacao_por_grupos(self, grupos):
        return super().buscar_ocupacao_por_grupos(grupos) or ([EDIFICACOES] if grupos else [])


def _conversa(*perguntas):
    estimador, consulta = EstimadorFake(), ConsultaQueAchaQualquerCoisa()
    grafo = construir_grafo(BuscadorFake(), consulta, RedatorFake(), memoria=MemoriaEmProcesso(), estimador=estimador)
    estados = [responder(grafo, pergunta, sessao="s1") for pergunta in perguntas]
    return estados[-1], estimador, consulta


@pytest.mark.parametrize("continuacao", [
    "são 30 horas semanais, não 40",
    "na verdade são 30 horas semanais",
    "trabalho 30 horas por semana",
])
def test_so_a_jornada_depois_da_pergunta_completa_mantem_ocupacao_e_perfil(continuacao):
    estado, estimador, _ = _conversa(COMPLETA, continuacao)
    assert estimador.chamadas[-1] == ("212405", "DF", PerfilInformado(30.0, 4.0, "mestrado"), None)
    assert estado["parametros"].cbo_familia == "2124" and estado["validacao"].aprovado


def test_so_a_escolaridade_depois_completa_o_perfil_lembrado():
    _, estimador, _ = _conversa("Quanto ganha uma analista de sistemas no DF? Tenho 4 anos de experiência.",
                                "tenho mestrado")
    assert estimador.chamadas[-1] == ("212405", "DF", PerfilInformado(None, 4.0, "mestrado"), None)


def test_ocupacao_nova_citada_junto_com_o_perfil_ainda_troca():
    _, _, consulta = _conversa(COMPLETA, "com mestrado, quanto ganha um técnico em edificações?")
    assert consulta.consultas[-1][0] == "3123"


def test_so_o_perfil_sem_conversa_anterior_nao_busca_ocupacao():
    estado, estimador, consulta = _conversa("são 30 horas semanais, não 40")
    assert consulta.consultas == [] and estimador.chamadas == []
    assert estado["intencao"].fora_de_escopo
