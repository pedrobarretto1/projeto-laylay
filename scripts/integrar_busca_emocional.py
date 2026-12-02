from pathlib import Path
from datetime import datetime
import shutil
root=Path(__file__).resolve().parents[1]
paths={k:root/v for k,v in {
"h":"firmware/rosto_laylay/protecao_corporal.h",
"p":"mente_laylay/especialistas/percepcao_distancia.py",
"e":"mente_laylay/memoria_mental/experiencia_corporal_runtime.py"}.items()}
s={k:p.read_text(encoding="utf-8") for k,p in paths.items()}
def rep(k,a,b,n=1):
    assert s[k].count(a)==n,(k,a[:120],s[k].count(a))
    s[k]=s[k].replace(a,b)
rep("h",'#include "busca_adaptativa.h"','#include "busca_adaptativa.h"\n#include "busca_emocional.h"')
rep("h","constexpr unsigned MAX_RODADAS_BUSCA=6;",
'''PerfilBuscaEmocional perfilParede=perfilBuscaEmocional(0);
int emocaoParede=0,nivelParede=1;
unsigned limiteRodadasBusca(){return perfilParede.rodadas;}''')
rep("h",'''  if(!memoriaBuscaEm || uint32_t(agora-memoriaBuscaEm)>12000)reiniciarMemoriaBusca();''',
'''  // Expirar a memoria angular nao restaura a paciencia do episodio.
  if(!memoriaBuscaEm || uint32_t(agora-memoriaBuscaEm)>12000) {
    for(auto &v:setoresBloqueadosBusca)v=0;
    setoresVistosRodada=0;
  }''')
rep("h",'''    buscaFrontalRepetida = !strcmp(faseProtecao,"ESPERA_BUSCA") && !strcmp(causaProtecao,"OBSTACULO");''',
'''    buscaFrontalRepetida = !strcmp(causaProtecao,"OBSTACULO")
        && (!strcmp(faseProtecao,"ESPERA_BUSCA") || !strcmp(faseProtecao,"CANCELADA") ||
            !strcmp(faseProtecao,"BLOQUEADA"));
    if(!buscaFrontalRepetida || !rodadasBusca) {
      reiniciarMemoriaBusca();
      emocaoParede=emocao; nivelParede=nivel;
      perfilParede=perfilBuscaEmocional(emocaoParede);
    }''')
rep("h",'''  sinalAlertaProtecao(agora,!strcmp(causa,"OBSTACULO") ? 11 : 9);''',
'''  sinalAlertaProtecao(agora,!strcmp(causa,"OBSTACULO") ? perfilParede.somInicial : 9);''')
rep("h",'''    sinalAlertaProtecao(agora,classe==3 ? 11 : reacaoAlertaProtecao==2 ? 10 : 9);''',
'''    sinalAlertaProtecao(agora,classe==3 ? perfilBuscaEmocional(emocao).somInicial : reacaoAlertaProtecao==2 ? 10 : 9);''')
rep("h",'''        && uint32_t(agora-inicioFaseProtecao)>=(rodadasBusca && rodadasBusca%6==0 ? 1600 : BUSCA_REAVALIAR_MS);''',
'''        && uint32_t(agora-inicioFaseProtecao)>=perfilParede.pausaRepeticao;''')
rep("h",'''          // Mesma parede: muda a direcao da varredura sem repetir o recuo.
          iniciarProtecao("OBSTACULO",0,agora);''',
'''          // Mesma parede: muda a direcao da varredura sem repetir o recuo.
          if(rodadasBusca>=limiteRodadasBusca()) {
            entrarDescansoBusca(agora); return true;
          }
          iniciarProtecao("OBSTACULO",0,agora);''')
rep("h","tentativasBuscaProtecao=uint8_t(min(4u,rodadasBusca));","tentativasBuscaProtecao=uint8_t(min(6u,rodadasBusca));",2)
rep("h",'''    if (idade >= 100) {
      faseNovaProtecao(parede ? "BUSCANDO" : "GIRANDO", agora);''',
'''    if (idade >= (parede ? perfilParede.pausaInicial : 100)) {
      faseNovaProtecao(parede ? "BUSCANDO" : "GIRANDO", agora);''')
rep("h","sinalAlertaProtecao(agora,12);","sinalAlertaProtecao(agora,perfilParede.somBusca);",2)
rep("h","rodadasBusca>=MAX_RODADAS_BUSCA","rodadasBusca>=limiteRodadasBusca()",2)
rep("h",'''      aplicarReflexoProtecao(170*sentidoGiroFrontal,-170*sentidoGiroFrontal,agora);''',
'''      const int pwm=pwmBuscaEmocional(perfilParede,nivelParede,rodadasBusca);
      aplicarReflexoProtecao(pwm*sentidoGiroFrontal,-pwm*sentidoGiroFrontal,agora);''')
rep("h",'''      if (tentativasBuscaProtecao>=4) terminarProtecao("ESPERA_BUSCA",agora);''',
'''      if (tentativasBuscaProtecao>=limiteRodadasBusca()) entrarDescansoBusca(agora);''')
rep("h",'''      const int pwm = saidaDecidida ? 170 + int(min(idade,uint32_t(240)))*45/240 : 120;
      if (idade >= duracao) terminarProtecao("CONCLUIDA",agora);''',
'''      // A frente deve continuar medida e livre; o perfil nao muda limiares.
      const int tetoSaida=emocaoParede==2||emocaoParede==6?175:
          emocaoParede==3?205:emocaoParede==1||emocaoParede==4?200:190;
      const int pwm = saidaDecidida ? 170 + int(min(idade,uint32_t(240)))*(tetoSaida-170)/240 : 120;
      if (idade >= duracao) {
        terminarProtecao("CONCLUIDA",agora);
        if(parede) {
          reiniciarMemoriaBusca();
          reacaoFrontal=ReacaoFrontal::Aliviada; frenteAte=agora+900; frentePresente=false;
          sinalAlertaProtecao(agora,0);
        }
      }''')
# Preserve the original emotion on ordinary local wall reactions, except real surprise,
# accumulated impatience or final frustration.  No change to safety/alert codes.
rep("h",'''  if (buscaEsgotada && !strcmp(faseProtecao,"FRUSTRADA") && (classe==0 || classe==3))''',
'''  if ((classe==3 || frenteEmEspera || procurandoParede)
      && !buscaEsgotada && reacaoFrontal!=ReacaoFrontal::Surpresa) {
    const int e=(!strcmp(causaProtecao,"OBSTACULO") && (reflexoProtecaoAtivo() || frenteEmEspera))?emocaoParede:emocao;
    if(e==3 || e==4) reacaoFrontal=ReacaoFrontal::Impaciente;
    else if(e==1 || e==2 || e==6 || e==7 || e==8) {
      if(!procurandoParede || rodadasBusca<2) reacaoFrontal=ReacaoFrontal::Neutra;
    }
  }
  if (buscaEsgotada && !strcmp(faseProtecao,"FRUSTRADA") && (classe==0 || classe==3))''')
rep("p",'p[11] not in {"0","1","2","3","4"}','p[11] not in {"0","1","2","3","4","5","6"}')
rep("e",'not 0 <= p["tentativa_busca"] <= 4','not 0 <= p["tentativa_busca"] <= 6')
for k,p in paths.items():
    if p.suffix==".py":compile(s[k],str(p),"exec")
old=root/"artifacts/rosto_oled/reintegracao_wifi_20261201/build"
b=root/"artifacts/rosto_oled"/("antes_busca_emocional_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
b.mkdir(parents=True)
for p in list(paths.values())+[old/"rosto_laylay.ino.bin",old/"rosto_laylay.ino.partitions.bin",old/"build.options.json"]:
    shutil.copy2(p,b/p.name)
for k,p in paths.items():p.write_text(s[k],encoding="utf-8")
print("BACKUP:",b)
