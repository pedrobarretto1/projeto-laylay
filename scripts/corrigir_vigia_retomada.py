from pathlib import Path
from datetime import datetime
import shutil
p=Path("mente_laylay/autonomia/companhia_corporal.py")
s=p.read_text(encoding="utf-8")
def rep(a,b):
    global s
    assert s.count(a)==1,(a[:100],s.count(a))
    s=s.replace(a,b,1)
rep('''            # A vigia precisa estar autorizada justamente quando ha parede.''','''            # DIST+GUARD via TCP podem consumir mais de 300ms no host.
            # A placa continua verificando suas amostras locais a cada loop.
            # So para VIGIA, nunca MOTOR, usar o estado ESP de uma consulta
            # ainda recente. Nao transformar ausencia/erro em parede.
            def leitura_vigia(leitura, *, inferior=False):
                if inferior and leitura.get("estado")=="DESATIVADA":
                    return leitura
                idade=leitura.get("idade_ms")
                idade_esp=leitura.get("idade_esp_ms")
                if (leitura.get("estado")=="EXPIRADA" and type(idade) is int
                    and 300<idade<=500 and type(idade_esp) is int
                    and 0<=idade_esp<=(75 if inferior else 150)
                    and leitura.get("estado_esp")=="VALIDA"):
                    return {**leitura,"estado":"VALIDA","mm":leitura.get("mm_esp"),"idade_ms":idade_esp}
                return leitura
            f=leitura_vigia(f)
            b=leitura_vigia(b,inferior=True)
            # A vigia precisa estar autorizada justamente quando ha parede.''')
rep('''            pausa = self.monotonic() < c.get("pausa_intencional_ate",0) or precisa_quietude(retrato_incorporado(mental))''','''            pausa = self.monotonic() < c.get("pausa_intencional_ate",0) or precisa_quietude(retrato_incorporado(mental))
            # Uma colisao durante o passeio merece uma breve oportunidade
            # de concluir a busca, mesmo se a frustracao mandar descansar.
            # Nao concede caminhada, nem reinicia o contador do firmware.
            recuperacao = (self.monotonic()<c.get("recuperar_parede_ate",0)
                and p.get("fase") in {"ESPERA_BUSCA","CANCELADA"}
                and parede_observada)''')
rep('''                and (not pausa or p.get("reflexo_ativo") is True or p.get("fase")=="FRUSTRADA")''','''                and (not pausa or recuperacao or p.get("reflexo_ativo") is True or p.get("fase")=="FRUSTRADA")''')
rep('''                        self._concessao["proximo_passeio"] = self.monotonic() + (0 if exploracao_chao else 8)''','''                        self._concessao["proximo_passeio"] = self.monotonic() + (0 if exploracao_chao else 8)
                        if exploracao_chao and retorno.get("risco_detectado")=="OBSTACULO":
                            self._concessao["recuperar_parede_ate"]=self.monotonic()+8''')
rep('''            self.corpo.transporte.parar_corpo()
            if falha and callable(self.corpo.observar_resultado_cb):''','''            # O executor de movimento ja emitiu STOP e confirmou SACK.
            # Repetir STOP aqui cancela uma busca SENTRY que acabou de rearmar.
            # Sem receipt correlacionado ou em falha tecnica, manter o corte.
            parada_confirmada=bool(receipts_mente and receipts_mente[-1].get("parada_confirmada") is True)
            if not (protecao_interrompeu and parada_confirmada):
                self.corpo.transporte.parar_corpo()
            if falha and callable(self.corpo.observar_resultado_cb):''')
compile(s,str(p),"exec")
b=Path("artifacts/rosto_oled")/("antes_retomada_vigia_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
b.mkdir(parents=True)
shutil.copy2(p,b/p.name)
p.write_text(s,encoding="utf-8")
print("BACKUP:",b)
