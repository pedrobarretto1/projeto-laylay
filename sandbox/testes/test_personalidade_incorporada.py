from mente_laylay.emocoes.estado_incorporado import (
    incorporar_afeto_conversacional,sincronizar_motivacao_social,retrato_incorporado,ORIGEM
)
from mente_laylay.emocoes.contrato_causal import criar_evento_emocional_causal
from mente_laylay.emocoes.estado_emocional import aplicar_evento_emocional
from mente_laylay.memoria_mental.eventos_emocionais import publicar_evento_emocional_causal
from mente_laylay.memoria_mental.estado_compartilhado_runtime import EstadoCompartilhadoRuntime
from mente_laylay.cognicao.ritmo_incorporado import escolher_ritmo_chao
AGORA=100000.
def evento(origem="reconhecimento_social_usuario",motivo="elogio_pessoal_direto",emocao="envergonhada",ref="turno:1",ts=AGORA,confianca=1):
    return criar_evento_emocional_causal(origem=origem,causa="fato reconhecido",evidencia_ref=ref,
        natureza_evidencia="leitura_social",confianca=confianca,relevancia=.95,novidade=.9,
        alvo="laylay",permite_expressao=True,emocao=emocao,nivel=2,motivo_expressao=motivo,ts=ts)
def estado(ev):
    return {"eventos_emocionais_causais":publicar_evento_emocional_causal({},ev)},aplicar_evento_emocional({},ev,agora=AGORA)
def test_social_transacao_deduplicada():
    ev=evento();m,c=estado(ev)
    rt=EstadoCompartilhadoRuntime(mental=m,conversacional=c)
    assert sincronizar_motivacao_social(rt,agora=AGORA)
    a=rt.retrato_dominio("mental")
    r=retrato_incorporado(a,agora=AGORA)
    assert r["paciencia"]==96 and r["frustracao"]==0 and r["disposicao"]==90
    assert not sincronizar_motivacao_social(rt,agora=AGORA+1)
    assert rt.retrato_dominio("conversacional")==c
    assert a==rt.retrato_dominio("mental")
def test_rejeita_pose_e_fonte_invalida():
    for e in [evento(origem="pedido_expressao_usuario"),evento(confianca=.8),evento(ts=AGORA-150)]:
        m,c=estado(e)
        assert incorporar_afeto_conversacional(m,c,agora=AGORA)==m
    ev=evento();m,c=estado(ev)
    assert incorporar_afeto_conversacional({},c,agora=AGORA)=={}
def test_experiencia_positiva_melhora_disposicao_acumulada():
    ev=evento();m,c=estado(ev)
    m["estado_incorporado"]={"origem":ORIGEM,"ts":AGORA,"observado":True,
          "paciencia":29,"curiosidade":60,"disposicao":40,"frustracao":75}
    antes=retrato_incorporado(m,agora=AGORA)
    novo=incorporar_afeto_conversacional(m,c,agora=AGORA)
    depois=retrato_incorporado(novo,agora=AGORA)
    assert depois["frustracao"]<antes["frustracao"] and depois["disposicao"]>antes["disposicao"]
    assert depois["autoriza_execucao"] is False
    r={"espaco_para_explorar":False,"estado_incorporado":depois}
    assert escolher_ritmo_chao(r,1,3,10)[0]!="explorar"
