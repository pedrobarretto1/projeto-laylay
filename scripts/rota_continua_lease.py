from pathlib import Path
import shutil,datetime
root=Path(__file__).resolve().parents[1]
files={k:root/v for k,v in {
'fw':'firmware/rosto_laylay/rosto_laylay.ino',
'guard':'firmware/rosto_laylay/protecao_corporal.h',
'pc':'mente_laylay/especialistas/rosto_oled_runtime.py',
'plan':'mente_laylay/autonomia/companhia_corporal.py',
'dec':'mente_laylay/cognicao/decisao_corporal.py'}.items()}
s={k:p.read_text(encoding='utf-8') for k,p in files.items()}
def rep(k,a,b):
 assert s[k].count(a)==1,(k,a[:100],s[k].count(a))
 s[k]=s[k].replace(a,b,1)
def reps(k,a,b,n):
 assert s[k].count(a)==n,(k,a[:100],s[k].count(a))
 s[k]=s[k].replace(a,b)
rep('fw','constexpr uint32_t ROTA_VIVA_SEM_RETORNO_MS = 1400;','''constexpr uint32_t ROTA_VIVA_SEM_RETORNO_MS = 1400;
// MOTOR5: concessao renovavel, nunca autorizacao eletrica permanente.
// O prazo independe de FACE: somente RKEEP correlacionado renova a tracao.
constexpr uint32_t ROTA_LEASE_MS = 2000;
uint32_t rotaRenovadaEm = 0, rotaRenovacaoSeq = 0;
constexpr bool leaseVencida(uint32_t agora, uint32_t renovada) {
  return uint32_t(agora - renovada) >= ROTA_LEASE_MS;
}
static_assert(!leaseVencida(1999,0) && leaseVencida(2000,0), "Prazo do watchdog");
static_assert(!leaseVencida(100,0xffffff00u), "Watchdog suporta overflow");
bool prazoMotorVencido(uint32_t agora) {
  return versaoMotor == 5 ? leaseVencida(agora, rotaRenovadaEm)
                         : uint32_t(agora - inicioMotor) >= duracaoMotor;
}''')
rep('fw','''  const bool espelhar = pwmEsquerdo < pwmDireito ||
      (pwmEsquerdo == pwmDireito && (sequenciaMotor & 1));
  const auto pose = poseRotaCuriosa(sequenciaMotor % 4, espelhar,
      idade, duracaoMotor, pwmEsquerdo, pwmDireito, rotaDistanciaFrontal(millis()));''','''  const uint32_t ciclo = versaoMotor == 5 ? idade / duracaoMotor : 0;
  const unsigned estilo = (sequenciaMotor + ciclo) % 4;
  const bool ladoInicial = pwmEsquerdo < pwmDireito ||
      (pwmEsquerdo == pwmDireito && (sequenciaMotor & 1));
  const bool espelhar = ladoInicial ^ bool(ciclo & 1);
  const int distancia = rotaDistanciaFrontal(millis());
  int baseE = pwmEsquerdo, baseD = pwmDireito;
  if (ciclo) {
    const auto anterior = poseRotaCuriosa((estilo+3)%4, !espelhar,
        duracaoMotor-1, duracaoMotor, baseE, baseD, distancia);
    baseE = anterior.e; baseD = anterior.d;
  }
  const auto pose = poseRotaCuriosa(estilo, espelhar,
      versaoMotor == 5 ? idade % duracaoMotor : idade,
      duracaoMotor, baseE, baseD, distancia);''')
# Three absolute checks in the ordinary motor loop; retain all session guards.
reps('fw','agora - inicioMotor >= duracaoMotor','prazoMotorVencido(agora)',3)
rep('fw','''"SESSAO_TTL" : "PRAZO"); return;''','''"SESSAO_TTL" : versaoMotor==5 ? "ROTA_LEASE" : "PRAZO"); return;''') if s['fw'].count('"SESSAO_TTL" : "PRAZO"); return;')==1 else reps('fw','"SESSAO_TTL" : "PRAZO"); return;','"SESSAO_TTL" : versaoMotor==5 ? "ROTA_LEASE" : "PRAZO"); return;',3)
rep('fw','    if (versaoMotor == 4) {','    if (versaoMotor == 4 || versaoMotor == 5) {')
rep('fw','&& strcmp(campos[1], "4"))','&& strcmp(campos[1], "4") && strcmp(campos[1], "5"))')
rep('fw','if (!strcmp(campos[1], "4") && !parada &&','if ((!strcmp(campos[1], "4") || !strcmp(campos[1], "5")) && !parada &&')
rep('fw','''       (tempo > ROTA_VIVA_SEM_RETORNO_MS && !rotaFrenteMedida(millis())))) {''','''       (tempo > ROTA_VIVA_SEM_RETORNO_MS && !rotaFrenteMedida(millis())) ||
       (!strcmp(campos[1], "5") && (tempo != ROTA_VIVA_MAX_MS || !rotaFrenteMedida(millis()))))) {''')
rep('fw','  rotaSemRetorno = false;\n  pwmEsquerdo = esquerdo;', '''  rotaSemRetorno = false;
  rotaRenovadaEm = agora; rotaRenovacaoSeq = 0;
  pwmEsquerdo = esquerdo;''')
rep('fw','if (!dormindo && motorAtivo && versaoMotor == 4 && !reflexoProtecaoAtivo() &&','if (!dormindo && motorAtivo && (versaoMotor == 4 || versaoMotor == 5) && !reflexoProtecaoAtivo() &&')
rep('guard','&& uint32_t(agora - inicioMotor) < duracaoMotor) {','&& !prazoMotorVencido(agora)) {')
rep('fw','void processarParada(const char *entrada) {','''void processarRenovacaoRota(const char *entrada) {
  char pacote[96], *c[5]; uint32_t seq, renovacao;
  if (!separarCampos(entrada,pacote,sizeof(pacote),c,5) ||
      strcmp(c[0],"RKEEP") || strcmp(c[1],"1") || !sessaoValida(c[2]) ||
      !conectado || strcmp(c[2],sessao) || !decimalSemSinal(c[3],seq) ||
      seq != sequenciaMotor || !decimalSemSinal(c[4],renovacao) ||
      !renovacao || renovacao<=rotaRenovacaoSeq || versaoMotor!=5) {
    responderLinha("ERROR 1 RKEEP_INVALIDA"); return;
  }
  const uint32_t agora=millis();
  if (motorAtivo && !reflexoProtecaoAtivo() && prazoMotorVencido(agora))
    pararMotorMotivo("ROTA_LEASE");
  if (!motorAtivo || reflexoProtecaoAtivo() || !ackMotorEmitido ||
      uint32_t(agora-ultimoPacote)>=ttl || !telaInicializada ||
      !motoresProntos || manuseioBloqueiaMotor(agora) || !rotaVivaFrenteVigente(agora)) {
    const auto &t=tracasUltimas[0];
    const char *motivo = t.seq==seq ? t.motivo : "ROTA_GUARDA";
    responder("RSTOP 1 %s %lu %s\\n",sessao,(unsigned long)seq,motivo);
    return; // jamais rearma ou altera o PWM aqui
  }
  rotaRenovacaoSeq=renovacao; rotaRenovadaEm=agora;
  responder("RACK 1 %s %lu %lu\\n",sessao,(unsigned long)seq,(unsigned long)renovacao);
}

void processarParada(const char *entrada) {''')
rep('fw','  if (!strncmp(entrada, "RVCAPS", 6)) {','''  if (!strncmp(entrada, "RCCAPS", 6)) {
    processarCapacidade(entrada, "RCCAPS", rotaVivaDisponivel() ? "CONTINUA1" : "CONTINUA0"); return;
  }
  if (!strncmp(entrada, "RKEEP ", 6)) { processarRenovacaoRota(entrada); return; }
  if (!strncmp(entrada, "RVCAPS", 6)) {''')
# Host negotiation and watchdog renewal. Manual MOTOR1/2/3/4 stay finite.
reps('pc','self._rota_curiosa = False','self._rota_curiosa = False\n        self._rota_continua = False',2)
rep('pc','"rota_curiosa": self._rota_curiosa,','"rota_curiosa": self._rota_curiosa,\n                    "rota_continua": self._rota_continua,')
rep('pc','                            self._rota_curiosa = self._esperar(f"RVCAPS 1 {self._sessao} CURIOSA1", .3, opcional=True)','''                            self._rota_curiosa = self._esperar(f"RVCAPS 1 {self._sessao} CURIOSA1", .3, opcional=True)
                            if self._rota_curiosa:
                                self._escrever(f"RCCAPS 1 {self._sessao}")
                                self._rota_continua = self._esperar(f"RCCAPS 1 {self._sessao} CONTINUA1", .3, opcional=True)''')
rep('pc','angulo_graus: int | None = None, rota_viva: bool = False)','angulo_graus: int | None = None, rota_viva: bool = False, rota_continua: bool = False)')
rep('pc','        if (type(rota_viva) is not bool or','''        if type(rota_continua) is not bool or (rota_continua and (
                rota_viva is not True or duracao_ms != 5000 or not callable(validar_inicio))):
            return self._receipt_motor(ok=False, motivo="rota_continua_invalida")
        if (type(rota_viva) is not bool or''')
rep('pc','                        (duracao_ms > 3200 and not self._rota_curiosa) or','''                        (duracao_ms > 3200 and not self._rota_curiosa) or
                        (rota_continua and not self._rota_continua) or''')
rep('pc','                    versao = 4 if rota_viva else 2 if suave else 1','                    versao = 5 if rota_continua else 4 if rota_viva else 2 if suave else 1')
rep('pc','                prazo_movimento = time.monotonic() + duracao_ms / 1000 + .02','''                inicio_confirmado = time.monotonic()
                prazo_movimento = inicio_confirmado + duracao_ms / 1000 + .02
                proxima_renovacao = inicio_confirmado
                renovacao = 0''')
rep('pc','''                    if validar_inicio is not None and not validar_inicio():
                        motivo = "concessao_expirada_antes_do_motor"
                        cancelar.set()
                        break
                    if (self._sensores_suportados''','''                    if self._deve_parar() or (validar_inicio is not None and not validar_inicio()):
                        motivo = "rota_continua_encerrada" if rota_continua else "concessao_expirada_antes_do_motor"
                        cancelar.set()
                        break
                    if rota_continua and not self._risco_motor and time.monotonic() >= proxima_renovacao:
                        renovacao += 1
                        campos_lease = f"{sessao_operacao} {self._seq_motor}"
                        fim = []
                        def capturar_fim(linha):
                            prefixo = f"RSTOP 1 {campos_lease} "
                            if linha.startswith(prefixo):
                                fim.append(linha[len(prefixo):][:40])
                                return True
                            return False
                        with self._lock:
                            if cancelar.is_set() or not validar_inicio() or sessao_operacao != self._sessao:
                                motivo = "rota_continua_encerrada"
                                break
                            self._escrever(f"RKEEP 1 {campos_lease} {renovacao}")
                            renovou = self._esperar(f"RACK 1 {campos_lease} {renovacao}", .35,
                                opcional=True, capturar=capturar_fim,
                                cancelar=lambda: cancelar.is_set() or not validar_inicio())
                        if fim:
                            motivo = "rota_fim:" + fim[0]
                            break
                        if not renovou:
                            motivo = "rota_continua_encerrada" if not validar_inicio() else "sem_confirmacao_renovacao_rota"
                            break
                        proxima_renovacao = time.monotonic() + .4
                    if (self._sensores_suportados''')
rep('pc','''                    elif time.monotonic() >= prazo_movimento:
                        break
                    cancelar.wait(.02 if self._risco_motor else min(.05, max(0, prazo_movimento - time.monotonic())))''','''                    elif not rota_continua and time.monotonic() >= prazo_movimento:
                        break
                    cancelar.wait(.02 if self._risco_motor else .05 if rota_continua else min(.05, max(0, prazo_movimento - time.monotonic())))''')
rep('pc','''        if angulo_graus is not None:
            resultado = dict(self._giro_resultado)''','''        if rota_continua:
            receipt["rota_continua"] = True
            receipt["renovacoes_confirmadas"] = max(0, locals().get("renovacao", 0) - int(bool(motivo)))
            receipt["duracao_sessao_observada_ms"] = int(max(0, time.monotonic()-locals().get("inicio_confirmado", time.monotonic()))*1000)
        if angulo_graus is not None:
            resultado = dict(self._giro_resultado)''')
# Continuous behavior uses the already authorized exploration session, not a
# new unrestricted grant from the LLM. Finite gestures keep their old gates.
rep('plan','''        restante = TRACAO_CICLO_EXPLORACAO_MS - tracao_no_ciclo_ms
        if restante < 50:''','''        frente_atual = (diagnostico.get("sensores", {}).get("leituras", {}).get("frente") or {})
        if (motor.get("rota_continua") is True and motor.get("rota_viva_suportada") is True
                and motor.get("pwm_minimo", 255) <= 190 and motor.get("pwm_maximo", 0) >= 200
                and frente_atual.get("estado") == "VALIDA"
                and type(frente_atual.get("mm")) is int and frente_atual["mm"] >= 220):
            e,d = CURVAS_SONDAGEM_PWM[self._passeios % len(CURVAS_SONDAGEM_PWM)]
            return GestoCorporal("passeio_rota_continua", 40, ((190+e,190+d,5000),)), ""
        restante = TRACAO_CICLO_EXPLORACAO_MS - tracao_no_ciclo_ms
        if restante < 50:''')
rep('plan','ritmo.update(exploracao_chao=True,','ritmo.update(exploracao_chao=True,\n                         exploracao_continua=bool(passeio_chao and passeio_chao.nome == "passeio_rota_continua"),')
rep('dec','and carga + proximo <= ORCAMENTO_EXPLORACAO_60S_MS):','and (ritmo.get("exploracao_continua") is True or carga + proximo <= ORCAMENTO_EXPLORACAO_60S_MS)):')
rep('plan','if exploracao_chao and gesto.nome in {"passeio_sondagem_frontal", "passeio_rota_viva"}','if exploracao_chao and gesto.nome in {"passeio_sondagem_frontal", "passeio_rota_viva", "passeio_rota_continua"}')
rep('plan','''        passeio_longo = gesto.nome not in {"passeio_sondagem_frontal", "passeio_rota_viva"}''','''        rota_continua = exploracao_chao and gesto.nome == "passeio_rota_continua"
        passeio_longo = gesto.nome not in {"passeio_sondagem_frontal", "passeio_rota_viva", "passeio_rota_continua"}
        def vigente_continuo() -> bool:
            d = self.corpo.transporte.diagnostico()
            with self._lock:
                atual = self._concessao
                permitido = bool(atual and atual["id"] == meta["concessao_id"]
                    and atual.get("passeio") is True and atual.get("perfil") == PERFIL_EXPLORACAO_CHAO
                    and not self._ordens_manuais and not self._revogada.is_set()
                    and atual["sessao"] == d.get("sessao")
                    and self._intencao.get("id") == identidade
                    and self._canal_permitido(d) and d.get("aplicacao_confirmada") is True
                    and d.get("motor", {}).get("disponivel") is True
                    and d.get("motor", {}).get("rota_continua") is True)
            return permitido and not self._atencao_prioritaria() and not projetar_execucao_operacional(self._atividade())''')
rep('plan','''            def validar() -> bool:
                return self._vigente(meta) and causa_vigente()''','''            em_execucao_continua = False
            def validar() -> bool:
                return (vigente_continuo() if em_execucao_continua else self._vigente(meta)) and causa_vigente()''')
rep('plan','''                if gesto.nome == "passeio_rota_viva":
                    kwargs_movimento["rota_viva"] = True''','''                if gesto.nome in {"passeio_rota_viva", "passeio_rota_continua"}:
                    kwargs_movimento["rota_viva"] = True
                if rota_continua:
                    if not self._vigente(meta) or not vigente_continuo() or not causa_vigente():
                        interrompido_por_causa = True
                        return {"ok": False, "motivo": "rota_continua_encerrada"}
                    em_execucao_continua = True
                    kwargs_movimento["rota_continua"] = True''')
rep('plan','''        elif not retorno.get("ok"):
            causa_substituida = interrompido_por_causa and self._vigente(meta)''','''        elif (rota_continua and not retorno.get("ok") and receipts_mente
                and receipts_mente[-1].get("parada_confirmada") is True
                and retorno.get("motivo") in {"rota_continua_encerrada", "rota_fim:ROTA_SEM_RETORNO",
                                              "rota_fim:ROTA_SENSOR", "rota_fim:ROTA_GUARDA"}):
            retorno = {**retorno, "cancelado": True, "status": "cancelado"}
            with self._lock:
                if self._concessao and self._concessao["id"] == c["id"]:
                    self._concessao["tracao_no_ciclo_ms"] = 0
                    self._concessao["proximo_passeio"] = self.monotonic() + .3
                    self._motivo = str(retorno.get("motivo"))
        elif not retorno.get("ok"):
            causa_substituida = interrompido_por_causa and self._vigente(meta)''')
backup=root/'artifacts/rosto_oled'/('antes_rota_continua_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
backup.mkdir(parents=True)
for k,p in files.items(): shutil.copy2(p,backup/p.name)
build=root/'artifacts/rosto_oled/rota_viva_v3/build'
for name in ('rosto_laylay.ino.bin','rosto_laylay.ino.partitions.bin','rosto_laylay.ino.bootloader.bin','build.options.json'):
 shutil.copy2(build/name,backup/name)
for k,p in files.items(): p.write_text(s[k],encoding='utf-8')
print('BACKUP:',backup)
