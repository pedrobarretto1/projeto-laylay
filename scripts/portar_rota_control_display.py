"""Porta o encadeamento locomotor do control_display V7.3, sem substituir o firmware."""
from pathlib import Path
import shutil, tempfile
root=Path(__file__).resolve().parents[1]
paths={
 "fw":root/"firmware/rosto_laylay/rosto_laylay.ino",
 "pc":root/"mente_laylay/especialistas/rosto_oled_runtime.py",
 "plan":root/"mente_laylay/autonomia/companhia_corporal.py",
}
s={k:p.read_text(encoding="utf-8") for k,p in paths.items()}
def rep(k,old,new):
 assert s[k].count(old)==1,(k,old[:90],s[k].count(old))
 s[k]=s[k].replace(old,new,1)
rep("fw","bool ackMotorEmitido = false;","""bool ackMotorEmitido = false;
// Rota viva: um único movimento finito, sem desligar a ponte entre curvas.
constexpr uint32_t ROTA_VIVA_MAX_MS = 1400;
bool rotaVivaDisponivel();
bool rotaVivaFrenteVigente(uint32_t agora);
void pwmRotaViva(uint32_t idade, int &e, int &d) {
  if (!ackMotorEmitido || idade < duracaoMotor / 4) return;
  const int base = min(pwmEsquerdo, pwmDireito);
  const int topo = min(200, base + 20);
  const int lado = pwmEsquerdo > pwmDireito ? 1 :
      pwmEsquerdo < pwmDireito ? -1 : (sequenciaMotor % 2 ? 1 : -1);
  // Serpente, arco e improviso, inspirados nas rotas do control_display.
  const uint32_t fase = (idade * 4u) / duracaoMotor;
  int sentido = 0;
  switch (sequenciaMotor % 3) {
    case 0: sentido = fase == 1 ? lado : fase == 3 ? -lado : 0; break;
    case 1: sentido = fase == 1 || fase == 2 ? lado : 0; break;
    default: sentido = fase == 1 ? -lado : fase == 2 ? lado : 0; break;
  }
  e = sentido > 0 ? topo : base;
  d = sentido < 0 ? topo : base;
}""")
rep("fw","    int e = lroundf(pwmEsquerdo * fator), d = lroundf(pwmDireito * fator);","""    int e = lroundf(pwmEsquerdo * fator), d = lroundf(pwmDireito * fator);
    if (versaoMotor == 4) {
      if (!rotaVivaFrenteVigente(agora)) { pararMotorMotivo("ROTA_SENSOR"); return; }
      pwmRotaViva(agora - inicioMotor, e, d);
    }""")
rep("fw",'&& (!LAYLAY_TESTE_PARTIDA_ESCALONADA || strcmp(campos[1], "3")))','&& (!LAYLAY_TESTE_PARTIDA_ESCALONADA || strcmp(campos[1], "3"))\n          && strcmp(campos[1], "4"))')
rep("fw",'  if (parada) { cancelarProtecaoCorporal(); pararMotorMotivo("MOTOR_ZERO"); }','''  if (!strcmp(campos[1], "4") && !parada &&
      (!rotaVivaDisponivel() || esquerdo < 170 || direito < 170 ||
       esquerdo > 200 || direito > 200 || tempo < 350 || tempo > ROTA_VIVA_MAX_MS ||
       !rotaVivaFrenteVigente(millis()))) {
    responderLinha("ERROR 1 ROTA_INVALIDA"); return;
  }
  if (parada) { cancelarProtecaoCorporal(); pararMotorMotivo("MOTOR_ZERO"); }''')
rep("fw",'#include "transporte_ble.h"','''#include "transporte_ble.h"
bool rotaVivaDisponivel() {
  return LAYLAY_PROTECAO_CORPORAL && LAYLAY_IMU && motoresProntos &&
         LAYLAY_LIMITE_MOTOR_TESTE_MS >= ROTA_VIVA_MAX_MS &&
         LAYLAY_PWM_MINIMO_MOTOR <= 200 && LAYLAY_PWM_MAXIMO_MOTOR >= 200;
}
bool rotaVivaFrenteVigente(uint32_t agora) {
#if LAYLAY_PROTECAO_CORPORAL
  const char *f = estadoDistancia(distancias[0], agora);
  if (strcmp(riscoProtecao(agora), "NENHUM") ||
      uint32_t(agora - distancias[0].medidaEm) > 150) return false;
  return !strcmp(f, "VALIDA") ||
         (!strcmp(f, "INVALIDA") &&
          (distancias[0].status == 2 || distancias[0].status == 4));
#else
  (void)agora; return false;
#endif
}''')
rep("fw",'  if (!strncmp(entrada, "RCAPS", 5)) {','''  if (!strncmp(entrada, "ROCAPS", 6)) {
    processarCapacidade(entrada, "ROCAPS", rotaVivaDisponivel() ? "ROTA1" : "ROTA0"); return;
  }
  if (!strncmp(entrada, "RCAPS", 5)) {''')
# Capability must default false on old firmware/reconnect.
assert s["pc"].count("self._rampa_suportada = False")==2
s["pc"]=s["pc"].replace("self._rampa_suportada = False","self._rampa_suportada = False\n        self._rota_viva_suportada = False")
rep("pc",'"rampa_suportada": self._rampa_suportada,','"rampa_suportada": self._rampa_suportada,\n                    "rota_viva_suportada": self._rota_viva_suportada,')
rep("pc",'                    self._escrever(f"DCAPS 1 {self._sessao}")','''                    self._escrever(f"ROCAPS 1 {self._sessao}")
                    self._rota_viva_suportada = self._esperar(f"ROCAPS 1 {self._sessao} ROTA1", .3, opcional=True)
                    self._escrever(f"DCAPS 1 {self._sessao}")''')
rep("pc","*, validar_inicio: Callable[[], bool] | None = None, suave: bool = False,\n                    angulo_graus: int | None = None)","*, validar_inicio: Callable[[], bool] | None = None, suave: bool = False,\n                    angulo_graus: int | None = None, rota_viva: bool = False)")
rep("pc","        if (type(suave) is not bool or any(type(v) is not int",'''        if (type(rota_viva) is not bool or
                (rota_viva and (suave or angulo_graus is not None or
                    any(type(v) is not int for v in (pwm_esquerdo, pwm_direito, duracao_ms)) or
                    not (170 <= pwm_esquerdo <= 200 and 170 <= pwm_direito <= 200
                         and 350 <= duracao_ms <= 1400)))):
            return self._receipt_motor(ok=False, motivo="rota_viva_invalida")
        if (type(suave) is not bool or any(type(v) is not int''')
rep("pc",'                elif suave and not self._rampa_suportada:', '''                elif rota_viva and (not self._rota_viva_suportada or
                        not (170 <= pwm_esquerdo <= 200 and 170 <= pwm_direito <= 200)):
                    motivo = "firmware_sem_rota_viva_ou_pwm_incompativel"
                elif suave and not self._rampa_suportada:''')
rep("pc","                    versao = 2 if suave else 1","                    versao = 4 if rota_viva else 2 if suave else 1")
rep("plan","        if self._bloqueio_leituras_exploracao(diagnostico, para_iniciar=True, passeio_longo=True):","""        motor = diagnostico.get("motor") or {}
        restante = TRACAO_CICLO_EXPLORACAO_MS - tracao_no_ciclo_ms
        if (motor.get("rota_viva_suportada") is True and restante >= 350
                and motor.get("pwm_minimo", 255) <= 190
                and motor.get("pwm_maximo", 0) >= 200):
            # Uma rota local percorre vários trechos sem desligar o driver.
            e, d = CURVAS_SONDAGEM_PWM[self._passeios % len(CURVAS_SONDAGEM_PWM)]
            return GestoCorporal("passeio_rota_viva", 40,
                ((190 + e, 190 + d, min(1400, restante)),)), ""
        if self._bloqueio_leituras_exploracao(diagnostico, para_iniciar=True, passeio_longo=True):""")
rep("plan",'if exploracao_chao and gesto.nome == "passeio_sondagem_frontal"','if exploracao_chao and gesto.nome in {"passeio_sondagem_frontal", "passeio_rota_viva"}')
rep("plan",'passeio_longo = gesto.nome != "passeio_sondagem_frontal"','passeio_longo = gesto.nome not in {"passeio_sondagem_frontal", "passeio_rota_viva"}')
rep("plan",'                if gesto.angulo_graus is not None:\n                    kwargs_movimento["angulo_graus"] = gesto.angulo_graus','''                if gesto.nome == "passeio_rota_viva":
                    kwargs_movimento["rota_viva"] = True
                if gesto.angulo_graus is not None:
                    kwargs_movimento["angulo_graus"] = gesto.angulo_graus''')
# The read/modify/backup step is all validated before the first write.
backup=Path(tempfile.mkdtemp(prefix="laylay-rota-original-"))
for k,p in paths.items():
 shutil.copy2(p,backup/p.name)
for k,p in paths.items():
 p.write_text(s[k],encoding="utf-8")
print("Alterados firmware e Python. Backup:",backup)
