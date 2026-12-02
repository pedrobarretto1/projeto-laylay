"""Estado motivacional efemero compartilhado, derivado de experiencias verificadas.
Nao e sensor de energia, dor, contato, nem permissao de movimento.
"""
from __future__ import annotations
import math
import time
from typing import Any, Mapping

CHAVE="estado_incorporado"
BASE={"paciencia":90.0,"curiosidade":80.0,"disposicao":85.0,"frustracao":5.0}
MEIAS_VIDAS={"paciencia":95.0,"curiosidade":65.0,"disposicao":70.0,"frustracao":100.0}
ORIGEM="motivacao_corporal_observada"

def _numero(v, padrao):
    return float(v) if type(v) in (int,float) and math.isfinite(v) else float(padrao)

def _limite(v):
    return max(0.,min(100.,v))

def _estado(mental:Mapping[str,Any], agora:float)->dict:
    bruto=mental.get(CHAVE)
    bruto=bruto if isinstance(bruto,Mapping) and bruto.get("origem")==ORIGEM else {}
    ts=_numero(bruto.get("ts"),agora)
    dt=max(0.,min(3600.,agora-ts))
    valores={k: _limite(base+(_limite(_numero(bruto.get(k),base))-base)*2**(-dt/MEIAS_VIDAS[k]))
             for k,base in BASE.items()}
    vistos=bruto.get("vistos")
    ultimos=bruto.get("ultimos")
    return {**valores,"origem":ORIGEM,"ts":agora,"autoriza_execucao":False,
            "vistos":list(vistos)[-96:] if isinstance(vistos,list) else [],
            "ultimos":dict(ultimos) if isinstance(ultimos,Mapping) else {},
            "ultimo_marco":str(bruto.get("ultimo_marco",""))[:60],
            "observado":bool(bruto.get("observado"))}

def retrato_incorporado(mental:Mapping[str,Any],*,agora:float|None=None)->dict:
    e=_estado(mental,time.time() if agora is None else agora)
    return {**{k:round(e[k],1) for k in BASE},"origem":ORIGEM,
            "observado":e["observado"],"ultimo_marco":e["ultimo_marco"],"autoriza_execucao":False}

def _marco(e,diag):
    sessao=e.get("sessao")
    if not sessao or sessao!=diag.get("sessao") or diag.get("aplicacao_confirmada") is not True:
        return None
    canal=diag.get("transporte")
    if canal not in {"serial","tcp","ble"} or (canal!="serial" and diag.get("canal_autenticado") is not True):
        return None
    if e.get("origem")!="executor_corpo" or e.get("recuperada_da_memoria") or e.get("autoriza_execucao") is not False:
        return None
    if e.get("tipo")=="episodio_sensorial":
        if e.get("observacao_confirmada") is not True or e.get("transporte_observado")!=canal:
            return None
        if e.get("familia")=="protecao_sensorial":
            s=diag.get("sensores") or {}; g=s.get("protecao") or {}
            if (s.get("origem")!="owner_usb_dist_guard" or s.get("recente") is not True
                or g.get("origem")!="executor_protecao_esp" or g.get("recente") is not True
                or g.get("autoriza_execucao") is not False
                or g.get("incidente_id")!=e.get("incidente_id") or g.get("fase")!=e.get("fase")
                or g.get("risco")!=e.get("risco")): return None
            fase=e.get("fase")
            if e.get("risco_inicial_observado")!="OBSTACULO": return None
            ref=f"{sessao}:parede:{e['incidente_id']}"
            if fase=="FRUSTRADA": return ref+":esgotada","busca_esgotada",(-15,-13,-12,23),0
            if fase=="ESPERA_BUSCA": return ref+":espera","busca_em_espera",(-7,-4,-5,10),1.5
            if fase=="CONCLUIDA" and e.get("risco")=="NENHUM": return ref+":saida","protecao_concluida",(9,7,0,-13),0
            if e.get("risco")=="OBSTACULO" and fase in {"RECUANDO","PAUSA","BUSCANDO","CONFERINDO"}:
                return ref+":inicio","obstaculo",(-5,3,-2,7),2
        if e.get("familia")=="manuseio_inercial":
            i=diag.get("imu") or {}; fase=e.get("fase_manuseio")
            evento=e.get("evento_manuseio")
            if (i.get("origem")!="imu_esp" or i.get("recente") is not True or i.get("autoriza_execucao") is not False
                or i.get("fase_manuseio")!=fase or i.get("evento_manuseio")!=evento or type(evento) is not int or evento<=0):
                return None
            episodio=e.get("id_episodio_manuseio")
            if type(episodio) is int and episodio>0 and episodio==i.get("id_episodio_manuseio"):
                ref=f"{sessao}:imu_ep:{episodio}"
            else:ref=f"{sessao}:imu:{evento}"
            if fase in {"SUSTO","DESORIENTADA","INVERTIDA","DESCONFIADA","CURIOSA","LATERAL","EM_PE"}:
                return ref+":inicio","mudanca_postura",(-9,-6,-4,12),0
            if fase in {"RESMUNGO","PROTESTO_LATERAL","PROTESTO_VERTICAL","PROTESTO_INVERTIDA"}:
                return ref+":protesto","manuseio_persistente",(-13,-9,-7,19),0
            if fase=="RECOMPONDO" and i.get("manuseio")=="ESTAVEL":
                return ref+":estavel","estabilidade_recuperada",(3,2,1,-4),0
    elif (e.get("origem_intencao") in {"mente_causal","llm_principal"} and e.get("nome")=="passeio_rota_continua"
          and e.get("confirmado") is True and e.get("parada_confirmada") is True and e.get("fim_programado") is True):
        ms=e.get("janela_atividade_observada_ms")
        if type(ms) is int and 1000<=ms<=25000:
            return f"{sessao}:passeio:{e['id']}","passeio_concluido",(5,5,-min(14,ms/1400),-8),0
    return None

def incorporar_experiencia(mental:Mapping[str,Any],e:Mapping[str,Any],diag:Mapping[str,Any],*,agora:float)->dict:
    """Funcao pura para uso dentro da mesma transacao que registra experiencia."""
    ts=e.get("ts")
    if type(ts) not in (int,float) or not math.isfinite(ts) or not 0<=agora-ts<=2:
        return dict(mental)
    marco=_marco(e,diag)
    if not marco:return dict(mental)
    ref,nome,deltas,intervalo=marco
    atual=_estado(mental,agora)
    if ref in atual["vistos"]:return dict(mental)
    ultimo=_numero(atual["ultimos"].get(nome),-1e12)
    atual["vistos"]=(atual["vistos"]+[ref])[-96:]
    if agora-ultimo>=intervalo:
        for k,d in zip(BASE,deltas): atual[k]=_limite(atual[k]+d)
        atual["ultimos"][nome]=agora
        atual.update(ultimo_marco=nome,observado=True)
    return {**mental,CHAVE:atual}

def precisa_quietude(retrato:Mapping[str,Any])->bool:
    """Pode retirar iniciativa, nunca criar autorizacao."""
    if retrato.get("origem")!=ORIGEM or retrato.get("observado") is not True:return False
    return (_numero(retrato.get("paciencia"),90)<=25 or _numero(retrato.get("frustracao"),5)>=72
            or _numero(retrato.get("disposicao"),85)<=32 or _numero(retrato.get("curiosidade"),80)<=30)


# Conversa e corpo partilham a mesma motivacao, mas nao a autoridade.
# Apenas episodios efetivamente aceitos pela mente; encenacao solicitada,
# leitura do estado do usuario e mera correcao nao sao experiencias afetivas.
def incorporar_afeto_conversacional(mental,conversa,*,agora):
    from mente_laylay.emocoes.contrato_causal import evento_pode_alterar_estado
    from mente_laylay.emocoes.estado_emocional import retrato_emocional_expressavel
    e=conversa.get("episodio_emocional") or {}
    if not isinstance(e,Mapping):return dict(mental)
    origem=e.get("origem")
    if origem not in {"reconhecimento_social_usuario","resultado_operacional","direcao_social_evento_observado"}:
        return dict(mental)
    ref=e.get("evidencia_ref")
    ts=e.get("ts")
    if (not isinstance(ref,str) or not ref or type(ts) not in (int,float)
        or not math.isfinite(ts) or not 0<=agora-ts<=120
        or _numero(e.get("confianca"),0)<.90 or e.get("persistencia_pessoal") is not False
        or not evento_pode_alterar_estado(e,agora=agora)):
        return dict(mental)
    quadro=mental.get("eventos_emocionais_causais") or {}
    if not any(x==e for x in [quadro.get("atual"),*(quadro.get("historico") or [])]):
        return dict(mental)
    emo,nivel=retrato_emocional_expressavel(conversa,agora=agora)
    if emo!=e.get("emocao"):return dict(mental)
    if origem=="reconhecimento_social_usuario":
        if e.get("alvo")!="laylay":return dict(mental)
        if e.get("motivo_expressao")=="elogio_pessoal_direto":
            nome,deltas="reconhecimento_positivo",(6,5,5,-8)
        elif e.get("motivo_expressao") in {"critica_pessoal_direto","rejeicao_pessoal_direto"}:
            # Uma avaliacao pessoal pode reduzir iniciativa, nunca punir ou
            # responsabilizar o usuario; nao afeta preferencias permanentes.
            nome,deltas="avaliacao_pessoal",(-2,-3,-4,3)
        else:return dict(mental)
    elif origem=="resultado_operacional":
        if e.get("natureza_evidencia")!="fato_observado":return dict(mental)
        nome="resultado_da_atividade"
        deltas={"alegre":(5,5,4,-7),"acalmando-se":(5,2,1,-8),
                "irritada":(-4,-2,-3,5),"brava":(-5,-3,-4,7),
                "triste":(-2,-3,-5,3)}.get(emo)
        if deltas is None:return dict(mental)
    else:
        # Empatia com sofrimento alheio nao deve produzir frustracao corporal.
        if e.get("sensibilidade")!="normal" or e.get("alvo")!="laylay":return dict(mental)
        nome="experiencia_social"
        deltas={"alegre":(4,4,3,-5),"irritada":(-3,-1,-2,4),
                "brava":(-4,-2,-3,5),"acalmando-se":(3,2,1,-4)}.get(emo)
        if deltas is None:return dict(mental)
    atual=_estado(mental,agora)
    ref="social:"+ref
    if ref in atual["vistos"]:return dict(mental)
    atual["vistos"]=(atual["vistos"]+[ref])[-96:]
    ultimo=_numero(atual["ultimos"].get(nome),-1e12)
    if agora-ultimo>=4:
        for k,d in zip(BASE,deltas):atual[k]=_limite(atual[k]+d)
        atual["ultimos"][nome]=agora
        atual.update(ultimo_marco=nome,observado=True)
    return {**mental,CHAVE:atual}

def sincronizar_motivacao_social(estado,*,agora=None):
    """Consume uma ocorrencia uma unica vez, sob o lock canonico."""
    transacao=getattr(estado,"atualizar_dominios",None)
    if not callable(transacao):return False
    agora=time.time() if agora is None else agora
    # Fast read path before deep-copying all domains on route renewals.
    obter=getattr(estado,"obter_copia",None)
    if callable(obter):
        e=obter("conversacional","episodio_emocional",{}) or {}
        if e.get("origem") not in {"reconhecimento_social_usuario","resultado_operacional","direcao_social_evento_observado"}:
            return False
        atual=obter("mental",CHAVE,{}) or {}
        if "social:"+str(e.get("evidencia_ref") or "") in atual.get("vistos",[]):
            return False
    def publicar(dom):
        atual=dom["mental"]
        novo=incorporar_afeto_conversacional(atual,dom["conversacional"],agora=agora)
        if novo.get(CHAVE)==atual.get(CHAVE):return None
        return {"mental":novo,"conversacional":dom["conversacional"]}
    return bool(transacao(("mental","conversacional"),publicar))
