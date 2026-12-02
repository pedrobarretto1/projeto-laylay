from mente_laylay.especialistas.percepcao_inercial import interpretar_imu
from mente_laylay.emocoes.estado_incorporado import incorporar_experiencia,retrato_incorporado

def test_telemetria_episodio_e_deduplicacao():
    base="IMU 1 1 104 PRONTA 12 1 4500 0 0 0 1000 TOMBADA 152 "
    def cena(fase,evento,episodio):
        linha=base+f"{fase} {evento} 100 1 {episodio}"
        i=interpretar_imu(linha,1)
        i["recente"]=True
        d={"sessao":"abcd","transporte":"tcp","aplicacao_confirmada":True,"canal_autenticado":True,"imu":i}
        e={"ts":100.,"id":str(evento),"sessao":"abcd","origem":"executor_corpo","tipo":"episodio_sensorial",
           "familia":"manuseio_inercial","transporte_observado":"tcp","observacao_confirmada":True,
           "autoriza_execucao":False,"fase_manuseio":fase,"evento_manuseio":evento,"id_episodio_manuseio":episodio}
        return e,d
    e,d=cena("CURIOSA",1,1)
    m=incorporar_experiencia({},e,d,agora=100.)
    a=retrato_incorporado(m,agora=100.)
    e,d=cena("LATERAL",2,1)
    assert incorporar_experiencia(m,e,d,agora=100.)==m
    e,d=cena("PROTESTO_LATERAL",3,1)
    m=incorporar_experiencia(m,e,d,agora=100.)
    b=retrato_incorporado(m,agora=100.)
    assert b["frustracao"]>a["frustracao"]
    e,d=cena("PROTESTO_INVERTIDA",4,1)
    assert incorporar_experiencia(m,e,d,agora=100.)==m
    e,d=cena("CURIOSA",5,2)
    c=retrato_incorporado(incorporar_experiencia(m,e,d,agora=100.),agora=100.)
    assert c["frustracao"]>b["frustracao"]
    assert "id_episodio_manuseio" not in interpretar_imu(base+"CURIOSA 1 100 1",1)
