"""Testes sem hardware: corpo observado -> estado causal -> avatar/contexto."""
from copy import deepcopy
from mente_laylay.emocoes.incorporacao_corporal import registrar_afeto_corporal, vivencia_incorporada, ORIGEM
from mente_laylay.emocoes.contrato_causal import criar_evento_emocional_causal
from mente_laylay.emocoes.estado_emocional import aplicar_evento_emocional, retrato_emocional_expressavel
from mente_laylay.memoria_mental.estado_compartilhado_runtime import EstadoCompartilhadoRuntime
from mente_laylay.memoria_mental.experiencia_corporal_runtime import ExperienciaCorporalRuntime
from mente_laylay.especialistas.rosto_oled_runtime import projetar_rosto
from mente_laylay.cognicao.modelo_corporal import formatar_realidade_corporal
from mente_laylay.integracao.politicas_composicao import construir_estado_visual

AGORA=100000.0
def cena():
    g={"origem":"executor_protecao_esp","recente":True,"autoriza_execucao":False,
       "incidente_id":7,"fase":"FRUSTRADA","risco":"OBSTACULO","tentativa_busca":4,"vigia_ativa":True,"reflexo_ativo":False}
    d={"conectado":True,"aplicacao_confirmada":True,"transporte":"tcp","canal_autenticado":True,"sessao":"abcd1234",
       "sensores":{"origem":"owner_usb_dist_guard","recente":True,"suportado":True,"consulta_id":1,"protecao":g,
                   "leituras":{"frente":{"estado":"VALIDA","mm":65,"idade_ms":20,"status":0}}}}
    e={"id":"sensor_teste","ts":AGORA,"sessao":"abcd1234","origem":"executor_corpo","tipo":"episodio_sensorial",
       "familia":"protecao_sensorial","observacao_confirmada":True,"autoriza_execucao":False,
       "incidente_id":7,"fase":"FRUSTRADA","risco":"OBSTACULO","transporte_observado":"tcp"}
    return e,d

def test_experiencia_conecta_emocao_olhos_avatar_e_historico():
    e,d=cena()
    estado=EstadoCompartilhadoRuntime(conversacional={"humor_level":1})
    relogio=[AGORA]
    runtime=ExperienciaCorporalRuntime(estado=estado,diagnostico_getter=lambda:d,clock=lambda:relogio[0])
    observado=runtime.observar_sensores(d,perfil="exploracao_chao")
    assert observado["fase"]=="FRUSTRADA"
    conversa=estado.retrato_dominio("conversacional")
    assert retrato_emocional_expressavel(conversa,agora=AGORA)==("irritada",2)
    assert conversa["episodio_emocional"]["origem"]==ORIGEM
    assert conversa["humor_level"]==1
    assert projetar_rosto(conversa,agora=AGORA)[:2]==(4,2)
    visual=construir_estado_visual(conversa_get=conversa.get,plano_get=lambda:{},time_fn=lambda:AGORA)
    assert visual["emotion"]=="irritada"
    m=estado.retrato_dominio("mental")
    v=vivencia_incorporada(m,d,agora=AGORA)
    assert v["experiencias_recentes"][0]["vivencia"]=="esgotei as tentativas de desvio"
    prompt=formatar_realidade_corporal({"origem":"owner_corpo_usb","conectada":True,"vivencia_incorporada":v})
    assert "experiências da própria Laylay" in prompt
    assert retrato_emocional_expressavel(conversa,agora=AGORA+46)==("calma",1)
    # A mesma leitura/episodio nao renova a emocao.
    runtime.observar_sensores(d,perfil="exploracao_chao")
    assert estado.retrato_dominio("conversacional")==conversa
    relogio[0]+=5
    d["sensores"]["consulta_id"]=2
    d["sensores"]["protecao"].update(fase="CONCLUIDA",risco="NENHUM")
    runtime.observar_sensores(d,perfil="exploracao_chao")
    novo=estado.retrato_dominio("conversacional")
    assert retrato_emocional_expressavel(novo,agora=AGORA+5)==("acalmando-se",2)
    assert novo["humor_level"]==1

def test_bloqueia_simulacao_stale_desconectado_sessao_e_prioridade():
    for alterar in ("simulado","stale","desconectado","sessao","prioridade","sem_fonte","recuperado","nao_autenticado"):
        e,d=cena(); estado=EstadoCompartilhadoRuntime()
        if alterar=="simulado": d["transporte"]="simulado"
        if alterar=="stale": e["ts"]-=3
        if alterar=="desconectado": d["conectado"]=False
        if alterar=="sessao": d["sessao"]="outra"
        if alterar=="sem_fonte": d["sensores"]["protecao"]["recente"]=False
        if alterar=="recuperado": e["recuperada_da_memoria"]=True
        if alterar=="nao_autenticado": d["canal_autenticado"]=False
        assert not registrar_afeto_corporal(estado,e,d,agora=AGORA,prioridade=alterar=="prioridade")
        assert not estado.retrato_dominio("conversacional").get("episodio_emocional")

def test_preserva_emocao_de_conversa_e_fala_em_curso():
    e,d=cena()
    ev=criar_evento_emocional_causal(origem="teste_conversa",causa="alegria contextual",evidencia_ref="teste",
         natureza_evidencia="fato_observado",confianca=1,relevancia=1,permite_expressao=True,
         emocao="alegre",nivel=2,ts=AGORA)
    c=aplicar_evento_emocional({},ev,agora=AGORA)
    estado=EstadoCompartilhadoRuntime(conversacional=c)
    assert not registrar_afeto_corporal(estado,e,d,agora=AGORA)
    assert retrato_emocional_expressavel(estado.retrato_dominio("conversacional"),agora=AGORA)==("alegre",2)
    estado=EstadoCompartilhadoRuntime(conversacional={"audio_playing":True})
    assert not registrar_afeto_corporal(estado,e,d,agora=AGORA)

def test_imu_protesto_sem_culpa_e_duplicacao():
    e,d=cena()
    e.update(id="imu_teste",familia="manuseio_inercial",fase_manuseio="PROTESTO_LATERAL",evento_manuseio=3)
    d["imu"]={"origem":"imu_esp","recente":True,"autoriza_execucao":False,"fase_manuseio":"PROTESTO_LATERAL","evento_manuseio":3}
    estado=EstadoCompartilhadoRuntime()
    assert registrar_afeto_corporal(estado,e,d,agora=AGORA)
    assert not registrar_afeto_corporal(estado,e,d,agora=AGORA)
    evento=estado.retrato_dominio("conversacional")["episodio_emocional"]
    assert evento["responsabilidade"]=="ambigua" and evento["autoriza_execucao"] is False
    assert evento["emocao"]=="irritada"
    e["id"]="imu_outro"
    assert not registrar_afeto_corporal(estado,e,d,agora=AGORA)
