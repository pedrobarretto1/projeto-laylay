from pathlib import Path
from datetime import datetime
import shutil
paths={k:Path(v) for k,v in {
"exp":"mente_laylay/memoria_mental/experiencia_corporal_runtime.py",
"comp":"mente_laylay/autonomia/companhia_corporal.py",
"ritmo":"mente_laylay/cognicao/ritmo_incorporado.py",
"afeto":"mente_laylay/emocoes/incorporacao_corporal.py",
"motor":"mente_laylay/especialistas/corpo_motor_runtime.py",
"modelo":"mente_laylay/cognicao/modelo_corporal.py"}.items()}
s={k:p.read_text(encoding="utf-8") for k,p in paths.items()}
def rep(k,a,b):
    assert s[k].count(a)==1,(k,a[:100],s[k].count(a))
    s[k]=s[k].replace(a,b,1)
rep("exp","from mente_laylay.emocoes.incorporacao_corporal import registrar_afeto_corporal",
'''from mente_laylay.emocoes.incorporacao_corporal import registrar_afeto_corporal
from mente_laylay.emocoes.estado_incorporado import incorporar_experiencia''')
rep("exp",'''                return {**mental, "historico_corporal":_limitar_historico(h), "experiencia_corporal":e}''',
'''                novo={**mental, "historico_corporal":_limitar_historico(h), "experiencia_corporal":e}
                return incorporar_experiencia(novo,e,diagnostico,agora=agora)''')
rep("exp",'''            self.estado.atualizar("mental", lambda mental: {**mental,
                "historico_corporal": _limitar_historico(list(mental.get("historico_corporal") or []) + [e]),
                "experiencia_corporal": e})''',
'''            self.estado.atualizar("mental", lambda mental: incorporar_experiencia({**mental,
                "historico_corporal": _limitar_historico(list(mental.get("historico_corporal") or []) + [e]),
                "experiencia_corporal": e},e,diagnostico,agora=e["ts"]))''')
rep("exp",'''        novo = False
        with self._lock:
            if self.estado is not None:
                def publicar(mental):
                    nonlocal novo, e''',
'''        novo = False
        try:
            diag_motivacao=self.diagnostico_getter()
        except Exception:
            diag_motivacao={}
        with self._lock:
            if self.estado is not None:
                def publicar(mental):
                    nonlocal novo, e''')
rep("exp",'''                    return {**mental, "historico_corporal": _limitar_historico(historico + [e]), "experiencia_corporal": e}''',
'''                    atualizado={**mental, "historico_corporal": _limitar_historico(historico + [e]), "experiencia_corporal": e}
                    return incorporar_experiencia(atualizado,e,diag_motivacao,agora=e["ts"])''')
rep("comp","from mente_laylay.cognicao.ritmo_incorporado import duracao_passeio, pausa_apos_passeio, MAX_PASSEIO_S",
'''from mente_laylay.cognicao.ritmo_incorporado import duracao_passeio, pausa_apos_passeio, MAX_PASSEIO_S
from mente_laylay.emocoes.estado_incorporado import retrato_incorporado, precisa_quietude''')
rep("comp",'''        ritmo.update(tempo_sem_gesto_s=max(0, agora - concessao.get("ultimo_fim_gesto", agora)),''',
'''        mental=self.estado.retrato_dominio("mental") if self.estado is not None else {}
        ritmo["estado_incorporado"]=retrato_incorporado(mental)
        ritmo.update(tempo_sem_gesto_s=max(0, agora - concessao.get("ultimo_fim_gesto", agora)),''')
rep("comp",'''if decisao.nome=="descansar" and decisao.motivo=="equilibrio_de_atividade_recente":''',
'''if decisao.nome=="descansar" and decisao.motivo in {"equilibrio_de_atividade_recente","quietude_por_vivencias_acumuladas"}:''')
rep("comp",'''            pausa = self.monotonic() < c.get("pausa_intencional_ate",0)''',
'''            mental=self.estado.retrato_dominio("mental") if self.estado is not None else {}
            pausa = self.monotonic() < c.get("pausa_intencional_ate",0) or precisa_quietude(retrato_incorporado(mental))''')
rep("comp",'''            conversa=self._conversa()
            return (permitido and not self._atencao_prioritaria() and not projetar_execucao_operacional(self._atividade())''',
'''            conversa=self._conversa()
            mental=self.estado.retrato_dominio("mental") if self.estado is not None else {}
            quietude=precisa_quietude(retrato_incorporado(mental))
            reflexo=(d.get("sensores") or {}).get("protecao",{}).get("reflexo_ativo") is True
            return (permitido and (not quietude or reflexo) and not self._atencao_prioritaria() and not projetar_execucao_operacional(self._atividade())''')
rep("ritmo","from typing import Mapping, Any","from typing import Mapping, Any\nfrom mente_laylay.emocoes.estado_incorporado import precisa_quietude, ORIGEM")
rep("ritmo",'''    segundos+= (0,2,-1,1)[ritmo.get("passeios_sessao",0)%4]''',
'''    segundos+= (0,2,-1,1)[ritmo.get("passeios_sessao",0)%4]
    estado=ritmo.get("estado_incorporado") or {}
    if estado.get("origem")==ORIGEM and estado.get("observado") is True:
        segundos+=round((estado["disposicao"]-85)/10+(estado["curiosidade"]-80)/15-estado["frustracao"]/20)''')
rep("ritmo",'''    return min(16.0,max(4.0,4+segundos_observados*.35+min(3,carga/12000)''',
'''    estado=ritmo.get("estado_incorporado") or {}
    ajuste=0
    if estado.get("origem")==ORIGEM and estado.get("observado") is True:
        ajuste=max(0,(85-estado["disposicao"])/12+estado["frustracao"]/25)
    return min(16.0,max(4.0,ajuste+4+segundos_observados*.35+min(3,carga/12000)''')
rep("ritmo",'''    limite=45000''',
'''    estado=ritmo.get("estado_incorporado") or {}
    if estado.get("origem")==ORIGEM and estado.get("observado") is True:
        pontos["curiosa"]+=round((estado["curiosidade"]-80)/3)
        pontos["explorar"]+=round((estado["disposicao"]-85)/3)
        pontos["descansar"]+=round(estado["frustracao"]/3)
        if precisa_quietude(estado):
            return "descansar","quietude_por_vivencias_acumuladas",8,pontos
    limite=45000''')
rep("afeto","from mente_laylay.emocoes.contrato_causal import criar_evento_emocional_causal",
'''from mente_laylay.emocoes.contrato_causal import criar_evento_emocional_causal
from mente_laylay.emocoes.estado_incorporado import retrato_incorporado''')
rep("afeto",'''        nivel_evento=nivel
        if emo=="acalmando-se":''',
'''        nivel_evento=nivel
        motivacao=retrato_incorporado(m,agora=agora)
        emocao_evento=emo
        if emo=="irritada" and motivacao.get("observado") is True:
            if motivacao["frustracao"]>=72 or motivacao["paciencia"]<=25:
                emocao_evento="brava"
                nivel_evento=3 if motivacao["frustracao"]>=90 else 2
            elif motivacao["frustracao"]>=48:
                nivel_evento=3
        if emo=="acalmando-se":''')
rep("afeto",'''        elif any(x.get("origem")==ORIGEM and x.get("emocao")==emo
                 and 0<=agora-float(x.get("ts") or 0)<COOLDOWN_AFETO_S for x in anteriores):''',
'''        elif any(x.get("origem")==ORIGEM and x.get("emocao")==emocao_evento
                 and int(x.get("nivel") or 0)>=nivel_evento
                 and 0<=agora-float(x.get("ts") or 0)<COOLDOWN_AFETO_S for x in anteriores):''')
rep("afeto",'''permite_expressao=True,emocao=emo,nivel=nivel_evento,''','''permite_expressao=True,emocao=emocao_evento,nivel=nivel_evento,''')
rep("afeto",'''            nivel_evento=nivel_atual
        elif any''',
'''            if motivacao.get("observado") and (motivacao["frustracao"]>=55 or motivacao["paciencia"]<=30):
                return None
            nivel_evento=nivel_atual
        elif any''')
rep("motor","from mente_laylay.emocoes.incorporacao_corporal import vivencia_incorporada",
'''from mente_laylay.emocoes.incorporacao_corporal import vivencia_incorporada
        from mente_laylay.emocoes.estado_incorporado import retrato_incorporado''')
rep("motor",'''            "vivencia_incorporada": vivencia_incorporada(mental_atual, diag),''',
'''            "vivencia_incorporada": vivencia_incorporada(mental_atual, diag),
            "estado_incorporado": retrato_incorporado(mental_atual),''')
rep("modelo",'''    if "turno_id" in fatos:''',
'''    motivacao=modelo.get("estado_incorporado")
    if isinstance(motivacao,Mapping) and motivacao.get("origem")=="motivacao_corporal_observada" and motivacao.get("observado") is True:
        fatos["estado_incorporado"]={k:motivacao[k] for k in ("paciencia","curiosidade","disposicao","frustracao","ultimo_marco")}
    if "turno_id" in fatos:''')
rep("modelo",'''    if fatos.get("vivencia_incorporada"):''',
'''    if fatos.get("estado_incorporado"):
        retrato+="Motivacao corporal interna, nao leitura fisica: use-a naturalmente quando pertinente, sem atribuir culpa. "
    if fatos.get("vivencia_incorporada"):''')
for k,p in paths.items():compile(s[k],str(p),"exec")
backup=Path("artifacts/rosto_oled")/("antes_estado_incorporado_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
backup.mkdir(parents=True)
for k,p in paths.items():shutil.copy2(p,backup/p.name)
for k,p in paths.items():p.write_text(s[k],encoding="utf-8")
print("BACKUP:",backup)
