import pytest

from sandbox.bancada import Cena


def test_parede_editada_intercepta_o_sensor_e_o_corpo():
    cena = Cena()
    cena.atualizar({"paredes": [{"x": 60, "y": 44, "largura": 40, "altura": 2}]})
    assert cena.sensor_frontal() == 200
    for _ in range(400):
        cena.passo(.02, 255, 255)
    assert cena.corpo.y >= 55
    assert cena.corpo.y < 57
    assert cena.sensor_frontal() is not None
    assert cena.retrato()["paredes"][0]["largura"] == 40
    cena.atualizar({"reset": True})
    assert cena.retrato()["paredes"] == []


def test_edicao_invalida_nao_altera_cena():
    cena = Cena()
    with pytest.raises(ValueError):
        cena.atualizar({"corpo": {"x": 50},
                        "paredes": [{"x": 150, "y": 40, "largura": 40, "altura": 2}]})
    assert cena.corpo.x == 80
