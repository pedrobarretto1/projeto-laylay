from pathlib import Path
from datetime import datetime
import shutil
root=Path(__file__).resolve().parents[1]
files={'decisao':root/'mente_laylay/cognicao/decisao_corporal.py',
       'companhia':root/'mente_laylay/autonomia/companhia_corporal.py',
       'rosto':root/'mente_laylay/especialistas/rosto_oled_runtime.py',
       'experiencia':root/'mente_laylay/memoria_mental/experiencia_corporal_runtime.py',
       'modelo':root/'mente_laylay/cognicao/modelo_corporal.py'}
s={k:p.read_text(encoding='utf-8') for k,p in files.items()}
def rep(k,a,b):
 assert s[k].count(a)==1,(k,a[:100],s[k].count(a))
 s[k]=s[k].replace(a,b,1)
rep('decisao','from mente_laylay.especialistas.rosto_oled_runtime import projetar_rosto',
'''from mente_laylay.especialistas.rosto_oled_runtime import projetar_rosto
from mente_laylay.cognicao.ritmo_incorporado import escolher_ritmo_chao''')
rep('decisao','''        "descansar": "ficar_quietinha",''','''        "descansar": "ficar_quietinha",
        "curiosa": "avaliar_uma_nova_iniciativa_sem_mover",
        "observar": "acompanhar_as_leituras_do_ambiente_em_quietude",
        "recompor": "aguardar_estabilidade_do_proprio_corpo",''')
rep('decisao','''    duracao = 30 if mover else max(10, min(90, decisao.duracao_momento_s or 45))''',
'''    duracao = (max(8,min(30,decisao.duracao_momento_s or 30)) if mover else
        max(3,min(90,decisao.duracao_momento_s or 45)))''')
# A janela de objetivo inclui margem de inicio; transporte aplica o limite apos MACK.
rep('decisao','''"ate_monotonic": agora + duracao, "estado": "proposto" if mover else "mantendo_quietude",''',
'''        "ate_monotonic": agora + duracao + (7 if mover and decisao.nome=="explorar" else 0), "estado": "proposto" if mover else "mantendo_quietude",'''.lstrip())
start=s['decisao'].index('    if ritmo.get("exploracao_chao") is True:')
end=s['decisao'].index('    elif carga >= 20000:',start)
s['decisao']=s['decisao'][:start]+'''    if ritmo.get("exploracao_chao") is True:
        escolhido,motivo,duracao,pontos_chao=escolher_ritmo_chao(ritmo,emocao,nivel,agora)
        return IntencaoCorporal(escolhido,motivo,30,emocao,nivel,escolhido=="explorar",
            pontuacoes=tuple(pontos_chao.items()),duracao_momento_s=duracao)
'''+s['decisao'][end:].replace('    elif carga >= 20000:', '    if carga >= 20000:',1)
rep('decisao','''    if not exploracao_continua and (
            ocupada or (interacao_prioritaria and not visual["speaking"])
            or visual["activity"] in {"thinking", "executing", "listening", "preparando", "processando"}):''',
'''    if exploracao_continua and (visual["speaking"] or conversa.get("is_speaking") is True):
        return resultado("interagir","acompanhar_conversa_em_quietude",96)
    if (ocupada or (interacao_prioritaria and not visual["speaking"])
            or visual["activity"] in {"thinking", "executing", "listening", "preparando", "processando"}):''')
rep('decisao','''        if fase in FASES_REFLEXO:
            return resultado("atenta","reflexo_local_em_andamento",99)''','''        if fase in FASES_REFLEXO:
            return resultado("observar" if (ritmo_corporal or {}).get("exploracao_chao") else "atenta","reflexo_local_em_andamento",99)''')
rep('decisao','''    if exploracao_continua:
        if passeio_em_repouso:
            return resultado("descansar", "repouso_do_ciclo_de_exploracao", 35)
        return _decidir_ritmo(ritmo_corporal, emocao, nivel, agora)''',
'''    if exploracao_continua:
        # No chao, reacoes sociais/afetivas usam o rosto e a voz; nao iniciam
        # giros ou recuos nao avaliados. A tracao so pertence a explorar.
        if recuperacao_manuseio:
            return resultado("recompor","estabilidade_recuperada_apos_manuseio",92)
        if nova_falha and projetar_falha_operacional(atividade, agora=agora):
            return resultado("reagir_falha","falha_operacional_observada",85)
        if novo_sucesso and projetar_sucesso_operacional(atividade, agora=agora):
            return resultado("comemorar","sucesso_operacional_confirmado",80)
        if nova_emocao and emocao and nivel>=2:
            return resultado("expressar","mudanca_emocional_causal",70)
        if acomodar_exploracao():
            return resultado("descansar","acomodacao_apos_buscas",60)
        r=dict(ritmo_corporal or {})
        if passeio_em_repouso:
            r["pausa_restante_s"]=max(1,r.get("pausa_restante_s",0))
        return _decidir_ritmo(r,emocao,nivel,agora)''')
rep('companhia','from mente_laylay.cognicao.decisao_corporal import IntencaoCorporal, decidir_intencao_corporal, planejar_objetivo_curto',
'''from mente_laylay.cognicao.decisao_corporal import IntencaoCorporal, decidir_intencao_corporal, planejar_objetivo_curto
from mente_laylay.cognicao.ritmo_incorporado import duracao_passeio, pausa_apos_passeio, MAX_PASSEIO_S''')
rep('companhia','''                    "intencao": dict(self._intencao),
                    "continuidade_intencao": True''','''                    "intencao": dict(self._intencao),
                    "pausa_intencional_restante_s": round(max(0,concessao.get("pausa_intencional_ate",0)-self.monotonic()),1),
                    "janela_maxima_passeio_s": MAX_PASSEIO_S if self.perfil_corporal==PERFIL_EXPLORACAO_CHAO else None,
                    "continuidade_intencao": True''')
rep('companhia','''            vigente = bool(c.get("passeio") and not self._ordens_manuais
                and c.get("sessao") == diag.get("sessao")''','''            # Em pausa planejada nao iniciar nova busca autonoma. Uma busca
            # ativa e o destravamento de FRUSTRADA mantem as guardas existentes.
            pausa = self.monotonic() < c.get("pausa_intencional_ate",0)
            conversa = self._conversa()
            vigente = bool(c.get("passeio") and not self._ordens_manuais
                and (not pausa or p.get("reflexo_ativo") is True or p.get("fase")=="FRUSTRADA")
                and not (conversa.get("audio_playing") or conversa.get("is_speaking"))
                and c.get("sessao") == diag.get("sessao")''')
rep('companhia','''                              "proximo_passeio": self.monotonic() + 8}''','''                              "proximo_passeio": self.monotonic() + 8,
                              "pausa_intencional_ate": self.monotonic()+8 if self.perfil_corporal==PERFIL_EXPLORACAO_CHAO else 0}''')
rep('companhia','''                         espaco_para_explorar=passeio_chao is not None, bloqueio_exploracao=bloqueio_passeio)''','''                         espaco_para_explorar=passeio_chao is not None, bloqueio_exploracao=bloqueio_passeio,
                         pausa_restante_s=max(0,concessao.get("proximo_passeio",0)-agora),
                         passeios_sessao=self._passeios)''')
rep('companhia','''self._registrar_intencao(IntencaoCorporal("atenta", "aguardando_estabilidade_da_imu", 98, *retrato[:2]))''','''self._registrar_intencao(IntencaoCorporal("recompor", "aguardando_estabilidade_da_imu", 98, *retrato[:2]))''')
rep('companhia','''self._registrar_intencao(IntencaoCorporal("atenta", "descanso_por_busca_esgotada", 98, *retrato[:2]))''','''self._registrar_intencao(IntencaoCorporal("descansar", "descanso_por_busca_esgotada", 98, *retrato[:2]))''')
rep('companhia','''self._registrar_intencao(IntencaoCorporal("atenta", "aguardando_leitura_frontal", 98, *retrato[:2]))''','''self._registrar_intencao(IntencaoCorporal("observar", "aguardando_leitura_frontal", 98, *retrato[:2]))''')
rep('companhia','''            observar = decisao.nome == "atenta"
            self._fase_intencao''','''            observar = decisao.nome in {"atenta","curiosa","observar","recompor","interagir","expressar","comemorar","reagir_falha"}
            if exploracao_chao:
                self._observado = retrato
                if decisao.nome=="comemorar" and sucesso is not None: self._sucesso_observado=sucesso[0]
                if decisao.nome=="reagir_falha" and falha is not None: self._falha_observada=falha[0]
                # Dar tempo ao gesto expressivo natural e a quietude, sem
                # emitir PWM ou falsificar receipt de gesto.
                if decisao.nome in {"expressar","comemorar","reagir_falha","recompor","interagir","atenta"}:
                    with self._lock:
                        if self._concessao and self._concessao["id"]==c["id"]:
                            ate=self.monotonic()+4
                            self._concessao["proximo_passeio"]=max(self._concessao["proximo_passeio"],ate)
                            self._concessao["pausa_intencional_ate"]=max(self._concessao.get("pausa_intencional_ate",0),ate)
            self._fase_intencao''')
rep('companhia','''        rota_continua = exploracao_chao and gesto.nome == "passeio_rota_continua"
        passeio_longo''','''        rota_continua = exploracao_chao and gesto.nome == "passeio_rota_continua"
        janela_passeio_s=duracao_passeio(ritmo,retrato[0],retrato[1]) if rota_continua else 0
        passeio_longo''')
rep('companhia','''            return permitido and not self._atencao_prioritaria() and not projetar_execucao_operacional(self._atividade())
        def causa_vigente''','''            conversa=self._conversa()
            return (permitido and not self._atencao_prioritaria() and not projetar_execucao_operacional(self._atividade())
                    and not (conversa.get("audio_playing") or conversa.get("is_speaking")))
        def causa_vigente''')
rep('companhia','''                    kwargs_movimento["rota_continua"] = True''','''                    kwargs_movimento["rota_continua"] = True
                    kwargs_movimento["limite_rota_continua_s"] = janela_passeio_s''')
rep('companhia','''                    self._concessao["proximo_passeio"] = self.monotonic() + .3
                    self._motivo = str(retorno.get("motivo"))''','''                    espera=4 if retorno.get("motivo")=="rota_continua_encerrada" else .8
                    self._concessao["proximo_passeio"] = self.monotonic() + espera
                    if espera>=4:
                        self._concessao["pausa_intencional_ate"]=self._concessao["proximo_passeio"]
                    self._motivo = str(retorno.get("motivo"))''')
# After successful finite lease, a real pause starts once SACK has been received.
rep('companhia','''                    if exploracao_chao:
                        tracao = c.get("tracao_no_ciclo_ms", 0)''','''                    if rota_continua:
                        ultimo=receipts_mente[-1] if receipts_mente else {}
                        observado=max(0,min(25,ultimo.get("duracao_sessao_observada_ms",0)/1000))
                        pausa=pausa_apos_passeio(observado,ritmo,retrato[0])
                        self._concessao["tracao_no_ciclo_ms"]=0
                        self._concessao["giro_exploracao_pendente"]=False
                        self._concessao["pausa_intencional_ate"]=agora_fim+pausa
                    elif exploracao_chao:
                        tracao = c.get("tracao_no_ciclo_ms", 0)''')
# Every stop after hazard may still need a local search. Do not change that branch.
rep('rosto','''                    validar_continuidade: Callable[[], bool] | None = None) -> dict[str, Any]:
        """Movimento finito ou lease renovavel; jamais reenvia MOTOR apos falha."""''','''                    validar_continuidade: Callable[[], bool] | None = None,
                    limite_rota_continua_s: int | None = None) -> dict[str, Any]:
        """Movimento finito ou lease renovavel; jamais reenvia MOTOR apos falha."""
        if limite_rota_continua_s is not None and (not rota_continua
                or type(limite_rota_continua_s) is not int or not 8<=limite_rota_continua_s<=20):
            return self._receipt_motor(ok=False,motivo="janela_rota_continua_invalida")''')
rep('rosto','''        pwm = parada = False
        motivo = ""''','''        pwm = parada = False
        fim_programado = False
        motivo = ""''')
rep('rosto','''                prazo_movimento = inicio_confirmado + duracao_ms / 1000 + .02''','''                prazo_movimento = inicio_confirmado + duracao_ms / 1000 + .02
                prazo_rota=inicio_confirmado+limite_rota_continua_s if limite_rota_continua_s is not None else None''')
rep('rosto','''                    if rota_continua and not self._risco_motor and time.monotonic() >= proxima_renovacao:''','''                    if prazo_rota is not None and not self._risco_motor and time.monotonic()>=prazo_rota:
                        # Termino planejado nao e falha de Wi-Fi nem revogacao.
                        # O finally ainda exige SACK, mesmo nesta conclusao.
                        fim_programado=True
                        break
                    if rota_continua and not self._risco_motor and time.monotonic() >= proxima_renovacao:''')
rep('rosto','''                self._motor_pwm_confirmado, self._motor_parada_confirmada = pwm, parada
                self._erro_motor = motivo''','''                if fim_programado and self._risco_motor and not motivo:
                    motivo="interrompido_por_protecao:"+self._risco_motor
                self._motor_pwm_confirmado, self._motor_parada_confirmada = pwm, parada
                self._erro_motor = motivo''')
rep('rosto','''            receipt["rota_continua"] = True
            receipt["renovacoes_confirmadas"]''','''            receipt["rota_continua"] = True
            receipt["fim_programado"] = bool(fim_programado and receipt["ok"])
            receipt["janela_passeio_s"] = limite_rota_continua_s
            receipt["renovacoes_confirmadas"]''')
rep('rosto','''                    "motivo": motivo, "duracao_ms": receipt["duracao_sessao_observada_ms"],''','''                    "motivo": motivo or ("fim_programado" if receipt["fim_programado"] else ""),
                    "janela_passeio_s":limite_rota_continua_s,
                    "duracao_ms": receipt["duracao_sessao_observada_ms"],''')
rep('experiencia','''        if retorno.get("rotacao_medida_graus") is not None:''','''        # Tempo de sessao renovavel e estimativa conservadora de atividade,
        # separado da duracao de PWM comandada e sem prova de deslocamento.
        janelas=[r.get("duracao_sessao_observada_ms") for r in receipts if r.get("rota_continua") is True
                 and r.get("aplicacao_pwm_confirmada") is True]
        if janelas:
            e["janela_atividade_observada_ms"]=sum(min(25000,max(0,v)) for v in janelas if type(v) is int)
            e["fim_programado"]=bool(receipts[-1].get("fim_programado") is True)
        if retorno.get("rotacao_medida_graus") is not None:''')
rep('experiencia','''            if type(duracao) is not int or not 0 < duracao <= 20000:
                continue
            vistos.add(e["id"])''','''            janela=e.get("janela_atividade_observada_ms")
            if type(janela) is int and 0<janela<=25000:
                duracao=max(duracao or 0,janela)
            if type(duracao) is not int or not 0 < duracao <= 25000:
                continue
            vistos.add(e["id"])''')
rep('modelo','''        "Escolha nome: atenta (foco), interagir (conversa), expressar (emoção causal), comemorar (sucesso confirmado do pedido), "''','''        "Estados internos curiosa, observar e recompor são decisões do corpo, não nomes de proposta. "
        "Escolha nome: atenta (foco), interagir (conversa), expressar (emoção causal), comemorar (sucesso confirmado do pedido), "''')
backup=root/'artifacts/rosto_oled'/('antes_ritmo_incorporado_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
backup.mkdir(parents=True)
for p in files.values(): shutil.copy2(p,backup/p.name)
for k,p in files.items():
 compile(s[k],str(p),'exec')
for k,p in files.items(): p.write_text(s[k],encoding='utf-8')
print('BACKUP:',backup)
