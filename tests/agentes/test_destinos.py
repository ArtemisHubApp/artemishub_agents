from src.agentes.domain.destinos import decidir_destino
from src.agentes.domain.leitura import Leitura


def _leitura(*assuntos: str) -> Leitura:
    return Leitura(
        assuntos=frozenset(assuntos),
        cargo=None,
        uf=None,
        salario_informado=None,
        refere_curriculo="curriculo" in assuntos,
        origem="regras",
    )


def _destino(*assuntos: str, curriculo: bool = False, cargo: bool = False) -> str:
    return decidir_destino(_leitura(*assuntos), tem_curriculo=curriculo, cargo_reconhecido=cargo)


def test_curriculo_vence_salario_com_curriculo_anexado():
    assert _destino("curriculo", "salario", curriculo=True) == "curriculo"


def test_curriculo_sem_anexo_pede_anexar():
    assert _destino("curriculo") == "anexar_curriculo"


def test_negociacao_vai_para_o_gancho():
    assert _destino("negociacao") == "negociacao"


def test_negociacao_vence_salario():
    assert _destino("negociacao", "salario", cargo=True) == "negociacao"


def test_salario_sem_cargo_pergunta():
    assert _destino("salario") == "perguntar"


def test_direitos_sem_cargo_consulta():
    assert _destino("direitos") == "consulta"


def test_salario_e_direitos_com_cargo_consulta():
    assert _destino("salario", "direitos", cargo=True) == "consulta"


def test_salario_e_direitos_sem_cargo_consulta():
    assert _destino("salario", "direitos") == "consulta"


def test_outro_e_fora_de_escopo():
    assert _destino("outro") == "fora_de_escopo"
