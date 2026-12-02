from pathlib import Path
import datetime, shutil
root=Path(__file__).resolve().parents[1]
files={'pc':root/'mente_laylay/especialistas/rosto_oled_runtime.py','plan':root/'mente_laylay/autonomia/companhia_corporal.py'}
s={k:p.read_text(encoding='utf-8') for k,p in files.items()}
def rep(k,a,b):
 assert s[k].count(a)==1,(k,a[:100],s[k].count(a))
 s[k]=s[k].replace(a,b,1)
rep('plan','''                    and atual["sessao"] == d.get("sessao")
                    and self._intencao.get("id") == identidade
                    and self._canal_permitido(d) and d.get("aplicacao_confirmada") is True
                    and d.get("motor", {}).get("disponivel") is True
                    and d.get("motor", {}).get("rota_continua") is True)''','''                    and atual["sessao"] == d.get("sessao")
                    and self._intencao.get("id") == identidade
                    and self._canal_permitido(d) and d.get("aplicacao_confirmada") is True
                    and d.get("motor", {}).get("disponivel") is True
                    and (not rota_continua or d.get("motor", {}).get("rota_continua") is True))''')
rep('plan','''                     and type(frente_atual.get("mm")) is int and frente_atual["mm"] >= 220''','''                     and type(frente_atual.get("mm")) is int and frente_atual["mm"] > 100''')
rep('plan','''            def validar() -> bool:
                return (vigente_continuo() if em_execucao_continua else self._vigente(meta)) and causa_vigente()''','''            def validar() -> bool:
                # A admissao inicial continua exigindo todos os sensores.
                # A autorizacao durante a marcha nao cancela o reflexo local.
                return (vigente_continuo() if em_execucao_continua else self._vigente(meta)) and causa_vigente()''')
rep('plan','''                if gesto.nome in {"passeio_rota_viva", "passeio_rota_continua"}:
                    kwargs_movimento["rota_viva"] = True''','''                if gesto.nome in {"passeio_rota_viva", "passeio_rota_continua"}:
                    kwargs_movimento["rota_viva"] = True
                    # So autoriza a sessao; o ESP32 decide fisicamente sobre
                    # obstaculo, falha, inclinacao e watchdog a cada loop.
                    kwargs_movimento["validar_continuidade"] = vigente_continuo''')
rep('plan','''        if vigente and self.perfil_corporal == PERFIL_EXPLORACAO_CHAO:
            vigente = bool(c.get("passeio") and self._leituras_para_explorar(self.corpo.transporte.diagnostico()))''','''        if vigente and self.perfil_corporal == PERFIL_EXPLORACAO_CHAO:
            diag = self.corpo.transporte.diagnostico()
            sensores = diag.get("sensores") or {}
            p = sensores.get("protecao") or {}
            f = (sensores.get("leituras") or {}).get("frente") or {}
            b = (sensores.get("leituras") or {}).get("borda") or {}
            imu = diag.get("imu") or {}
            # A vigia precisa estar autorizada justamente quando ha parede.
            # Ela nao autoriza avancar: so o reflexo finito do firmware.
            parede_observada = (sensores.get("recente") is True and p.get("recente") is True
                and p.get("risco") == "OBSTACULO" and f.get("estado") == "VALIDA"
                and type(f.get("mm")) is int and 0 < f["mm"] <= 100
                and type(f.get("idade_ms")) is int and 0 <= f["idade_ms"] <= 300
                and (b.get("estado") == "DESATIVADA" or
                    (b.get("estado") == "VALIDA" and type(b.get("mm")) is int
                     and 0 < b["mm"] <= 120 and type(b.get("idade_ms")) is int
                     and 0 <= b["idade_ms"] <= 300))
                and imu.get("recente") is True and imu.get("manuseio") == "ESTAVEL"
                and imu.get("bloqueio_manuseio") is False)
            vigente = bool(c.get("passeio") and not self._ordens_manuais
                and c.get("sessao") == diag.get("sessao") and self._canal_permitido(diag)
                and diag.get("aplicacao_confirmada") is True
                and (self._leituras_para_explorar(diag) or parede_observada))''')
# Distinct ongoing authorization; all legacy manual calls keep existing semantics.
rep('pc','import os\nimport math','import os\nimport json\nimport math')
rep('pc','angulo_graus: int | None = None, rota_viva: bool = False, rota_continua: bool = False) -> dict[str, Any]:','''angulo_graus: int | None = None, rota_viva: bool = False, rota_continua: bool = False,
                    validar_continuidade: Callable[[], bool] | None = None) -> dict[str, Any]:''')
rep('pc','''        """Um pulso finito. Repetição/reconexão jamais reenviam MOTOR."""
        if type(rota_continua)''','''        """Movimento finito ou lease renovavel; jamais reenvia MOTOR apos falha."""
        if validar_continuidade is not None and (not rota_viva or not callable(validar_continuidade)):
            return self._receipt_motor(ok=False, motivo="autorizacao_continuidade_invalida")
        vigencia = validar_continuidade or validar_inicio
        if type(rota_continua)''')
rep('pc','''                    pwm = self._esperar(esperado, 0.5, opcional=True,
                        cancelar=lambda: cancelar.is_set() or (validar_inicio is not None and not validar_inicio()))''','''                    pwm = self._esperar(esperado, 0.5, opcional=True,
                        cancelar=lambda: cancelar.is_set() or (vigencia is not None and not vigencia()))''')
rep('pc','''                prazo_reflexo = time.monotonic() + 3.3
                proxima_consulta''','''                # O reflexo comeca na colisao, nao no inicio da caminhada.
                prazo_reflexo = None
                proxima_consulta''')
rep('pc','''                    if self._deve_parar() or (validar_inicio is not None and not validar_inicio()):
                        motivo = "rota_continua_encerrada" if rota_continua else "concessao_expirada_antes_do_motor"
                        cancelar.set()
                        break''','''                    if self._deve_parar() or (vigencia is not None and not vigencia()):
                        motivo = "rota_continua_encerrada" if rota_continua else "concessao_expirada_antes_do_motor"
                        cancelar.set()
                        break''')
rep('pc','''                            if cancelar.is_set() or not validar_inicio() or sessao_operacao != self._sessao:''','''                            if cancelar.is_set() or not vigencia() or sessao_operacao != self._sessao:''')
rep('pc','''                                cancelar=lambda: cancelar.is_set() or not validar_inicio())
                        if fim:
                            motivo = "rota_fim:" + fim[0]
                            break
                        if not renovou:
                            motivo = "rota_continua_encerrada" if not validar_inicio() else "sem_confirmacao_renovacao_rota"
                            break
                        proxima_renovacao = time.monotonic() + .4''','''                                cancelar=lambda: cancelar.is_set() or not vigencia())
                            # HAZARD pode chegar junto do RSTOP. GUARD
                            # correlacionado tambem recupera a notificacao.
                            if (fim or not renovou) and not self._risco_motor and self._sensores_suportados:
                                self._consultar_sensores()
                                g = self._protecao
                                if g.get("motor_origem_seq") == self._seq_motor and g.get("reflexo_ativo") is True:
                                    if g.get("risco") == "OBSTACULO" or (fim and fim[0] == "OBSTACULO"):
                                        self._risco_motor = "OBSTACULO"
                        if not self._risco_motor:
                            if fim:
                                motivo = "rota_fim:" + fim[0]
                                break
                            if not renovou:
                                motivo = "rota_continua_encerrada" if not vigencia() else "sem_confirmacao_renovacao_rota"
                                break
                        proxima_renovacao = time.monotonic() + .4''')
rep('pc','''                    if (self._sensores_suportados or self._imu_suportada) and time.monotonic() >= proxima_consulta:''','''                    if (self._sensores_suportados or self._imu_suportada) and (time.monotonic() >= proxima_consulta
                            or self._risco_motor and prazo_reflexo is None):''')
rep('pc','''                    if self._risco_motor:
                        motivo = "interrompido_por_protecao:" + self._risco_motor
                        if not self._protecao.get("reflexo_ativo") or time.monotonic() >= prazo_reflexo:
                            break''','''                    if self._risco_motor:
                        motivo = "interrompido_por_protecao:" + self._risco_motor
                        if prazo_reflexo is None:
                            prazo_reflexo = time.monotonic() + 3.3
                        # Nao renova MOTOR; apenas acompanha o reflexo local.
                        # Uma falha eletrica, manuseio ou STOP continua cortando.
                        if (self._risco_motor not in {"OBSTACULO", "BORDA", "BORDA_SEM_RETORNO"}
                                or not self._protecao.get("reflexo_ativo")
                                or time.monotonic() >= prazo_reflexo):
                            break''')
# Diagnostic bounded to route result, no messages or credentials.
rep('pc','''            receipt["duracao_sessao_observada_ms"] = int(max(0, time.monotonic()-locals().get("inicio_confirmado", time.monotonic()))*1000)''','''            receipt["duracao_sessao_observada_ms"] = int(max(0, time.monotonic()-locals().get("inicio_confirmado", time.monotonic()))*1000)
            try:
                destino = Path(__file__).resolve().parents[2] / "artifacts" / "rosto_oled" / "rota_diagnostico.jsonl"
                destino.parent.mkdir(parents=True, exist_ok=True)
                if destino.exists() and destino.stat().st_size > 65536:
                    destino.replace(destino.with_suffix(".anterior.jsonl"))
                frente = self._sensores.get("frente", {})
                dado = {"hora": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "motivo": motivo, "duracao_ms": receipt["duracao_sessao_observada_ms"],
                    "renovacoes": receipt["renovacoes_confirmadas"], "parada": parada,
                    "risco": self._risco_motor, "fase_protecao": self._protecao.get("fase"),
                    "tentativa_busca": self._protecao.get("tentativa_busca"),
                    "frontal": {k: frente.get(k) for k in ("estado","mm","status","idade_ms")}}
                with destino.open("a", encoding="utf-8") as arq:
                    arq.write(json.dumps(dado, ensure_ascii=True) + "\\n")
            except OSError:
                pass''')
# Let the local wall-search complete, then preserve the prior guard state
# when the completed manoeuvre was stopped normally. Do not auto rearm.
backup=root/'artifacts/rosto_oled'/('antes_correcao_reflexo_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
backup.mkdir(parents=True)
for k,p in files.items():shutil.copy2(p,backup/p.name)
for k,p in files.items():p.write_text(s[k],encoding='utf-8')
print('Backup:',backup)
