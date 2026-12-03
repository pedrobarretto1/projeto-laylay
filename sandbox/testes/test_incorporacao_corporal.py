"""Testes sem hardware: corpo observado -> estado causal -> avatar/contexto."""
from copy import deepcopy
from mente_laylay.emocoes.incorporacao_corporal import registrar_afeto_corporal, vivencia_incorporada, ORIGEM
from mente_laylay.emocoes.contrato_causal import criar_evento_emocional_causal
from mente_laylay.emocoes.estado_emocional import aplicar_evento_emocional, retrato_emocional_expressavel
from mente_laylay.memoria_mental.estado_compartilhado_runtime import EstadoCompartilhadoRuntime
from mente_laylay.memoria_mental.experiencia_corporal_runtime import ExperienciaCorporalRuntime
from mente_laylay.especialistas.rosto_oled_runtime import projetar_rosto
from mente_laylay.especialistas.capacidades import consultar_capacidade
from mente_laylay.especialistas.mapa_habilidades import MapaHabilidadesRuntime
from mente_laylay.cognicao.modalidade_turno import classificar_modalidade_turno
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


def test_frente_perto_durante_manuseio_nao_vira_obstaculo_do_passeio():
    _, d = cena()
    d["sensores"]["protecao"].update(fase="CONFERINDO", limite_obstaculo_mm=100)
    d["imu"] = {"origem": "imu_esp", "recente": True, "suportado": True, "estado": "PRONTA",
                "calibrada": True, "autoriza_execucao": False, "idade_host_ms": 25, "idade_ms": 10,
                "manuseio": "INCLINADA", "fase_manuseio": "CURIOSA", "bloqueio_manuseio": True}
    estado = EstadoCompartilhadoRuntime()
    runtime = ExperienciaCorporalRuntime(estado=estado, diagnostico_getter=lambda: d, clock=lambda: AGORA)
    runtime.observar_sensores(d, perfil="exploracao_chao")

    def combinada():
        return runtime.contexto_sensorial(d, perfil="exploracao_chao").get("percepcao_combinada", {})

    assert combinada().get("situacao") == "proximidade_em_manuseio"
    assert combinada()["distancia_frontal_mm"] == 65
    assert combinada()["autoriza_execucao"] is False
    assert runtime.candidato_presenca() == {}

    d["imu"].update(manuseio="ESTAVEL", fase_manuseio="RECOMPONDO", bloqueio_manuseio=False)
    assert combinada()["situacao"] == "proximidade_em_manuseio"
    assert runtime.candidato_presenca() == {}

    # Uma distância anterior à mudança de postura ainda pode estar no cache.
    d["imu"].update(fase_manuseio="TRANQUILA", idade_host_ms=5, idade_fase_ms=10)
    assert combinada()["situacao"] == "leituras_sem_contexto_comum"
    assert runtime.candidato_presenca() == {}
    d["imu"].update(idade_host_ms=400, idade_fase_ms=100)
    assert combinada()["situacao"] == "leituras_sem_contexto_comum"

    d["imu"]["idade_host_ms"] = 25
    assert combinada()["situacao"] == "obstaculo_com_postura_estavel"
    aviso = runtime.candidato_presenca()
    assert aviso["observacao_corporal"]["risco_medido"] == "OBSTACULO"
    assert aviso["autoriza_execucao"] is False
    d["imu"].update(manuseio="TOMBADA", bloqueio_manuseio=True)
    assert not runtime.evento_presenca_vigente(aviso)

    d["imu"].update(manuseio="ESTAVEL", bloqueio_manuseio=False)
    d["sensores"]["leituras"]["frente"].update(estado="INVALIDA", status=4, mm=None)
    assert combinada()["situacao"] == "sem_retorno_com_postura_estavel"
    assert combinada()["distancia_frontal_mm"] is None
    assert not runtime.evento_presenca_vigente(aviso)


def test_catalogo_explica_os_dois_sensores_com_a_leitura_atual():
    assert "proximidade durante manuseio" in consultar_capacidade("CORPO_MOVER")["percepcao_combinada"]
    combinada = {"situacao": "proximidade_em_manuseio"}
    corpo = {"estado": "disponivel", "experiencia": {"sensorial": {"percepcao_combinada": combinada}}}
    mapa = MapaHabilidadesRuntime(operacional_getter=lambda: {"dominios": {"corpo_motor": corpo}})
    pergunta = "Como você usa o MPU e o sensor de obstáculo juntos?"
    turno = classificar_modalidade_turno(pergunta)
    assert "minha postura muda" in mapa.responder_pergunta_capacidade(pergunta, turno=turno)
    combinada["situacao"] = "leituras_sem_contexto_comum"
    assert "não tenho leituras comparáveis" in mapa.responder_pergunta_capacidade(pergunta, turno=turno)
