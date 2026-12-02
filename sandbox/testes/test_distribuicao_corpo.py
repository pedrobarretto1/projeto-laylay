import hashlib
import json
from pathlib import Path
from scripts.preparar_perfil_corpo import preparar
from mente_laylay.integracao.configuracao_aplicacao import ConfiguracaoAplicacaoRuntime
from mente_laylay.especialistas.rosto_oled_runtime import criar_rosto_oled_runtime

RAIZ = Path(__file__).resolve().parents[2]

def test_perfil_novo_exige_opt_in_e_preserva_configuracao(tmp_path, monkeypatch):
    monkeypatch.delenv("LAYLAY_CORPO_SIMULADOR_PORTA", raising=False)
    (tmp_path / "configuracao.codigo.example.env").write_text("LAYLAY_LLM_MODEL=teste\n",encoding="utf8")
    preparar(tmp_path)
    cfg=ConfiguracaoAplicacaoRuntime(raiz=tmp_path)
    assert cfg.perfil_corporal()=="exploracao_chao"
    assert not cfg.companhia_bancada_ao_iniciar()
    assert not cfg.passeio_bancada_ao_iniciar()
    preparar(tmp_path,explorar=True)
    assert cfg.companhia_bancada_ao_iniciar() and cfg.passeio_bancada_ao_iniciar()
    _,env=cfg._ler_env()
    assert env["LAYLAY_LLM_MODEL"]=="teste"
    assert env["LAYLAY_ROSTO_PORTA"]=="WIFI"
    assert env["LAYLAY_CORPO_PWM_MINIMO"]=="170"
    assert env["LAYLAY_CORPO_PWM_MAXIMO"]=="255"
    assert not (tmp_path/"memoria/corpo_wifi.json").exists()
    def proibido(*a,**k):raise AssertionError("I/O fisico nao permitido")
    rt=criar_rosto_oled_runtime(porta=env["LAYLAY_ROSTO_PORTA"],config_wifi_path=tmp_path/"memoria/corpo_wifi.json",
        pwm_minimo_motor=170,pwm_maximo_motor=255,estado_getter=lambda:{},
        listar_portas=proibido,abrir_serial=proibido,abrir_tcp=proibido)
    assert not rt.sincronizar()
    assert not rt.diagnostico()["motor"]["disponivel"]

def test_binario_e_manifesto():
    pasta=RAIZ/"firmware/rosto_laylay/distribuicao"
    m=json.loads((pasta/"manifesto.json").read_text(encoding="utf8"))
    for nome,f in m["files"].items():
        dados=(pasta/nome).read_bytes()
        assert len(dados)==f["bytes"]
        assert hashlib.sha256(dados).hexdigest()==f["sha256"]
    flags=m["build_property"]
    for f in ("LAYLAY_PWM_MINIMO_MOTOR=170","LAYLAY_SENSORES_DISTANCIA=1","LAYLAY_SENSOR_BORDA=0",
        "LAYLAY_PROTECAO_CORPORAL=1","LAYLAY_WIFI=1","LAYLAY_IMU=1","LAYLAY_HABILITAR_MOTORES_BANCADA=1"):
        assert "-D"+f in flags
    dados=(pasta/"rosto_laylay.ino.bin").read_bytes()
    for marker in (b"CONTINUA1",b"IMU1",b"VIGIA1",b"WIFI_CHALLENGE",b"PROTESTO_LATERAL"):
        assert marker in dados
