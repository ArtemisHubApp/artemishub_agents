import pytest

from src.modelo_salarial.adapters.arquivos import ler_criterio_go
from src.modelo_salarial.domain.modelos import CriterioGo

CRITERIO = CriterioGo(ganho_minimo=0.15, cobertura_minima=0.80, tolerancia_cobertura=0.005)


def test_ganho_e_quanto_o_mae_cai_em_relacao_ao_baseline():
    assert CRITERIO.ganho(mae_modelo=3000.0, mae_baseline=4000.0) == pytest.approx(0.25)


@pytest.mark.parametrize(
    ("mae", "cobertura", "esperado"),
    [
        (3400.0, 0.81, True),    # ganho de 15% exatos e cobertura acima
        (3401.0, 0.81, False),   # ganho abaixo de 15%
        (3000.0, 0.795, True),   # cobertura no limite da tolerância
        (3000.0, 0.7949, False), # cobertura abaixo da tolerância
    ],
)
def test_go_precisa_de_ganho_e_de_cobertura(mae, cobertura, esperado):
    assert CRITERIO.decidir(mae_modelo=mae, mae_baseline=4000.0, cobertura_80=cobertura) is esperado


def test_le_o_criterio_do_repo():
    assert ler_criterio_go() == CRITERIO
