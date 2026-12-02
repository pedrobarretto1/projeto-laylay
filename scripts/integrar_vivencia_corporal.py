from pathlib import Path
from datetime import datetime
import shutil
root=Path(__file__).resolve().parents[1]
files={'experiencia':root/'mente_laylay/memoria_mental/experiencia_corporal_runtime.py',
       'corpo':root/'mente_laylay/especialistas/corpo_motor_runtime.py',
       'modelo':root/'mente_laylay/cognicao/modelo_corporal.py'}
s={k:p.read_text(encoding='utf-8') for k,p in files.items()}
def rep(k,a,b):
 assert s[k].count(a)==1,(k,a[:100],s[k].count(a))
 s[k]=s[k].replace(a,b,1)
rep('experiencia','from mente_laylay.cognicao.contratos_turno import SnapshotComandoIA',
'''from mente_laylay.cognicao.contratos_turno import SnapshotComandoIA
from mente_laylay.emocoes.incorporacao_corporal import registrar_afeto_corporal''')
rep('experiencia','''                 clock: Callable[[], float] = time.time) -> None:''','''                 clock: Callable[[], float] = time.time,
                 prioridade_interacao_getter: Callable[[], bool] | None = None) -> None:''')
rep('experiencia','''        self.aprendizado: Any = None''','''        self.prioridade_interacao_getter = prioridade_interacao_getter or (lambda: False)
        self.aprendizado: Any = None''')
rep('experiencia','''    def observar_sensores(self, diagnostico: Mapping[str, Any], *, perfil: str) -> dict[str, Any]:''','''    def _integrar_afeto(self, e: Mapping[str, Any], diagnostico: Mapping[str, Any]) -> None:
        # Afeto passa pela mesma transacao da mente e nunca pela porta motora.
        try:
            registrar_afeto_corporal(self.estado, e, diagnostico, agora=self.clock(),
                prioridade=bool(self.prioridade_interacao_getter()))
        except Exception as erro:
            self._falha("falha_integracao_afeto_corporal", erro)

    def observar_sensores(self, diagnostico: Mapping[str, Any], *, perfil: str) -> dict[str, Any]:''')
rep('experiencia','''                "origem_intencao":"reflexo_firmware", "nome":"protecao_sensorial", "familia":"protecao_sensorial",''','''                "origem_intencao":"reflexo_firmware", "nome":"protecao_sensorial", "familia":"protecao_sensorial",
                "transporte_observado":diagnostico.get("transporte",""),''')
rep('experiencia','''            if novo_relato:
                self.notificacao_observada.set()
            if novo_marco and self.aprendizado is not None:''','''            if novo_marco and fase in {"FRUSTRADA","CONCLUIDA"}:
                self._integrar_afeto(e, diagnostico)
            if novo_relato:
                self.notificacao_observada.set()
            if novo_marco and self.aprendizado is not None:''')
rep('experiencia','''                 "origem": "executor_corpo", "evidencia": "imu_esp_recente", "autoriza_execucao": False,''','''                 "origem": "executor_corpo", "evidencia": "imu_esp_recente", "autoriza_execucao": False,
                 "transporte_observado":diagnostico.get("transporte",""),''')
rep('experiencia','''            from mente_laylay.especialistas.percepcao_inercial import DESCRICOES_POSTURAS_IMU
            if fase in DESCRICOES_POSTURAS_IMU''','''            self._integrar_afeto(e, diagnostico)
            from mente_laylay.especialistas.percepcao_inercial import DESCRICOES_POSTURAS_IMU
            if fase in DESCRICOES_POSTURAS_IMU''')
rep('corpo','''            diagnostico_getter=lambda: self.transporte.diagnostico(), relatar_falha=registrar_falha_cb)''','''            diagnostico_getter=lambda: self.transporte.diagnostico(), relatar_falha=registrar_falha_cb,
            prioridade_interacao_getter=prioridade_interacao_getter)''')
rep('corpo','''        from mente_laylay.especialistas.rosto_oled_runtime import projetar_rosto, EMOCOES_ROSTO''','''        from mente_laylay.especialistas.rosto_oled_runtime import projetar_rosto, EMOCOES_ROSTO
        from mente_laylay.emocoes.incorporacao_corporal import vivencia_incorporada''')
rep('corpo','''                "evadindo_risco" if protecao.get("reflexo_ativo") else
                "risco_detectado"''','''                "descanso_busca_esgotada" if protecao.get("fase")=="FRUSTRADA" else
                "evadindo_risco" if protecao.get("reflexo_ativo") else
                "risco_detectado"''')
rep('corpo','''            "experiencia": experiencia,
            "intencao_em_curso": intencao_atual,''','''            "experiencia": experiencia,
            "vivencia_incorporada": vivencia_incorporada(mental_atual, diag),
            "intencao_em_curso": intencao_atual,''')
rep('modelo','''    # A correlação muda a cada turno; mantê-la ao fim preserva o prefixo dos''','''    vivencia = modelo.get("vivencia_incorporada")
    if isinstance(vivencia, Mapping) and vivencia.get("autoriza_execucao") is False and vivencia.get("experiencias_recentes"):
        fatos["vivencia_incorporada"] = vivencia
    # A correlação muda a cada turno; mantê-la ao fim preserva o prefixo dos''')
rep('modelo','''    if _corpo_desconectado_sem_observacoes(fatos):''','''    if fatos.get("vivencia_incorporada"):
        retrato += ("Use minhas vivências recentes como experiências da própria Laylay, não de outro aparelho. "
            "Se pertinentes à conversa, conecte-as naturalmente à personalidade e emoção; "
            "não mencione a toda hora, não atribua intenção ou culpa ao usuário sem evidência. "
            "O passado não descreve necessariamente o presente. ")
    if _corpo_desconectado_sem_observacoes(fatos):''')
backup=root/'artifacts/rosto_oled'/('antes_incorporacao_corporal_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
backup.mkdir(parents=True)
for p in files.values(): shutil.copy2(p, backup/p.name)
for k,p in files.items(): p.write_text(s[k],encoding='utf-8')
print('BACKUP:',backup)
