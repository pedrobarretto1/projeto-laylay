from pathlib import Path
from shutil import copytree
from threading import Thread
from types import SimpleNamespace
import time

import pytest

from mente_laylay.autonomia import companhia_corporal
from mente_laylay.autonomia.companhia_corporal import ReacaoFrontalCompanhia
from mente_laylay.autonomia.orquestracao_cooperativa import OrquestradorCooperativoRuntime
from mente_laylay.autonomia.quadro_cooperacao import QuadroCooperacaoRuntime
from mente_laylay.cognicao.decisao_corporal import IntencaoCorporal
from mente_laylay.especialistas.corpo_motor_runtime import criar_corpo_motor_runtime
from mente_laylay.integracao.composicao_rosto_oled import criar_composicao_rosto_oled_runtime
from mente_laylay.memoria_mental.estado_compartilhado_runtime import criar_estado_compartilhado_runtime
from sandbox.__main__ import Bancada, ClienteCorpo, ServidorCorpo, ambiente_laylay_virtual


def retrato(consulta, mm, *, sessao="corpo-a", estado="VALIDA"):
    return {"sessao": sessao, "sensores": {"recente": True, "consulta_id": consulta,
            "recebida_em_monotonic": consulta / 5,
            "leituras": {"frente": {"estado": estado, "mm": mm, "idade_ms": 20, "status": 0}}}}


def test_aproximacao_exige_novas_amostras_e_dispara_uma_vez_ate_afastar():
    frente = ReacaoFrontalCompanhia()
    assert frente.observar(retrato(1, 700)) is None
    assert frente.observar(retrato(2, 240)) is None
    assert frente.observar(retrato(2, 240)) is None
    evento = frente.observar(retrato(3, 235))
    assert evento == 235
    frente.consumir()
    assert frente.observar(retrato(4, 234)) is None
    assert frente.observar(retrato(5, 700)) is None
    assert frente.observar(retrato(6, 700)) is None
    assert frente.observar(retrato(7, 239)) is None
    assert frente.observar(retrato(8, 239)) == 239


@pytest.mark.parametrize("estado", ["EXPIRADA", "ERRO_I2C", "AUSENTE"])
def test_amostra_sem_qualidade_nao_confirma_aproximacao(estado):
    frente = ReacaoFrontalCompanhia()
    assert frente.observar(retrato(1, 700)) is None
    assert frente.observar(retrato(2, 150)) is None
    assert frente.observar(retrato(3, 150, estado=estado)) is None
    assert frente.observar(retrato(4, 150)) is None


def test_reconexao_nao_herda_referencia_da_sessao_anterior():
    frente = ReacaoFrontalCompanhia()
    assert frente.observar(retrato(1, 700)) is None
    assert frente.observar(retrato(2, 240, sessao="corpo-b")) is None
    assert frente.observar(retrato(3, 240, sessao="corpo-b")) is None


@pytest.mark.parametrize(("intencao", "parede_y", "rodas", "estilo"), [
    ("atenta", 40, [-175, 175, 380], 9),
    ("descansar", 40, [-180, 180, 570], 5),
    ("curiosa", 24, [175, 190, 780], 10),
])
def test_companhia_reage_pela_composicao_do_corpo_virtual(tmp_path, monkeypatch, intencao, parede_y, rodas, estilo):
    sketch = Path(__file__).resolve().parents[2] / "sandbox/firmware_edicao/rosto_laylay"
    copytree(sketch, tmp_path / "firmware_edicao/rosto_laylay")
    bancada = Bancada(sketch, tmp_path)
    servidor = ServidorCorpo(("127.0.0.1", 0), ClienteCorpo)
    servidor.bancada = bancada
    Thread(target=servidor.serve_forever, daemon=True).start()
    for chave, valor in ambiente_laylay_virtual(servidor.server_address[1], bancada.token).items():
        if chave.startswith("LAYLAY_"):
            monkeypatch.setenv(chave, valor)

    estado = criar_estado_compartilhado_runtime()

    def procurar_placa():
        pytest.fail("A composição de teste tentou descobrir hardware físico")

    transporte = criar_composicao_rosto_oled_runtime(
        estado=estado, listar_portas=procurar_placa,
        observabilidade=SimpleNamespace(relatar_falha=lambda *_, **__: None),
        busca_obstaculos_getter=lambda sessao: companhia.autorizar_busca_obstaculos(sessao),
    )
    corpo = criar_corpo_motor_runtime(
        transporte=transporte, estado=estado, perfil_corporal="exploracao_chao",
        companhia_bancada_ao_iniciar=True, passeio_bancada_ao_iniciar=True,
        prioridade_interacao_getter=lambda: intencao == "atenta",
    )
    companhia = corpo.companhia
    companhia.coordenador = OrquestradorCooperativoRuntime(
        quadro=QuadroCooperacaoRuntime(modo="ativo", log=lambda _: None),
        clipboard_snapshot=lambda: {}, clipboard_getter=lambda: "",
        executar_intencao=lambda *_: False, resolver_caminho=lambda s: s,
        falar=lambda *_: pytest.fail("O gesto tentou falar"), log=lambda _: None,
    )
    companhia.coordenador.governanca.registrar_autorizador_escopo("corpo_companhia", companhia.autorizar_escopo)
    if intencao != "atenta":
        # Seleciona a intenção para reproduzir repouso/curiosidade sem esperar
        # o ritmo espontâneo. Da proposta corporal até o firmware, o fluxo é real.
        monkeypatch.setattr(companhia_corporal, "decidir_intencao_corporal",
                            lambda *_, **__: IntencaoCorporal(intencao, "ritmo_controlado", 30, 0, 1))

    def posicionar_parede(y):
        with bancada.lock:
            bancada.cena.atualizar({"paredes": [{"x": 30, "y": y, "largura": 100, "altura": 2}]})

    try:
        assert bancada.firmware, bancada.log_build
        posicionar_parede(10)
        limite = time.monotonic() + 5
        while time.monotonic() < limite:
            assert transporte.sincronizar()
            if transporte.diagnostico()["imu"].get("estado") == "PRONTA":
                break
            time.sleep(.1)
        assert transporte.diagnostico()["imu"]["estado"] == "PRONTA"
        assert transporte.diagnostico()["transporte"] == "simulado"
        assert companhia.processar()["passeio_ativado"]
        assert not companhia.processar()["ok"]
        assert companhia.diagnostico()["intencao"]["nome"] == intencao
        if intencao == "atenta":
            with bancada.lock:
                bancada.cena.atualizar({"corpo": {"segurando": True, "roll": 90}})
            posicionar_parede(57)
            limite = time.monotonic() + 4
            while time.monotonic() < limite:
                time.sleep(.12)
                assert transporte.sincronizar()
                resultado = companhia.processar()
                leituras = corpo.diagnostico()["experiencia"]["sensorial"]["percepcao_combinada"]
                if leituras["situacao"] == "proximidade_em_manuseio":
                    break
            assert leituras["situacao"] == "proximidade_em_manuseio", leituras
            assert resultado["em_observacao"] and not resultado["ok"]
            assert companhia.diagnostico()["intencao"]["motivo"] == "proximidade_em_manuseio"
            firmware = bancada.retrato()["firmware"]
            assert firmware["pwm_esq"] == firmware["pwm_dir"] == 0
            posicionar_parede(10)
            with bancada.lock:
                bancada.cena.atualizar({"corpo": {"segurando": False, "roll": 0}})
            limite = time.monotonic() + 7
            while time.monotonic() < limite:
                time.sleep(.12)
                assert transporte.sincronizar()
                companhia.processar()
                leituras = corpo.diagnostico()["experiencia"]["sensorial"]["percepcao_combinada"]
                if leituras["situacao"] == "distancia_com_postura_estavel":
                    break
            assert leituras["situacao"] == "distancia_com_postura_estavel", leituras
            assert not companhia.processar()["ok"]
        angulo_anterior = bancada.cena.corpo.yaw
        posicionar_parede(parede_y)
        limite = time.monotonic() + 3
        while time.monotonic() < limite:
            time.sleep(.13)
            assert transporte.sincronizar()
            resultado = companhia.processar()
            if resultado.get("ok"):
                break
        assert resultado.get("ok"), (resultado, transporte.diagnostico()["sensores"])
        registro = estado.obter_copia("mental", "experiencia_corporal", {})
        assert registro["movimentos"] == [rodas]
        assert companhia.diagnostico()["intencao"]["resultado"]["parada_confirmada"]
        expressao = transporte.diagnostico()["expressao"]
        assert expressao["confirmada"] and expressao["fase"][0] == estilo, expressao
        retrato_final = bancada.retrato()
        assert bancada.cena.corpo.yaw != angulo_anterior
        assert retrato_final["firmware"]["pwm_esq"] == retrato_final["firmware"]["pwm_dir"] == 0
        assert not companhia.processar()["ok"]
    finally:
        transporte.encerrar()
        servidor.shutdown()
        servidor.server_close()
        bancada.fechar()
