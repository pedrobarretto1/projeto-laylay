from pathlib import Path
from shutil import copytree
from threading import Thread
import math
import time

import pytest

from mente_laylay.autonomia.orquestracao_cooperativa import OrquestradorCooperativoRuntime
from mente_laylay.autonomia.quadro_cooperacao import QuadroCooperacaoRuntime
from mente_laylay.especialistas.corpo_motor_runtime import criar_corpo_motor_runtime
from mente_laylay.integracao.composicao_rosto_oled import criar_composicao_rosto_oled_runtime
from mente_laylay.integracao.configuracao_aplicacao import ConfiguracaoAplicacaoRuntime
from mente_laylay.memoria_mental.estado_compartilhado_runtime import criar_estado_compartilhado_runtime
from sandbox.__main__ import Bancada, ClienteCorpo, ServidorCorpo, ambiente_laylay_virtual
from sandbox.laylay_virtual import perfil_passeio_virtual


@pytest.mark.parametrize("nome", ["curiosa", "atenta", "descansar"])
def test_intencao_quieta_pausa_passeio_e_mantem_reflexo_da_parede(nome):
    from types import SimpleNamespace

    diag = {"sessao": "01234567", "aplicacao_confirmada": True, "transporte": "serial",
            "imu": {"recente": True, "manuseio": "ESTAVEL", "bloqueio_manuseio": False},
            "sensores": {"recente": True,
                         "leituras": {"frente": {"estado": "VALIDA", "mm": 80, "idade_ms": 20},
                                      "borda": {"estado": "DESATIVADA"}},
                         "protecao": {"recente": True, "fase": "PRONTA", "risco": "OBSTACULO"}}}
    corpo = criar_corpo_motor_runtime(transporte=SimpleNamespace(diagnostico=lambda: diag),
        perfil_corporal="exploracao_chao", monotonic=lambda: 100,
        prioridade_interacao_getter=lambda: nome == "atenta")
    companhia = corpo.companhia
    companhia._intencao = {"nome": nome}
    companhia._concessao = {"sessao": "01234567", "passeio": True, "pausa_intencional_ate": 105}
    companhia._revogada.clear()
    assert companhia.autorizar_busca_obstaculos("01234567")
    assert not companhia.autorizar_busca_obstaculos("87654321")
    companhia._ordens_manuais = 1
    assert not companhia.autorizar_busca_obstaculos("01234567")
    companhia._ordens_manuais = 0
    diag["imu"]["bloqueio_manuseio"] = True
    assert not companhia.autorizar_busca_obstaculos("01234567")
    diag["imu"]["bloqueio_manuseio"] = False
    diag["sensores"]["protecao"]["risco"] = "FALHA_FRENTE"
    assert not companhia.autorizar_busca_obstaculos("01234567")
    diag["sensores"]["protecao"]["risco"] = "OBSTACULO"
    companhia.revogar("parada_solicitada")
    assert not companhia.autorizar_busca_obstaculos("01234567")


def test_intencoes_quietas_emitem_expressoes_distintas_sem_repetir():
    from mente_laylay.especialistas.rosto_oled_runtime import RostoOledRuntime

    intencao = {"nome": "curiosa", "sessao": "01234567", "fase": "observando"}
    r = RostoOledRuntime(estado_getter=lambda: {}, companhia_getter=lambda: {
        "ativa": True, "perfil_corporal": "exploracao_chao", "intencao": intencao})
    r._sessao = "01234567"
    r._expressao_suportada = True
    class SerialExpressao:
        def __init__(self):
            self.enviados = []
            self.rx = b""

        def write(self, dados):
            self.enviados.append(dados.decode().split())
            self.rx = dados.replace(b"EXPR ", b"EACK ", 1)
            return len(dados)

        def read(self, tamanho):
            pacote, self.rx = self.rx[:tamanho], self.rx[tamanho:]
            return pacote

    r._serial = SerialExpressao()
    r._confirmado = (0, 1, 0)
    r._ultimo_ack = r.monotonic()
    r._erro = ""
    r._sincronizar_presenca()
    r._sincronizar_presenca()
    assert len(r._serial.enviados) == 1
    assert r.diagnostico()["expressao"]["confirmada"]
    intencao["nome"] = "atenta"
    r._protecao = {"risco": "OBSTACULO"}
    r._sincronizar_presenca()
    assert len(r._serial.enviados) == 1
    r._protecao = {"risco": "NENHUM"}
    r._sincronizar_presenca()
    assert [pacote[:1] + pacote[4:7] for pacote in r._serial.enviados] == [
        ["EXPR", "10", "1", "1"], ["EXPR", "9", "3", "0"],
    ]


@pytest.fixture
def passeio_da_bancada():
    with perfil_passeio_virtual(ambiente_laylay_virtual(8766, b"\x20" * 32)):
        yield


@pytest.fixture(params=["bancada", "exploracao_chao"])
def perfil_passeio(request):
    if request.param == "bancada":
        with perfil_passeio_virtual(ambiente_laylay_virtual(8766, bytes(32))):
            yield request.param
    else:
        yield request.param


def test_perfil_virtual_nao_herda_nem_altera_montagem_fisica(tmp_path):
    caminho = tmp_path / "configuracao.env"
    original = "LAYLAY_CORPO_PERFIL=rodas_suspensas\n"
    caminho.write_text(original, encoding="utf-8")
    configuracao = ConfiguracaoAplicacaoRuntime(raiz=tmp_path)
    assert configuracao.perfil_corporal() == "rodas_suspensas"
    with pytest.raises(ValueError, match="canal virtual"):
        with perfil_passeio_virtual({}):
            pytest.fail("O perfil foi aplicado fora da bancada")
    with perfil_passeio_virtual(ambiente_laylay_virtual(8766, bytes(32))):
        assert configuracao.perfil_corporal() == "bancada"
    assert configuracao.perfil_corporal() == "rodas_suspensas"
    assert caminho.read_text(encoding="utf-8") == original


def test_perfil_de_exploracao_e_selecionado_na_configuracao_real(tmp_path):
    configuracao = ConfiguracaoAplicacaoRuntime(raiz=tmp_path)
    resultado = configuracao.definir_perfil_corporal("exploracao_chao")
    assert resultado["saved"] and resultado["restart_required"]
    assert configuracao.perfil_corporal() == "exploracao_chao"


def test_ritmo_virtual_reserva_a_duracao_da_proxima_manobra(passeio_da_bancada):
    from mente_laylay.cognicao import decisao_corporal

    ritmo = {"espaco_medido_na_bancada": True, "motor_ms_60s": 20000,
             "duracao_proximo_passeio_ms": 3400}
    assert decisao_corporal._decidir_ritmo(ritmo, 0, 1, 1).permite_movimento
    ritmo["motor_ms_60s"] = 33000
    assert not decisao_corporal._decidir_ritmo(ritmo, 0, 1, 1).permite_movimento


@pytest.mark.parametrize(("mm", "estado", "fase", "resultado"), [
    (100, "VALIDA", "PRONTA", "aguardando_superficie_segura"),
    (99, "VALIDA", "PRONTA", "aguardando_superficie_segura"),
    (101, "VALIDA", "PRONTA", "passeio_avanco"),
    (130, "VALIDA", "PRONTA", "passeio_avanco"),
    (180, "VALIDA", "PRONTA", "passeio_avanco"),
    (219, "VALIDA", "PRONTA", "passeio_avanco"),
    (220, "VALIDA", "PRONTA", "passeio_avanco"),
    (150, "VALIDA", "BLOQUEADA", "aguardando_superficie_segura"),
    (300, "EXPIRADA", "PRONTA", "aguardando_leitura_frontal"),
    (None, "INVALIDA", "PRONTA", "aguardando_leitura_frontal"),
    (None, "ERRO_I2C", "PRONTA", "aguardando_leitura_frontal"),
    (None, "AUSENTE", "PRONTA", "aguardando_leitura_frontal"),
])
def test_passeio_respeita_leitura_valida_e_limite_da_protecao(mm, estado, fase, resultado):
    companhia = criar_corpo_motor_runtime(transporte=object(), perfil_corporal="exploracao_chao").companhia
    diagnostico = {
        "sensores": {
            "recente": True,
            "leituras": {"frente": {"estado": estado, "mm": mm, "idade_ms": 20, "status": 2 if estado == "INVALIDA" else 0}},
            "protecao": {"recente": True, "risco": "NENHUM", "fase": fase, "limite_obstaculo_mm": 100},
        },
        "imu": {"recente": True, "manuseio": "ESTAVEL", "bloqueio_manuseio": False, "suportado": True},
        "motor": {"duracao_maxima_ms": 5000},
    }
    gesto, bloqueio = companhia._planejar_passeio_chao(diagnostico, giro_pendente=True)
    assert (gesto.nome if gesto else bloqueio) == resultado
    if gesto:
        assert not bloqueio
        assert all(e > 0 and d > 0 and ms >= 3200 for e, d, ms in gesto.movimentos)
    else:
        for indice in range(8):
            companhia._passeios = indice
            assert companhia._planejar_passeio_chao(diagnostico) == (None, resultado)


@pytest.mark.parametrize(("estado_esp", "idade_esp", "mm_esp", "risco", "resultado"), [
    ("VALIDA", 50, 180, "NENHUM", "aguardando_leitura_frontal"),
    ("INVALIDA", 50, None, "NENHUM", "aguardando_leitura_frontal"),
    ("VALIDA", 50, 90, "NENHUM", "aguardando_superficie_segura"),
    ("EXPIRADA", 400, None, "FALHA_FRENTE", "aguardando_leitura_frontal"),
    ("VALIDA", 180, 180, "NENHUM", "aguardando_leitura_frontal"),
    ("ERRO_I2C", 50, None, "FALHA_FRENTE", "aguardando_leitura_frontal"),
    ("INVALIDA", 50, None, "FALHA_FRENTE", "aguardando_leitura_frontal"),
])
def test_passeio_distingue_atraso_host_de_falha_local(estado_esp, idade_esp, mm_esp, risco, resultado):
    companhia = criar_corpo_motor_runtime(transporte=object(), perfil_corporal="exploracao_chao").companhia
    diagnostico = {
        "sensores": {"recente": True, "leituras": {"frente": {
            "estado": "EXPIRADA", "mm": None, "idade_ms": 350,
            "estado_esp": estado_esp, "idade_esp_ms": idade_esp, "mm_esp": mm_esp, "status": 2}},
            "protecao": {"recente": True, "risco": risco, "fase": "PRONTA", "limite_obstaculo_mm": 100}},
        "imu": {"recente": True, "manuseio": "ESTAVEL", "bloqueio_manuseio": False},
    }
    gesto, motivo = companhia._planejar_passeio_chao(diagnostico)
    assert (gesto.nome if gesto else motivo) == resultado
    assert gesto is None


def test_passeio_de_chao_alterna_curvas_abertas_e_fechadas_sem_girar_no_lugar():
    from mente_laylay.autonomia.companhia_corporal import PASSEIOS_EXPLORACAO

    velocidades = [(e, d) for gesto in PASSEIOS_EXPLORACAO for e, d, _ in gesto.movimentos]
    curva_direita = {e - d for e, d in velocidades if e > d}
    curva_esquerda = {d - e for e, d in velocidades if d > e}
    assert len(curva_direita) >= 2 and len(curva_esquerda) >= 2
    assert all(min(e, d) >= 170 for e, d in velocidades)


def test_passeio_em_area_livre_desloca_o_corpo_virtual_e_preserva_stop(tmp_path, monkeypatch, perfil_passeio):
    sketch = Path(__file__).resolve().parents[1] / "firmware_edicao/rosto_laylay"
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
        raise AssertionError("O passeio virtual tentou descobrir hardware")

    transporte = criar_composicao_rosto_oled_runtime(
        estado=estado, listar_portas=procurar_placa,
        observabilidade=type("Obs", (), {"relatar_falha": lambda *_args, **_kw: None})(),
        busca_obstaculos_getter=lambda sessao: companhia.autorizar_busca_obstaculos(sessao),
    )
    agora = [time.monotonic()]
    atencao = [False]
    perfil_salvo = "rodas_suspensas" if perfil_passeio == "bancada" else perfil_passeio
    (tmp_path / "configuracao.env").write_text(f"LAYLAY_CORPO_PERFIL={perfil_salvo}\n", encoding="utf-8")
    configuracao = ConfiguracaoAplicacaoRuntime(raiz=tmp_path)
    corpo = criar_corpo_motor_runtime(
        transporte=transporte, estado=estado, monotonic=lambda: agora[0],
        companhia_bancada_ao_iniciar=configuracao.companhia_bancada_ao_iniciar(),
        passeio_bancada_ao_iniciar=configuracao.passeio_bancada_ao_iniciar(),
        perfil_corporal=configuracao.perfil_corporal(),
        prioridade_interacao_getter=lambda: atencao[0],
    )
    companhia = corpo.companhia
    companhia.coordenador = OrquestradorCooperativoRuntime(
        quadro=QuadroCooperacaoRuntime(modo="ativo", log=lambda _: None),
        clipboard_snapshot=lambda: {}, clipboard_getter=lambda: "",
        executar_intencao=lambda *_: False, resolver_caminho=lambda s: s,
        falar=lambda *_: None, log=lambda _: None,
    )
    companhia.coordenador.governanca.registrar_autorizador_escopo("corpo_companhia", companhia.autorizar_escopo)
    try:
        assert bancada.firmware, bancada.log_build
        limite = time.monotonic() + 5
        while time.monotonic() < limite:
            assert transporte.sincronizar()
            if transporte.diagnostico()["imu"].get("estado") == "PRONTA":
                break
            time.sleep(.08)
        assert transporte.diagnostico()["imu"]["estado"] == "PRONTA"
        assert transporte.diagnostico()["transporte"] == "simulado"
        assert companhia.perfil_corporal == perfil_passeio
        assert companhia.processar()["passeio_ativado"]
        assert not companhia.processar()["ok"]
        y_antes = bancada.cena.corpo.y
        agora[0] += 8.1
        if perfil_passeio == "exploracao_chao":
            assert transporte.diagnostico()["sensores"]["leituras"]["frente"]["estado"] == "INVALIDA"
            espera_frente = companhia.processar()
            assert not espera_frente["ok"] and espera_frente["em_observacao"], espera_frente
            assert companhia.diagnostico()["intencao"]["motivo"] == "aguardando_leitura_frontal"
            assert y_antes == bancada.cena.corpo.y
            with bancada.lock:
                bancada.cena.atualizar({"paredes": [{"x": 32, "y": 5, "largura": 96, "altura": 2}]})
            time.sleep(.3)
            assert transporte.sincronizar()
        passeio = companhia.processar()
        assert passeio["ok"], passeio
        deslocamento = y_antes - bancada.cena.corpo.y
        assert deslocamento > 20, deslocamento
        x, y, yaw = bancada.cena.corpo.x, bancada.cena.corpo.y, bancada.cena.corpo.yaw
        agora[0] += 1
        if perfil_passeio == "exploracao_chao":
            assert companhia.diagnostico()["tracao_no_ciclo_ms"] == 3400
        else:
            assert companhia.processar()["em_repouso"]
        with bancada.lock:
            obstaculo_anterior = {"x": bancada.cena.obstaculo.x, "y": bancada.cena.obstaculo.y}
            angulo = math.radians(yaw)
            bancada.cena.atualizar({"obstaculo": {"x": x + 32 * math.sin(angulo),
                                                  "y": y - 32 * math.cos(angulo)}})
        time.sleep(.3)
        assert transporte.sincronizar()
        frente = transporte.diagnostico()["sensores"]["leituras"]["frente"]
        assert 120 < frente["mm"] < 220, frente
        agora[0] += 2.4
        if perfil_passeio == "exploracao_chao":
            gesto, bloqueio = companhia._planejar_passeio_chao(transporte.diagnostico())
            assert not bloqueio
            assert gesto.movimentos == ((245, 175, 3200),)
        else:
            sem_espaco = companhia.processar()
            assert sem_espaco["em_repouso"] and not sem_espaco["movimento_executado"], sem_espaco
        with bancada.lock:
            bancada.cena.atualizar({"obstaculo": obstaculo_anterior})
        time.sleep(.3)
        assert transporte.sincronizar()
        curva = companhia.processar()
        assert curva["ok"], (curva, transporte.diagnostico()["sensores"])
        experiencia = estado.obter_copia("mental", "experiencia_corporal", {})
        assert experiencia["movimentos"] == [[245, 175, 3200]]
        assert math.hypot(bancada.cena.corpo.x - x, bancada.cena.corpo.y - y) > 5
        assert abs((bancada.cena.corpo.yaw - yaw + 180) % 360 - 180) > 5
        agora[0] += 1
        if perfil_passeio == "exploracao_chao":
            assert companhia.diagnostico()["tracao_no_ciclo_ms"] == 6600
            agora[0] += 3.4
        else:
            assert companhia.processar()["em_repouso"]
            atencao[0] = True
            agora[0] += 120
            assert transporte.sincronizar()
            espera = companhia.processar()
            assert espera["em_observacao"] and not espera["movimento_executado"], espera
        assert bancada.retrato()["firmware"]["pwm_esq"] == bancada.retrato()["firmware"]["pwm_dir"] == 0
        assert companhia.diagnostico()["ativa"]
        # A pausa pertence à interação. A retomada deve ter espaço para
        # completar a reta mais rápida; o primeiro passeio já levou ao canto.
        with bancada.lock:
            bancada.cena.atualizar({"reset": True})
            bancada.cena.atualizar({"paredes": [{"x": 32, "y": 5, "largura": 96, "altura": 2}]})
        time.sleep(.3)
        atencao[0] = False
        assert transporte.sincronizar()
        retomada = companhia.processar()
        assert retomada["ok"], (retomada, transporte.diagnostico())
        if perfil_passeio == "exploracao_chao":
            # Retira o único alvo do alcance do sensor durante um pulso.
            with bancada.lock:
                bancada.cena.atualizar({"reset": True, "corpo": {"y": 93}, "paredes": [
                    {"x": 32, "y": 50, "largura": 96, "altura": 2},
                ]})
            limite = time.monotonic() + 6
            time.sleep(.25)
            while time.monotonic() < limite:
                assert transporte.sincronizar()
                imu = transporte.diagnostico()["imu"]
                if imu["manuseio"] == "ESTAVEL" and imu["fase_manuseio"] == "TRANQUILA":
                    break
                time.sleep(.15)
            else:
                pytest.fail(f"Corpo virtual ainda em recomposição: {imu}")
            agora[0] += 5
            resultados = []
            passeio_ativo = Thread(target=lambda: resultados.append(companhia.processar()), daemon=True)
            passeio_ativo.start()
            limite = time.monotonic() + 2
            while time.monotonic() < limite:
                if bancada.retrato()["firmware"]["pwm_esq"] > 0:
                    break
                time.sleep(.025)
            else:
                pytest.fail(f"Passeio não aplicou PWM: {resultados}")
            with bancada.lock:
                bancada.cena.atualizar({"paredes": []})
            passeio_ativo.join(timeout=2)
            assert resultados and not resultados[0]["ok"], resultados
            motor = transporte.diagnostico()["motor"]
            assert motor["parada_confirmada"], (resultados, motor)
            # SACK precede o próximo quadro de telemetria da interface.
            limite = time.monotonic() + .5
            while time.monotonic() < limite:
                firmware = bancada.retrato()["firmware"]
                if firmware["pwm_esq"] == firmware["pwm_dir"] == 0:
                    break
                time.sleep(.02)
            else:
                pytest.fail("O PWM permaneceu ativo depois do recibo de parada")
            assert companhia.diagnostico()["ativa"]
            with bancada.lock:
                bancada.cena.atualizar({
                    "corpo": {"x": 80, "y": 55, "yaw": 0},
                    "obstaculo": {"x": 140, "y": 100},
                    "paredes": [
                        {"x": 38, "y": 13, "largura": 84, "altura": 2},
                        {"x": 38, "y": 95, "largura": 84, "altura": 2},
                        {"x": 38, "y": 15, "largura": 2, "altura": 80},
                        {"x": 120, "y": 15, "largura": 2, "altura": 80},
                    ],
                })
            limite = time.monotonic() + 6
            while time.monotonic() < limite:
                time.sleep(.15)
                assert transporte.sincronizar()
                diagnostico = transporte.diagnostico()
                if (not companhia._bloqueio_leituras_exploracao(diagnostico, para_iniciar=True, passeio_longo=True)
                        and companhia._espaco_para_giro_exploracao(diagnostico)):
                    break
            else:
                pytest.fail(f"Corpo virtual ainda sem espaço ou estabilidade para o giro: {diagnostico}")
            with companhia._lock:
                companhia._concessao["giro_exploracao_pendente"] = True
            agora[0] += 30
            giro = companhia.processar()
            assert giro["ok"], (str(giro), companhia.diagnostico()["intencao"].get("motivo"))
            assert 148 <= (360 - bancada.cena.corpo.yaw) % 360 <= 172
            receipt_giro = bancada.retrato()["firmware"]["ultima_linha"].split()
            assert receipt_giro[0] == "TURNEND" and receipt_giro[-2] == "ALVO", receipt_giro
            assert 14800 <= int(receipt_giro[-1]) <= 17200
            expressao = transporte.diagnostico()["expressao"]
            assert expressao["confirmada"] and expressao["fase"] == [7, 2, 1], expressao
            assert companhia.diagnostico()["tracao_no_ciclo_ms"] == 0
            assert not companhia._concessao["giro_exploracao_pendente"]
        assert corpo.executar("CORPO_PARAR", {})["ok"]
        agora[0] += 120
        assert not companhia.processar()["ok"]
        assert not companhia.diagnostico()["ativa"]
        assert bancada.retrato()["firmware"]["pwm_esq"] == bancada.retrato()["firmware"]["pwm_dir"] == 0
    finally:
        transporte.encerrar()
        servidor.shutdown()
        servidor.server_close()
        bancada.fechar()
