"""Vinculo afetivo do corpo observado. Nao concede movimento nem atribui culpa."""
from __future__ import annotations

import math
import time
from typing import Any, Mapping

from mente_laylay.emocoes.contrato_causal import criar_evento_emocional_causal
from mente_laylay.emocoes.estado_incorporado import retrato_incorporado
from mente_laylay.emocoes.estado_emocional import aplicar_evento_emocional, retrato_emocional_expressavel
from mente_laylay.memoria_mental.eventos_emocionais import publicar_evento_emocional_causal

ORIGEM = "experiencia_corporal_observada"
VALIDADE_AFETO_S = 45.0
COOLDOWN_AFETO_S = 30.0

def _observacao_valida(e: Mapping[str, Any], diag: Mapping[str, Any], agora: float) -> bool:
    ts = e.get("ts")
    return bool(diag.get("conectado") is True and diag.get("aplicacao_confirmada") is True
        and diag.get("transporte") in {"tcp", "serial", "ble"}
        and (diag.get("transporte")=="serial" or diag.get("canal_autenticado") is True)
        and e.get("sessao") and e.get("sessao")==diag.get("sessao")
        and e.get("origem")=="executor_corpo" and e.get("tipo")=="episodio_sensorial"
        and e.get("observacao_confirmada") is True and e.get("autoriza_execucao") is False
        and not e.get("recuperada_da_memoria") and type(ts) in {int,float}
        and math.isfinite(ts) and 0<=agora-ts<=2 and e.get("id"))

def _causa_observada(e: Mapping[str, Any], diag: Mapping[str, Any]):
    if e.get("familia")=="protecao_sensorial":
        s=diag.get("sensores") or {}; g=s.get("protecao") or {}
        if (s.get("recente") is not True or s.get("origem")!="owner_usb_dist_guard"
            or g.get("origem")!="executor_protecao_esp" or g.get("recente") is not True
            or g.get("autoriza_execucao") is not False or g.get("incidente_id")!=e.get("incidente_id")
            or g.get("fase")!=e.get("fase") or g.get("risco")!=e.get("risco")):
            return None
        if e.get("fase")=="FRUSTRADA" and e.get("risco") in {"OBSTACULO","NENHUM"}:
            return ("busca_esgotada","irritada",2,"Minha busca por uma passagem chegou ao estado de descanso por tentativas esgotadas.")
        if e.get("fase")=="CONCLUIDA" and e.get("risco")=="NENHUM":
            return ("protecao_concluida","acalmando-se",2,"Meu reflexo de protecao terminou sem alerta atual; a passagem inteira nao foi medida.")
    elif e.get("familia")=="manuseio_inercial":
        i=diag.get("imu") or {}; f=e.get("fase_manuseio")
        if (i.get("origem")!="imu_esp" or i.get("recente") is not True
            or i.get("autoriza_execucao") is not False or i.get("fase_manuseio")!=f
            or i.get("evento_manuseio")!=e.get("evento_manuseio")):
            return None
        if f in {"RESMUNGO","PROTESTO_LATERAL","PROTESTO_VERTICAL","PROTESTO_INVERTIDA"}:
            return ("manuseio_persistente","irritada",2,"Minha postura ou movimento inercial mudou repetidamente; nao sei quem causou isso.")
        if f in {"SUSTO","DESORIENTADA","INVERTIDA"}:
            return ("manuseio_susto","surpresa",1,"Minha IMU registrou uma mudanca corporal que pede recomposicao.")
        if f=="RECOMPONDO" and i.get("manuseio")=="ESTAVEL":
            return ("manuseio_recuperacao","acalmando-se",1,"Minha IMU voltou a registrar estabilidade.")
    return None

def registrar_afeto_corporal(estado: Any, e: Mapping[str, Any], diag: Mapping[str, Any],
                             *, agora: float|None=None, prioridade: bool=False) -> bool:
    """Deriva e publica pelo contrato canonico, uma vez por marco observado.
    Nunca reabre memoria antiga, substitui fala em curso ou autoriza tracao.
    """
    agora=time.time() if agora is None else agora
    transacionar=getattr(estado,"atualizar_dominios",None)
    if prioridade or not callable(transacionar) or not _observacao_valida(e,diag,agora):
        return False
    causa=_causa_observada(e,diag)
    if not causa: return False
    marco,emo,nivel,descricao=causa
    episodio_manuseio=e.get("id_episodio_manuseio")
    if (e.get("familia")=="manuseio_inercial" and type(episodio_manuseio) is int and episodio_manuseio>0
        and (diag.get("imu") or {}).get("id_episodio_manuseio")==episodio_manuseio):
        ref=f"corpo:{e['sessao']}:imu:{episodio_manuseio}:{marco}"
    else:ref=f"corpo:{e['id']}:{marco}"
    def publicar(dom):
        m=dom["mental"]; c=dom["conversacional"]
        quadro=m.get("eventos_emocionais_causais") or {}
        anteriores=[x for x in quadro.get("historico",[]) if isinstance(x,Mapping)]
        if any(x.get("evidencia_ref")==ref for x in anteriores):
            return None
        if c.get("audio_playing") or c.get("is_speaking"):
            return None
        atual,nivel_atual=retrato_emocional_expressavel(c,agora=agora)
        episodio=c.get("episodio_emocional") or {}
        if atual!="calma" and episodio.get("origem")!=ORIGEM:
            return None
        nivel_evento=nivel
        motivacao=retrato_incorporado(m,agora=agora)
        emocao_evento=emo
        if emo=="irritada" and motivacao.get("observado") is True:
            if motivacao["frustracao"]>=72 or motivacao["paciencia"]<=25:
                emocao_evento="brava"
                nivel_evento=3 if motivacao["frustracao"]>=90 else 2
            elif motivacao["frustracao"]>=48:
                nivel_evento=3
        if emo=="surpresa" and atual in {"brava","irritada"} and nivel_atual>=2:
            return None
        if emo=="acalmando-se":
            # Recuperacao somente de afeto corporal ativo da mesma familia.
            if atual=="calma" or episodio.get("origem")!=ORIGEM or episodio.get("alvo")!=e.get("familia"):
                return None
            if motivacao.get("observado") and (motivacao["frustracao"]>=55 or motivacao["paciencia"]<=30):
                return None
            nivel_evento=nivel_atual
        elif any(x.get("origem")==ORIGEM and x.get("emocao")==emocao_evento
                 and int(x.get("nivel") or 0)>=nivel_evento
                 and 0<=agora-float(x.get("ts") or 0)<COOLDOWN_AFETO_S for x in anteriores):
            return None
        evento=criar_evento_emocional_causal(origem=ORIGEM,causa=descricao,evidencia_ref=ref,
            natureza_evidencia="fato_observado",responsabilidade="ambigua",confianca=.95,
            relevancia=.82,novidade=.85,intensidade=nivel_evento,alvo=e["familia"],
            validade_s=VALIDADE_AFETO_S,permite_expressao=True,emocao=emocao_evento,nivel=nivel_evento,
            motivo_expressao="vivencia_do_proprio_corpo",arco="alivio" if emo=="acalmando-se" else marco,ts=agora)
        novo=aplicar_evento_emocional(c,evento,agora=agora)
        if novo.get("episodio_emocional")!=evento: return None
        # Afeto corporal e transitorio: nao penalizar humor social/persistente.
        for k in ("humor_level","humor_last_update","humor_ultimo_evento_ref"):
            if k in c: novo[k]=c[k]
            else: novo.pop(k,None)
        return {"mental":{**m,"eventos_emocionais_causais":publicar_evento_emocional_causal(quadro,evento)},
                "conversacional":novo}
    return bool(transacionar(("mental","conversacional"),publicar))

def vivencia_incorporada(mental: Mapping[str,Any], diag: Mapping[str,Any], *, agora: float|None=None)->dict:
    """Contexto compacto em primeira pessoa, sem confundir passado com presente."""
    agora=time.time() if agora is None else agora
    recentes=[]
    for e in reversed(mental.get("historico_corporal") or []):
        if not isinstance(e,Mapping): continue
        ts=e.get("ts")
        if (e.get("tipo")!="episodio_sensorial" or e.get("origem")!="executor_corpo" or e.get("recuperada_da_memoria")
            or e.get("observacao_confirmada") is not True or e.get("autoriza_execucao") is not False
            or e.get("transporte_observado") not in {"serial","tcp","ble"}
            or type(ts) not in {int,float} or not math.isfinite(ts) or not 0<=agora-ts<=180):
            continue
        marcos=e.get("desfechos_observados") or []
        if "busca_esgotada" in marcos or e.get("fase")=="FRUSTRADA":
            descricao="esgotei as tentativas de desvio"
        elif e.get("familia")=="protecao_sensorial" and (e.get("fase")=="CONCLUIDA" or "protecao_concluida" in marcos):
            descricao="terminei uma manobra de protecao sem alerta naquele momento"
        elif e.get("familia")=="protecao_sensorial" and e.get("risco")=="OBSTACULO":
            descricao="meu sensor frontal detectou um obstaculo"
        elif e.get("familia")=="manuseio_inercial":
            descricao={
                "RESMUNGO":"minha postura mudou de forma persistente",
                "PROTESTO_LATERAL":"fiquei inclinada de lado por um tempo",
                "PROTESTO_VERTICAL":"fiquei na vertical por um tempo",
                "PROTESTO_INVERTIDA":"fiquei de ponta-cabeca por um tempo",
                "DESORIENTADA":"detectei uma mudanca acentuada de postura",
                "SUSTO":"registrei movimento brusco",
                "RECOMPONDO":"voltei a uma postura estavel",
                "CURIOSA":"percebi uma inclinacao",
                "LATERAL":"percebi uma postura lateral",
                "EM_PE":"percebi uma postura vertical",
                "INVERTIDA":"percebi uma postura invertida",
            }.get(e.get("fase_manuseio"))
            if not descricao:continue
        else: continue
        item={"vivencia":descricao,"ha_s":int(agora-ts),"historica":True}
        if not any(x["vivencia"]==descricao for x in recentes): recentes.append(item)
        if len(recentes)>=2: break
    if not recentes: return {}
    return {"experiencias_recentes":recentes,"autoriza_execucao":False,
            "limite":"Experiencias proprias observadas, nao prova de culpa, contato ou posicao."}
