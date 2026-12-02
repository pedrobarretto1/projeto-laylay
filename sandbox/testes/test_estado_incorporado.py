"""Motivacao interna: apenas evidencias vivas, deduplicadas, sem tracao."""
from copy import deepcopy
from mente_laylay.emocoes.estado_incorporado import (
    incorporar_experiencia,retrato_incorporado,precisa_quietude,CHAVE,BASE
)
from mente_laylay.cognicao.ritmo_incorporado import escolher_ritmo_chao,duracao_passeio
from mente_laylay.memoria_mental.estado_compartilhado_runtime import EstadoCompartilhadoRuntime
from mente_laylay.memoria_mental.experiencia_corporal_runtime import ExperienciaCorporalRuntime
from mente_laylay.emocoes.estado_emocional import retrato_emocional_expressavel
from mente_laylay.cognicao.modelo_corporal import formatar_realidade_corporal
AGORA=100000.
def cena(incidente=1,agora=AGORA,fase="FRUSTRADA",risco="OBSTACULO"):
    g={"origem":"executor_protecao_esp","recente":True,"autoriza_execucao":False,
       "incidente_id":incidente,"fase":fase,"risco":risco,"tentativa_busca":4,"vigia_ativa":True,"reflexo_ativo":False}
    d={"conectado":True,"aplicacao_confirmada":True,"transporte":"tcp","canal_autenticado":True,"sessao":"abcd1234",
       "sensores":{"origem":"owner_usb_dist_guard","recente":True,"suportado":True,"consulta_id":incidente,"protecao":g,
                   "leituras":{"frente":{"estado":"VALIDA","mm":65,"idade_ms":20,"status":0}}}}
    e={"id":f"sensor_{incidente}","ts":agora,"sessao":"abcd1234","origem":"executor_corpo","tipo":"episodio_sensorial",
       "familia":"protecao_sensorial","observacao_confirmada":True,"autoriza_execucao":False,
       "incidente_id":incidente,"fase":fase,"risco":risco,"risco_inicial_observado":"OBSTACULO","transporte_observado":"tcp"}
    return e,d

def test_acumula_e_recupera_sem_replay():
    m={}
    for i in range(1,5):
        t=AGORA+i*3
        e,d=cena(i,t)
        m=incorporar_experiencia(m,e,d,agora=t)
        anterior=deepcopy(m)
        assert incorporar_experiencia(m,e,d,agora=t)==anterior
    a=retrato_incorporado(m,agora=t)
    assert a["paciencia"]<40 and a["frustracao"]>=72
    assert precisa_quietude(a) and a["autoriza_execucao"] is False
    b=retrato_incorporado(m,agora=t+300)
    assert b["paciencia"]>a["paciencia"] and b["frustracao"]<a["frustracao"]
    assert not precisa_quietude(b)
    assert all(0<=b[k]<=100 for k in BASE)

def test_rejeita_evidencia_invalida():
    for alteracao in ("simulado","nao_autenticado","antigo","outra_sessao","replay_memoria","sem_guard"):
        e,d=cena()
        if alteracao=="simulado":d["transporte"]="simulado"
        if alteracao=="nao_autenticado":d["canal_autenticado"]=False
        if alteracao=="antigo":e["ts"]-=3
        if alteracao=="outra_sessao":d["sessao"]="outra"
        if alteracao=="replay_memoria":e["recuperada_da_memoria"]=True
        if alteracao=="sem_guard":d["sensores"]["protecao"]["recente"]=False
        assert incorporar_experiencia({},e,d,agora=AGORA)=={}

def test_runtime_mental_emocao_e_decisao():
    estado=EstadoCompartilhadoRuntime(conversacional={"humor_level":1})
    t=[AGORA]; d=cena()[1]
    runtime=ExperienciaCorporalRuntime(estado=estado,diagnostico_getter=lambda:d,clock=lambda:t[0])
    for i in range(1,5):
        t[0]=AGORA+i*3
        d.clear();d.update(cena(i,t[0])[1])
        runtime.observar_sensores(d,perfil="exploracao_chao")
    mental=estado.retrato_dominio("mental")
    a=retrato_incorporado(mental,agora=t[0])
    assert a["frustracao"]>=72
    conversa=estado.retrato_dominio("conversacional")
    assert retrato_emocional_expressavel(conversa,agora=t[0])[0]=="brava"
    assert conversa["humor_level"]==1
    ritmo={"espaco_para_explorar":True,"exploracao_continua":True,"duracao_proximo_passeio_ms":5000,"estado_incorporado":a}
    assert escolher_ritmo_chao(ritmo,3,2,100)[0:2]==("descansar","quietude_por_vivencias_acumuladas")
    assert 8<=duracao_passeio(ritmo,3,2)<=20
    prompt=formatar_realidade_corporal({"origem":"owner_corpo_usb","conectada":True,"estado_incorporado":a})
    assert '"estado_incorporado"' in prompt and "Motivacao corporal interna" in prompt

def test_manuseio_distinto_e_passeio_concluido():
    m={};e,d=cena()
    e.update(familia="manuseio_inercial",fase_manuseio="PROTESTO_LATERAL",evento_manuseio=1)
    d["imu"]={"origem":"imu_esp","recente":True,"autoriza_execucao":False,"fase_manuseio":"PROTESTO_LATERAL","evento_manuseio":1}
    m=incorporar_experiencia(m,e,d,agora=AGORA)
    a=retrato_incorporado(m,agora=AGORA)
    e["id"]="outro_registro_mesma_postura"
    assert incorporar_experiencia(m,e,d,agora=AGORA)==m
    e["evento_manuseio"]=2;d["imu"]["evento_manuseio"]=2
    m=incorporar_experiencia(m,e,d,agora=AGORA)
    b=retrato_incorporado(m,agora=AGORA)
    assert b["frustracao"]>a["frustracao"]
    r={"id":"passeio","origem":"executor_corpo","sessao":d["sessao"],"ts":AGORA,
       "autoriza_execucao":False,"origem_intencao":"mente_causal","nome":"passeio_rota_continua",
       "confirmado":True,"parada_confirmada":True,"fim_programado":True,"janela_atividade_observada_ms":14000}
    n=incorporar_experiencia(m,r,d,agora=AGORA)
    c=retrato_incorporado(n,agora=AGORA)
    assert c["frustracao"]<b["frustracao"] and c["paciencia"]>b["paciencia"] and c["disposicao"]<b["disposicao"]
    r["fim_programado"]=False
    assert incorporar_experiencia(m,r,d,agora=AGORA)==m
