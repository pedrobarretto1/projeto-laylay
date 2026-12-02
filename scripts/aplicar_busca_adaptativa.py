from pathlib import Path
import datetime,shutil
root=Path(__file__).resolve().parents[1]
files={'guard':root/'firmware/rosto_laylay/protecao_corporal.h','fw':root/'firmware/rosto_laylay/rosto_laylay.ino'}
s={k:p.read_text(encoding='utf-8') for k,p in files.items()}
def rep(k,a,b):
 assert s[k].count(a)==1,(k,a[:100],s[k].count(a))
 s[k]=s[k].replace(a,b,1)
rep('guard','constexpr uint16_t BUSCA_REAVALIAR_MS=700;','''constexpr uint16_t BUSCA_REAVALIAR_MS=700;
#include "busca_adaptativa.h"
bool lerYawBusca(uint32_t agora,float &yaw);
uint8_t setoresBloqueadosBusca[12]={};
uint32_t memoriaBuscaEm=0;
unsigned rodadasBusca=0;
uint16_t setoresVistosRodada=0;
float yawInicioBusca=0;
EstrategiaBusca estrategiaBusca{42,650,1};
bool yawBuscaValido=false;
void reiniciarMemoriaBusca() {
  for(auto &v:setoresBloqueadosBusca)v=0;
  rodadasBusca=0; memoriaBuscaEm=0; setoresVistosRodada=0; yawBuscaValido=false;
}
void registrarSetorBusca(float yaw,uint32_t agora) {
  const int setor=setorBusca(int(remainderf(yaw,360.f)));
  const uint16_t bit=uint16_t(1u<<setor);
  if (!(setoresVistosRodada&bit)) {
    setoresVistosRodada|=bit;
    if(setoresBloqueadosBusca[setor]<4)++setoresBloqueadosBusca[setor];
  }
  memoriaBuscaEm=agora;
}
void iniciarEstrategiaBusca(uint32_t agora,int ladoAnterior) {
  if(!memoriaBuscaEm || uint32_t(agora-memoriaBuscaEm)>12000)reiniciarMemoriaBusca();
  float yaw=0;
  yawBuscaValido=lerYawBusca(agora,yaw);
  if(!yawBuscaValido) {reiniciarMemoriaBusca();return;}
  yawInicioBusca=yaw;
  setoresVistosRodada=0;
  estrategiaBusca=escolherBusca(rodadasBusca,int(remainderf(yaw,360.f)),ladoAnterior,setoresBloqueadosBusca);
  ++rodadasBusca; memoriaBuscaEm=agora;
}''')
rep('guard','''  if (procurandoParede && (buscaFrontalRepetida || uint32_t(agora-inicioProtecao)>=1250))
    reacaoFrontal=ReacaoFrontal::Impaciente;''','''  if (procurandoParede && (rodadasBusca>=3 || buscaFrontalRepetida || uint32_t(agora-inicioProtecao)>=1250))
    reacaoFrontal=ReacaoFrontal::Impaciente;''')
rep('guard','''          sentidoGiroFrontal=ladoBuscaFrontal; tentativasBuscaProtecao=2;
          frenteAntesGiro=distancias[0].mm;''','''          iniciarEstrategiaBusca(agora,sentidoGiroFrontal);
          sentidoGiroFrontal=estrategiaBusca.lado;
          tentativasBuscaProtecao=uint8_t(min(4u,rodadasBusca));
          frenteAntesGiro=distancias[0].mm;''')
rep('guard','''        sentidoGiroFrontal = ladoBuscaFrontal;
        frenteAntesGiro = !strcmp(f,"VALIDA") ? distancias[0].mm : 0;''','''        iniciarEstrategiaBusca(agora,sentidoGiroFrontal ? sentidoGiroFrontal : -ladoBuscaFrontal);
        sentidoGiroFrontal=estrategiaBusca.lado;
        tentativasBuscaProtecao=uint8_t(min(4u,rodadasBusca));
        frenteAntesGiro = !strcmp(f,"VALIDA") ? distancias[0].mm : 0;''')
rep('guard','''    if (idade>=BUSCA_PRIMEIRAS_AMOSTRAS_MS &&
        distancias[0].medidaEm!=ultimaFrenteProtecao) {''','''    float yaw=0;
    if (!yawBuscaValido || !lerYawBusca(agora,yaw)) {
      reiniciarMemoriaBusca(); terminarProtecao("BLOQUEADA",agora); return true;
    }
    const float progresso=(yaw-yawInicioBusca)*-sentidoGiroFrontal;
    // Imobilidade ou sentido inesperado: nao insiste contra uma pessoa.
    if (progresso < -12.f || (idade>=600 && progresso<3.f)) {
      terminarProtecao("ESPERA_BUSCA",agora); return true;
    }
    if (distancias[0].medidaEm!=ultimaFrenteProtecao &&
        !strcmp(f,"VALIDA") && distancias[0].mm<=LIMITE_LIBERACAO_FRONTAL_MM)
      registrarSetorBusca(yaw,agora);
    if (idade>=BUSCA_PRIMEIRAS_AMOSTRAS_MS &&
        distancias[0].medidaEm!=ultimaFrenteProtecao) {''')
rep('guard','''    } else if (idade>=BUSCA_VARREDURA_MS) {
      terminarProtecao("ESPERA_BUSCA",agora);''','''    } else if (progresso>=estrategiaBusca.graus-3.f || idade>=estrategiaBusca.prazo) {
      terminarProtecao("ESPERA_BUSCA",agora);''')
# No indefinite blocked rotation; add a longer reflection after every six attempts.
rep('guard','''        && uint32_t(agora-inicioFaseProtecao)>=BUSCA_REAVALIAR_MS;''','''        && uint32_t(agora-inicioFaseProtecao)>=(rodadasBusca && rodadasBusca%6==0 ? 1600 : BUSCA_REAVALIAR_MS);''')
rep('guard','''    strcpy(sessaoVigiaProtecao,sessao); sequenciaVigiaProtecao=0;
    novaConcessaoVigiaPendente=true;''','''    strcpy(sessaoVigiaProtecao,sessao); sequenciaVigiaProtecao=0;
    reiniciarMemoriaBusca();
    novaConcessaoVigiaPendente=true;''')
rep('guard','''bool reflexoProtecaoAtivo() { return false; }
bool atualizarProtecaoCorporal''','''void reiniciarMemoriaBusca() {}
bool reflexoProtecaoAtivo() { return false; }
bool atualizarProtecaoCorporal''')
rep('fw','''void cancelarProtecaoCorporal();''','''void cancelarProtecaoCorporal();
void reiniciarMemoriaBusca();''')
rep('fw','''    interromperMotorPorManuseio();
    if (reflexoProtecaoAtivo()) cancelarProtecaoCorporal();''','''    interromperMotorPorManuseio();
    reiniciarMemoriaBusca();
    if (reflexoProtecaoAtivo()) cancelarProtecaoCorporal();''')
rep('fw','''#include "imu_corporal.h"
#include "giro_medido.h"''','''#include "imu_corporal.h"
bool lerYawBusca(uint32_t agora,float &yaw) {
#if LAYLAY_IMU
  if (!imu.recente(agora) || !imu.calibrada || fabsf(imu.gz)>480.f || !isfinite(imu.yaw))return false;
  yaw=imu.yaw; return true;
#else
  (void)agora;(void)yaw;return false;
#endif
}
#include "giro_medido.h"''')
backup=root/'artifacts/rosto_oled'/('antes_busca_adaptativa_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
backup.mkdir(parents=True)
for p in files.values():shutil.copy2(p,backup/p.name)
build=root/'artifacts/rosto_oled/rota_viva_v3/build'
for n in ('rosto_laylay.ino.bin','rosto_laylay.ino.partitions.bin','rosto_laylay.ino.bootloader.bin','build.options.json'):shutil.copy2(build/n,backup/n)
for k,p in files.items():p.write_text(s[k],encoding='utf-8')
print('BACKUP:',backup)
