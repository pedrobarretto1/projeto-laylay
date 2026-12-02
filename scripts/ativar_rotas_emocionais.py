from pathlib import Path
from datetime import datetime
import shutil
root=Path(__file__).resolve().parents[1]
p=root/"firmware/rosto_laylay/rosto_laylay.ino"
s=p.read_text(encoding="utf-8")
def rep(a,b):
    global s
    assert s.count(a)==1,(a[:100],s.count(a))
    s=s.replace(a,b,1)
rep('#include "rota_curiosa.h"', '''#include "rota_emocional.h"
int rotaEmocaoAtiva=-1;
uint32_t rotaEmocaoDesde=0;
PoseRotaCuriosa rotaPoseAnterior{190,190}, rotaPoseTransicao{190,190};
uint32_t ultimoResmungoRota=0;
bool resmungouRota=false;''')
rep('''    const auto expressiva = poseRotaExpressiva(estilo, espelhar,
        idade % duracaoMotor, duracaoMotor, distancia);
    e = expressiva.e; d = expressiva.d;''','''    const bool mudou=rotaEmocaoAtiva!=emocao;
    if(mudou) {
      rotaPoseTransicao=rotaPoseAnterior;
      rotaEmocaoDesde=idade;
      rotaEmocaoAtiva=emocao;
    }
    const uint32_t idadeEmo=idade-rotaEmocaoDesde;
    const uint32_t fase=emocao==0 ? idade%duracaoMotor :
        emocao==8 ? min(idadeEmo,duracaoMotor-1) : idadeEmo%duracaoMotor;
    const unsigned estiloEmo=emocao==0 ? estilo : (sequenciaMotor+idadeEmo/duracaoMotor)%4;
    auto expressiva=poseRotaEmocional(emocao,nivel,estiloEmo,espelhar,fase,duracaoMotor,distancia);
    // Interpolate positive commands on emotion changes; deliberate full stops
    // are preserved, and the sensor caps apply even during a transition.
    if(idadeEmo<400 && expressiva.e && expressiva.d && rotaPoseTransicao.e && rotaPoseTransicao.d
        && (emocao!=0 || rotaEmocaoDesde>10)) {
      const unsigned f=rampaS(idadeEmo*1000/400);
      expressiva=limitarRotaEmocional({rotaMisturar(rotaPoseTransicao.e,expressiva.e,f),
                                      rotaMisturar(rotaPoseTransicao.d,expressiva.d,f)},distancia);
    }
    rotaPoseAnterior=expressiva;
    e=expressiva.e; d=expressiva.d;''')
rep('''  versaoMotor = campos[1][0] - '0'; ackMotorEmitido = false;
  rotaSemRetorno = false;''','''  versaoMotor = campos[1][0] - '0'; ackMotorEmitido = false;
  rotaEmocaoAtiva=-1; rotaEmocaoDesde=0;
  rotaPoseAnterior=rotaPoseTransicao={esquerdo,direito};
  rotaSemRetorno = false;''')
rep('#include "protecao_corporal.h"', '''#include "protecao_corporal.h"
// Brief original sounds reuse the existing single-owner sound channel.
// No note queues, no motor permission, no vocalization over safety reflex.
void vocalizarRotaEmocional(uint32_t agora) {
  if(!motorAtivo || versaoMotor!=5 || !ackMotorEmitido || !conectado ||
     reflexoProtecaoAtivo() || falando || somExpressivoAtivo || bipInicioAtivo ||
     uint32_t(agora-inicioMotor)<900 || uint32_t(agora-ultimoPacote)>=ttl ||
     prazoMotorVencido(agora) || !rotaVivaFrenteVigente(agora) ||
     (resmungouRota && uint32_t(agora-ultimoResmungoRota)<8000) ||
     (somJaTocou && uint32_t(agora-ultimoInicioSom)<1500)) return;
  int tipo=-1;
  switch(rotaEmocaoAtiva) {
    case 1: tipo=3;break;
    case 2: tipo=4;break;
    case 3: tipo=11;break;
    case 4: tipo=5;break;
    case 5: tipo=7;break;
    case 6: tipo=6;break;
    case 7: tipo=12;break;
    case 8: tipo=0;break;
  }
  if(tipo<0)return;
  tipoSomExpressivo=tipo; indiceNotaSom=0; ++ocorrenciaSomAlerta;
  ultimoInicioSom=inicioNotaSom=ultimoResmungoRota=agora;
  somExpressivoAtivo=somJaTocou=resmungouRota=true;
  aplicarNotaSom();
}''')
rep('''  atualizarMotor(agora);
  atualizarImuCorporal(millis());''','''  atualizarMotor(agora);
  vocalizarRotaEmocional(millis());
  atualizarImuCorporal(millis());''')
old=root/"artifacts/rosto_oled/reintegracao_wifi_20261201/build"
backup=root/"artifacts/rosto_oled"/("antes_rotas_emocionais_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
backup.mkdir(parents=True)
for f in (p, p.parent/"rota_curiosa.h",old/"rosto_laylay.ino.bin",old/"rosto_laylay.ino.partitions.bin",old/"build.options.json"):
    shutil.copy2(f,backup/f.name)
p.write_text(s,encoding="utf-8")
print("BACKUP:",backup)
