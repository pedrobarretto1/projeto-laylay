from types import SimpleNamespace
from threading import RLock, Event
from mente_laylay.autonomia.companhia_corporal import CompanhiaCorporalRuntime, PERFIL_EXPLORACAO_CHAO

def test_busca_em_espera_e_guardas():
    frente={"estado":"EXPIRADA","idade_ms":380,"idade_esp_ms":12,"estado_esp":"VALIDA","mm_esp":92}
    p={"fase":"ESPERA_BUSCA","risco":"OBSTACULO","recente":True,"reflexo_ativo":False}
    imu={"recente":True,"manuseio":"ESTAVEL","bloqueio_manuseio":False}
    diag={"sessao":"sessao","transporte":"tcp","canal_autenticado":True,"aplicacao_confirmada":True,
          "sensores":{"recente":True,"protecao":p,"leituras":{"frente":frente,"borda":{"estado":"DESATIVADA"}}},"imu":imu}
    c=CompanhiaCorporalRuntime.__new__(CompanhiaCorporalRuntime)
    c._lock=RLock();c._revogada=Event();c._ordens_manuais=0
    c._concessao={"sessao":"sessao","passeio":True,"pausa_intencional_ate":20,"recuperar_parede_ate":18}
    c.perfil_corporal=PERFIL_EXPLORACAO_CHAO
    c.corpo=SimpleNamespace(transporte=SimpleNamespace(diagnostico=lambda:diag))
    c.estado=None;c.monotonic=lambda:10;c._atencao_prioritaria=lambda:False
    assert c.autorizar_busca_obstaculos("sessao")
    assert not c.autorizar_busca_obstaculos("outra")
    c._concessao["recuperar_parede_ate"]=9
    assert not c.autorizar_busca_obstaculos("sessao")
    c._concessao["recuperar_parede_ate"]=18
    frente["idade_esp_ms"]=151
    assert not c.autorizar_busca_obstaculos("sessao")
    frente["idade_esp_ms"]=12;frente["idade_ms"]=501
    assert not c.autorizar_busca_obstaculos("sessao")
    frente["idade_ms"]=380
    imu["bloqueio_manuseio"]=True
    assert not c.autorizar_busca_obstaculos("sessao")
    imu["bloqueio_manuseio"]=False
    c._ordens_manuais=1
    assert not c.autorizar_busca_obstaculos("sessao")
    c._ordens_manuais=0
    c._revogada.set()
    assert not c.autorizar_busca_obstaculos("sessao")
    c._revogada.clear()
    p["fase"]="PRONTA"
    assert not c.autorizar_busca_obstaculos("sessao")
