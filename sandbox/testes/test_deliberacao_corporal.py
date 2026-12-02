from mente_laylay.cognicao.ritmo_incorporado import (
    escolher_ritmo_chao, deseja_encerrar_passeio, registrar_deliberacao,
)
from mente_laylay.emocoes.estado_incorporado import ORIGEM

def estado(p=90,c=80,d=85,f=5):
    return {"origem":ORIGEM,"observado":True,"paciencia":p,"curiosidade":c,"disposicao":d,"frustracao":f}

def ritmo(**kw):
    return {"espaco_para_explorar":True,"exploracao_continua":True,
            "tempo_sem_gesto_s":8,"motor_ms_60s":0,"estado_incorporado":estado(),**kw}

def test_iniciativa_e_novidade():
    assert escolher_ritmo_chao(ritmo(),1,3,10)[0]=="explorar"
    assert escolher_ritmo_chao(ritmo(novidade_frontal=True),6,2,10)[0]=="curiosa"

def test_emocao_e_experiencia_mudam_intencao():
    r=ritmo(estado_incorporado=estado(70,65,58,30))
    escolha=escolher_ritmo_chao(r,2,2,10)
    assert escolha[0]=="descansar" and escolha[1]=="deliberacao_descanso"
    assert deseja_encerrar_passeio(estado(65,45,50,30),2,2)
    assert deseja_encerrar_passeio(estado(35,65,65,62),4,2)
    assert not deseja_encerrar_passeio(estado(),1,3)

def test_guardas_nao_sao_superadas_por_deliberacao():
    for r in [ritmo(deliberacoes_sem_passeio=2,espaco_para_explorar=False),
              ritmo(deliberacoes_sem_passeio=2,motor_ms_60s=45000),
              ritmo(deliberacoes_sem_passeio=2,estado_incorporado=estado(10,30,35,90)),
              ritmo(deliberacoes_sem_passeio=2,pausa_restante_s=4)]:
        assert escolher_ritmo_chao(r,1,3,10)[0]!="explorar"

def test_pausa_nao_rearma_por_tick_e_tem_limite():
    c={"proximo_passeio":10}
    args={"motivo":"deliberacao_descanso","duracao":6,"medida_frontal":300}
    assert registrar_deliberacao(c,agora=10,**args)
    assert c["proximo_passeio"]==16 and c["pausa_intencional_ate"]==16
    assert not registrar_deliberacao(c,agora=11,**args)
    assert c["proximo_passeio"]==16
    assert registrar_deliberacao(c,agora=16,**args)
    assert not registrar_deliberacao(c,agora=22,**args)
    assert c["deliberacoes_sem_passeio"]==2
    assert escolher_ritmo_chao(ritmo(deliberacoes_sem_passeio=2,
        novidade_frontal=True),6,2,22)[0]=="explorar"
