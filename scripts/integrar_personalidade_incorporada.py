from pathlib import Path
from datetime import datetime
import shutil
paths={k:Path(v) for k,v in {
"m":"mente_laylay/emocoes/estado_incorporado.py",
"a":"mente_laylay/emocoes/incorporacao_corporal.py",
"c":"mente_laylay/autonomia/companhia_corporal.py",
"o":"mente_laylay/especialistas/corpo_motor_runtime.py",
"p":"mente_laylay/cognicao/modelo_corporal.py"}.items()}
s={k:p.read_text(encoding="utf-8") for k,p in paths.items()}
def rep(k,a,b):
    assert s[k].count(a)==1,(k,a[:100],s[k].count(a))
    s[k]=s[k].replace(a,b,1)
s["m"]+='''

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
    def publicar(dom):
        atual=dom["mental"]
        novo=incorporar_afeto_conversacional(atual,dom["conversacional"],agora=agora)
        if novo.get(CHAVE)==atual.get(CHAVE):return None
        return {"mental":novo,"conversacional":dom["conversacional"]}
    return bool(transacao(("mental","conversacional"),publicar))
'''
rep("a",'''        and diag.get("transporte") in {"tcp", "serial", "ble"}
        and e.get("sessao")''','''        and diag.get("transporte") in {"tcp", "serial", "ble"}
        and (diag.get("transporte")=="serial" or diag.get("canal_autenticado") is True)
        and e.get("sessao")''')
rep("a",'''    ref=f"corpo:{e['id']}:{marco}"''','''    episodio_manuseio=e.get("id_episodio_manuseio")
    if (e.get("familia")=="manuseio_inercial" and type(episodio_manuseio) is int and episodio_manuseio>0
        and (diag.get("imu") or {}).get("id_episodio_manuseio")==episodio_manuseio):
        ref=f"corpo:{e['sessao']}:imu:{episodio_manuseio}:{marco}"
    else:ref=f"corpo:{e['id']}:{marco}"''')
# Do not erase an active anger merely because posture changes to surprise.
rep("a",'''        if emo=="acalmando-se":''','''        if emo=="surpresa" and atual in {"brava","irritada"} and nivel_atual>=2:
            return None
        if emo=="acalmando-se":''')
rep("a",'''        if (e.get("tipo")!="episodio_sensorial" or e.get("origem")!="executor_corpo"''','''        if (e.get("tipo")!="episodio_sensorial" or e.get("origem")!="executor_corpo" or e.get("recuperada_da_memoria")''')
rep("a",'''        elif e.get("familia")=="manuseio_inercial" and e.get("fase_manuseio") in {
            "RESMUNGO","PROTESTO_LATERAL","PROTESTO_VERTICAL","PROTESTO_INVERTIDA","DESORIENTADA","SUSTO","RECOMPONDO"}:
            descricao="minha IMU registrou "+str(e["fase_manuseio"]).lower()
        else: continue''','''        elif e.get("familia")=="protecao_sensorial" and (e.get("fase")=="CONCLUIDA" or "protecao_concluida" in marcos):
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
        else: continue''')
rep("c","from mente_laylay.emocoes.estado_incorporado import retrato_incorporado, precisa_quietude","from mente_laylay.emocoes.estado_incorporado import retrato_incorporado, sincronizar_motivacao_social")
rep("c",'''    def _processar_companhia(self) -> dict[str, Any]:
        retrato = self._retrato()''','''    def _processar_companhia(self) -> dict[str, Any]:
        sincronizar_motivacao_social(self.estado)
        retrato = self._retrato()''')
rep("c",'''            conversa=self._conversa()
            mental=self.estado.retrato_dominio("mental") if self.estado is not None else {}
            emo_atual,nivel_atual,_=self._retrato()''','''            sincronizar_motivacao_social(self.estado)
            conversa=self._conversa()
            mental=self.estado.retrato_dominio("mental") if self.estado is not None else {}
            emo_atual,nivel_atual,_=self._retrato()''')
rep("o",'''        from mente_laylay.emocoes.estado_incorporado import retrato_incorporado
        diag = self.transporte.diagnostico()''','''        from mente_laylay.emocoes.estado_incorporado import retrato_incorporado, sincronizar_motivacao_social
        sincronizar_motivacao_social(self.estado)
        diag = self.transporte.diagnostico()''')
rep("p",'''        retrato+="Motivacao corporal interna, nao leitura fisica: use-a naturalmente quando pertinente, sem atribuir culpa. "''','''        retrato+=("Motivacao corporal interna, nao leitura fisica: conversa e vivencias influenciam minha iniciativa. "
            "Mantenha a personalidade e expresse apenas o estado causal vigente, sem inventar emocoes ou atribuir culpa. "
            "Nao exponha porcentagens internas nem force comentarios corporais, salvo se perguntado. ")''')
for k,p in paths.items():compile(s[k],str(p),"exec")
b=Path("artifacts/rosto_oled")/("antes_personalidade_incorporada_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
b.mkdir(parents=True)
for k,p in paths.items():shutil.copy2(p,b/p.name)
for k,p in paths.items():p.write_text(s[k],encoding="utf-8")
print("BACKUP:",b)
