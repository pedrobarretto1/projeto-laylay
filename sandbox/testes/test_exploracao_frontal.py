from pathlib import Path
from shutil import copytree

import pytest

from sandbox.__main__ import Bancada
from sandbox.bancada import Cena


def test_manuseio_persistente_distingue_posturas_no_oled_com_pwm_zero(tmp_path):
    sketch = Path(__file__).resolve().parents[1] / "firmware_edicao/rosto_laylay"
    copytree(sketch, tmp_path / "firmware_edicao/rosto_laylay")
    bancada = Bancada(sketch, tmp_path)
    try:
        assert bancada.firmware, bancada.log_build
        with bancada.lock:
            consultar = bancada.firmware.consultar
            consultar("P HELLO 1 01234567")
            sequencia = 0

            def amostrar(gravidade, total):
                nonlocal sequencia
                for indice in range(total):
                    if indice % 10 == 0:
                        sequencia += 1
                        consultar(f"P FACE 1 01234567 {sequencia} 0 1 0 3500")
                    linhas = consultar(f"S 20 400 0 {gravidade} 0 0 0")
                    assert any(linha.startswith("E 0 0 ") for linha in linhas)
                return linhas

            amostrar("0 0 1", 130)
            quadros = set()
            for gravidade, postura in (
                ("0 1 0", "LATERAL"), ("1 0 0", "VERTICAL"), ("0 0 -1", "INVERTIDA"),
            ):
                assert f"I PROTESTO_{postura}" in amostrar(gravidade, 110)
                quadros.add(next(linha for linha in consultar("O") if linha.startswith("O ")))
            assert len(quadros) == 3
    finally:
        bancada.fechar()


@pytest.mark.parametrize("cenario", ["passageiro", "persistente", "parar_na_meia_volta", "caixa"])
def test_frente_escolhe_recuo_ou_meia_volta_medida(tmp_path, cenario):
    sketch = Path(__file__).resolve().parents[1] / "firmware_edicao/rosto_laylay"
    copytree(sketch, tmp_path / "firmware_edicao/rosto_laylay")
    bancada = Bancada(sketch, tmp_path)
    try:
        assert bancada.firmware, bancada.log_build
        with bancada.lock:
            consultar = bancada.firmware.consultar
            consultar("P HELLO 1 01234567")
            cena = Cena()
            cena.atualizar({"corpo": {"y": 52}, "paredes": [
                {"x": 30, "y": 36, "largura": 100, "altura": 2},
            ]})
            if cenario == "caixa":
                cena.atualizar({"paredes": [
                    {"x": 62, "y": 36, "largura": 36, "altura": 2},
                    {"x": 62, "y": 70, "largura": 36, "altura": 2},
                    {"x": 62, "y": 38, "largura": 2, "altura": 32},
                    {"x": 96, "y": 38, "largura": 2, "altura": 32},
                ]})
            fases = []
            rostos_em_espera = set()
            e = d = seq = 0
            for quadro in range(650 if cenario == "caixa" else 345):
                if quadro % 10 == 0:
                    seq += 1
                    consultar(f"P FACE 1 01234567 {seq} 0 1 0 3500")
                    consultar(f"P SENTRY 1 01234567 {seq} {int(quadro >= 120)} 1200")
                if cenario == "passageiro" and "RECUANDO" in fases:
                    cena.atualizar({"paredes": []})
                valores = " ".join(f"{v:.5f}" for v in cena.passo(.02, e, d))
                amostras = consultar(f"S 20 {cena.sensor_frontal() or -1} 0 {valores}")
                e, d = next(tuple(map(int, linha.split()[1:3]))
                            for linha in amostras if linha.startswith("E "))
                fase = next(linha.split()[1] for linha in amostras if linha.startswith("G "))
                if not fases or fase != fases[-1]:
                    fases.append(fase)
                if "RECUANDO" in fases and e > 0 and d > 0:
                    assert cenario != "caixa", fases
                    assert cena.sensor_frontal() > 120
                if cenario == "caixa" and fase == "ESPERA_BUSCA":
                    assert e == d == 0, fases
                    reacao = next(linha.split()[11] for linha in consultar("P GUARD 1 1")
                                  if linha.startswith("R GUARD "))
                    assert reacao == "IRRITADA", (fases, reacao)
                    if quadro % 25 == 0:
                        rostos_em_espera.update(linha for linha in consultar("O") if linha.startswith("O "))
                if cenario == "caixa" and fases.count("RECUANDO") >= 2:
                    break
                if cenario == "parar_na_meia_volta" and fase == "GIRANDO" and e * d < 0:
                    break
                if "RECUANDO" in fases and fase == "CONCLUIDA":
                    break
            assert "RECUANDO" in fases, fases
            if cenario == "persistente":
                assert "GIRANDO" in fases, fases
                assert "SEGUINDO" in fases, (fases, cena.corpo.yaw)
                assert 168 < cena.corpo.yaw < 192
            elif cenario == "passageiro":
                assert "BUSCANDO" not in fases, fases
            elif cenario == "caixa":
                assert "GIRANDO" in fases, fases
                assert "ESPERA_BUSCA" in fases, " → ".join(fases)
                assert fases.count("RECUANDO") >= 2, fases
                assert len(rostos_em_espera) > 1
            else:
                assert fase == "GIRANDO" and e * d < 0, fases
            consultar("P STOP")
            assert any(linha.startswith("E 0 0 ") for linha in consultar("S 20 90 0 0 0 1 0 0 0"))
            if cenario == "caixa":
                for quadro in range(240):
                    if quadro % 10 == 0:
                        seq += 1
                        consultar(f"P FACE 1 01234567 {seq} 0 1 0 3500")
                    assert any(linha.startswith("E 0 0 ") for linha in consultar("S 20 90 0 0 0 1 0 0 0"))
    finally:
        bancada.fechar()
