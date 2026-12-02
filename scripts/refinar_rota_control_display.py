from pathlib import Path
import shutil,tempfile
root=Path(__file__).resolve().parents[1]
files={k:root/v for k,v in {
'fw':'firmware/rosto_laylay/rosto_laylay.ino',
'pc':'mente_laylay/especialistas/rosto_oled_runtime.py',
'plan':'mente_laylay/autonomia/companhia_corporal.py'}.items()}
s={k:p.read_text(encoding='utf-8') for k,p in files.items()}
def rep(k,a,b):
 assert s[k].count(a)==1,(k,a[:100],s[k].count(a))
 s[k]=s[k].replace(a,b,1)
rep('fw','constexpr uint32_t ROTA_VIVA_MAX_MS = 1400;', '''constexpr uint32_t ROTA_VIVA_MAX_MS = 3200;
constexpr uint32_t ROTA_VIVA_SEM_RETORNO_MS = 1400;
uint32_t rotaSemRetornoDesde = 0;
bool rotaSemRetorno = false;
bool rotaFrenteMedida(uint32_t agora);
// Perfil explicito do control_display: direita 1/2, esquerda 3/4.
// Direita positiva no GPIO2, esquerda positiva no GPIO3.
// O perfil antigo permanece disponivel para outras montagens.
#ifndef LAYLAY_MAPA_CONTROL_DISPLAY
#define LAYLAY_MAPA_CONTROL_DISPLAY 0
#endif''')
rep('fw','  int duties[4] = {max(0, eFio), max(0, -eFio), max(0, dFio), max(0, -dFio)};', '''#if LAYLAY_MAPA_CONTROL_DISPLAY
  int duties[4] = {max(0, -dFio), max(0, dFio), max(0, eFio), max(0, -eFio)};
#else
  int duties[4] = {max(0, eFio), max(0, -eFio), max(0, dFio), max(0, -dFio)};
#endif''')
rep('fw','      pwmRotaViva(agora - inicioMotor, e, d);', '''      if (rotaFrenteMedida(agora)) {
        rotaSemRetorno = false;
      } else {
        if (!rotaSemRetorno) { rotaSemRetorno = true; rotaSemRetornoDesde = agora; }
        if (uint32_t(agora - rotaSemRetornoDesde) >= ROTA_VIVA_SEM_RETORNO_MS) {
          pararMotorMotivo("ROTA_SEM_RETORNO"); return;
        }
      }
      pwmRotaViva(agora - inicioMotor, e, d);''')
rep('fw','       !rotaVivaFrenteVigente(millis()))) {','''       !rotaVivaFrenteVigente(millis()) ||
       (tempo > ROTA_VIVA_SEM_RETORNO_MS && !rotaFrenteMedida(millis())))) {''')
rep('fw',"  versaoMotor = campos[1][0] - '0'; ackMotorEmitido = false;",'''  versaoMotor = campos[1][0] - '0'; ackMotorEmitido = false;
  rotaSemRetorno = false;''')
rep('fw','bool rotaVivaFrenteVigente(uint32_t agora) {','''bool rotaFrenteMedida(uint32_t agora) {
#if LAYLAY_PROTECAO_CORPORAL
  return !strcmp(estadoDistancia(distancias[0], agora), "VALIDA") &&
         distancias[0].mm > LIMITE_OBSTACULO_MM &&
         uint32_t(agora - distancias[0].medidaEm) <= 150;
#else
  (void)agora; return false;
#endif
}
bool rotaVivaFrenteVigente(uint32_t agora) {''')
rep('fw','  if (!dormindo) alvoOlhar = misturar(alvoOlhar,olharManuseio(),pesoOlharManuseio());','''  // Observacao movel: o rosto acompanha a direcao efetiva da rota.
  // Nunca sobrepoe medo, protecao, sono ou manuseio.
  if (!dormindo && motorAtivo && versaoMotor == 4 && !reflexoProtecaoAtivo() &&
      !irritacaoLocal && pesoOlharManuseio() < .1f) {
    const int diferencial = tracaAtual.e - tracaAtual.d;
    alvoOlhar = diferencial > 4 ? 5.0f : diferencial < -4 ? -5.0f : olharAlvo * .7f;
  }
  if (!dormindo) alvoOlhar = misturar(alvoOlhar,olharManuseio(),pesoOlharManuseio());''')
rep('pc','and 350 <= duracao_ms <= 1400','and 350 <= duracao_ms <= 3200')
rep('plan','''            return GestoCorporal("passeio_rota_viva", 40,
                ((190 + e, 190 + d, min(1400, restante)),)), ""''','''            frente = (diagnostico.get("sensores", {}).get("leituras", {}).get("frente") or {})
            distancia = frente.get("mm")
            livre = frente.get("estado") == "VALIDA" and type(distancia) is int and distancia >= 220
            duracao = (2400, 2800, 3200)[self._passeios % 3] if livre else 1400
            # Firmware limita a fase sem retorno e verifica o frontal localmente.
            return GestoCorporal("passeio_rota_viva", 40,
                ((190 + e, 190 + d, min(duracao, restante)),)), ""''')
backup=Path(tempfile.mkdtemp(prefix='laylay-rota-v2-'))
for k,p in files.items(): shutil.copy2(p,backup/p.name)
for k,p in files.items(): p.write_text(s[k],encoding='utf-8')
print('Backup e alteracoes:',backup)
