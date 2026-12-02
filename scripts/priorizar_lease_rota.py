from pathlib import Path
import shutil,datetime
root=Path(__file__).resolve().parents[1]
p=root/'mente_laylay/especialistas/rosto_oled_runtime.py'
s=p.read_text(encoding='utf-8')
def rep(a,b):
 global s
 assert s.count(a)==1,(a[:100],s.count(a))
 s=s.replace(a,b,1)
rep('        self._motor_cancelar: threading.Event | None = None','''        self._motor_cancelar: threading.Event | None = None
        # O executor da marcha possui o canal durante o lease. O supervisor
        # nao disputa o lock com lotes longos de efeitos/consultas.
        self._rota_loop_ativo = False''')
rep('''    def sincronizar(self) -> bool:
        """Uma amostra atual e um receipt correlacionado; nenhuma fila histórica."""''','''    def _face_essencial_rota(self) -> None:
        # FACE mantem a sessao, mas nao renova autorizacao de tracao.
        rosto = projetar_rosto(self.estado_getter())
        self._seq += 1
        campos = f"{self._sessao} {self._seq} {rosto[0]} {rosto[1]} {rosto[2]}"
        self._escrever(f"FACE 1 {campos} 3500")
        self._esperar(f"ACK 1 {campos}", .7)
        self._confirmado = rosto
        self._ultimo_ack = self.monotonic()
        self._erro = ""

    def sincronizar(self) -> bool:
        """Uma amostra atual e um receipt correlacionado; nenhuma fila histórica."""''')
rep('''        with self._lock:
            try:
                if self._serial is None:
                    if self._wifi_alternativo_path is not None:''','''        with self._lock:
            if self._rota_loop_ativo:
                # O owner da rota envia FACE/sensores/IMU/SENTRY em rodizio.
                # Nao acumular um lote de I/O atras de RKEEP.
                return self._serial is not None and not self._erro
            try:
                if self._serial is None:
                    if self._wifi_alternativo_path is not None:''')
rep('''                    motivo = ("" if pwm else "concessao_expirada_antes_do_motor"
                              if validar_inicio is not None and not validar_inicio() else "sem_confirmacao_pwm")''','''                    motivo = ("" if pwm else "concessao_expirada_antes_do_motor"
                              if validar_inicio is not None and not validar_inicio() else "sem_confirmacao_pwm")
                    self._rota_loop_ativo = bool(rota_continua and (pwm or self._risco_motor))''')
rep('''                renovacao = 0
                # O reflexo''','''                renovacao = 0
                renovacoes_ok = 0
                ultima_renovacao = inicio_confirmado
                maior_intervalo_lease = 0.0
                proxima_imu = inicio_confirmado
                proxima_vigia = inicio_confirmado + .15
                # O reflexo''')
rep('''                        proxima_renovacao = time.monotonic() + .4
                    if (self._sensores_suportados''','''                        if renovou and not fim and not self._risco_motor:
                            agora_lease = time.monotonic()
                            maior_intervalo_lease = max(maior_intervalo_lease, agora_lease-ultima_renovacao)
                            ultima_renovacao = agora_lease
                            renovacoes_ok += 1
                        proxima_renovacao = time.monotonic() + .25
                    if rota_continua:
                        # Um unico trabalho por iteracao. Entre trabalhos o
                        # lease tem prioridade; nenhum efeito ornamental
                        # ou consulta de saude pode atrasar a tracao.
                        agora_io = time.monotonic()
                        with self._lock:
                            if cancelar.is_set() or not vigencia() or sessao_operacao != self._sessao:
                                motivo = "rota_continua_encerrada"
                                break
                            if agora_io >= proxima_face:
                                self._face_essencial_rota()
                                proxima_face = time.monotonic() + .65
                            elif self._sensores_suportados and (agora_io >= proxima_consulta or self._risco_motor and prazo_reflexo is None):
                                self._consultar_sensores()
                                proxima_consulta = time.monotonic() + (.08 if self._risco_motor else .20)
                            elif self._imu_suportada and agora_io >= proxima_imu:
                                self._consultar_imu()
                                proxima_imu = time.monotonic() + .18
                            elif self._vigia_suportada and agora_io >= proxima_vigia:
                                self._sincronizar_vigia()
                                proxima_vigia = time.monotonic() + .35
                    elif (self._sensores_suportados''')
# When local hazard occurs, require one fresh GUARD before making the completion decision.
rep('''                        if prazo_reflexo is None:
                            prazo_reflexo = time.monotonic() + 3.3''','''                        if prazo_reflexo is None:
                            prazo_reflexo = time.monotonic() + 3.3
                            if rota_continua and self._sensores_suportados:
                                with self._lock:
                                    self._consultar_sensores()
                                proxima_consulta = time.monotonic() + .08''')
rep('''                self._motor_cancelar = None
                self._motor_em_pulso = False''','''                self._rota_loop_ativo = False
                self._motor_cancelar = None
                self._motor_em_pulso = False''')
rep('''            receipt["renovacoes_confirmadas"] = max(0, locals().get("renovacao", 0) - int(bool(motivo)))''','''            receipt["renovacoes_confirmadas"] = locals().get("renovacoes_ok", 0)
            receipt["maior_intervalo_lease_ms"] = round(locals().get("maior_intervalo_lease", 0.0)*1000)''')
rep('''                    "renovacoes": receipt["renovacoes_confirmadas"], "parada": parada,''','''                    "renovacoes": receipt["renovacoes_confirmadas"], "parada": parada,
                    "maior_intervalo_lease_ms": receipt["maior_intervalo_lease_ms"],''')
rep('''            while not deve_parar():
                ok = self.sincronizar()''','''            while not deve_parar():
                if self._rota_loop_ativo:
                    # Publica a telemetria do owner sem transmitir comandos.
                    self._publicar()
                    if aguardar_fn(.25):
                        break
                    continue
                ok = self.sincronizar()''')
backup=root/'artifacts/rosto_oled'/('antes_prioridade_lease_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
backup.mkdir(parents=True)
shutil.copy2(p,backup/p.name)
p.write_text(s,encoding='utf-8')
print('Backup:',backup)
