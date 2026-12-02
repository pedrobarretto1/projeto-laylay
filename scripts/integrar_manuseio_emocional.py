from pathlib import Path
from datetime import datetime
import shutil
root=Path(__file__).resolve().parents[1]
paths={k:root/v for k,v in {
"h":"firmware/rosto_laylay/imu_corporal.h",
"ino":"firmware/rosto_laylay/rosto_laylay.ino",
"p":"mente_laylay/especialistas/percepcao_inercial.py",
"e":"mente_laylay/memoria_mental/experiencia_corporal_runtime.py",
"m":"mente_laylay/emocoes/estado_incorporado.py",
"c":"mente_laylay/autonomia/companhia_corporal.py"}.items()}
s={k:p.read_text(encoding="utf-8") for k,p in paths.items()}
def rep(k,a,b,n=1):
    assert s[k].count(a)==n,(k,a[:100],s[k].count(a))
    s[k]=s[k].replace(a,b)
rep("h","EstadoImuCorporal imu;","EstadoImuCorporal imu;\n#include \"manuseio_emocional.h\"")
rep("h","  unsigned repeticoes=0;","""  unsigned repeticoes=0;
  uint32_t idEpisodio=0;
  int emocaoInicial=0,nivelInicial=1;
  PerfilManuseioEmocional perfil=perfilManuseio(0);
  bool protestando=false;""")
rep("h","PosturaImu medida=PosturaImu::Comum) {","PosturaImu medida=PosturaImu::Comum,int emo=0,int n=1) {")
rep("h",'if(!valido) { anterior="ESTAVEL";inicio=0;repeticoes=0;ultimoEpisodio=0;postura=PosturaImu::Comum; }',
'''if(!valido) { anterior="ESTAVEL";inicio=0;repeticoes=0;ultimoEpisodio=0;postura=PosturaImu::Comum;protestando=false; }''')
rep("h","        ultimoEpisodio=inicio=t;","""        ultimoEpisodio=inicio=t;
        ++idEpisodio;
        emocaoInicial=emo; nivelInicial=n;
        perfil=perfilManuseio(emo);protestando=false;""")
rep("h","      const bool insiste = repeticoes>1 || uint32_t(t-posturaDesde)>=1250;",
'''      const unsigned tolerancia=toleranciaManuseio(emocaoInicial,nivelInicial,repeticoes);
      const bool insiste = alterado && uint32_t(t-inicio)>=tolerancia;
      if(insiste)protestando=true;''')
rep("h",'''      else if(!strcmp(m,"MOVIMENTO_BRUSCO")) nova=uint32_t(t-inicio)>700 || repeticoes>1?"RESMUNGO":"SUSTO";
      else if(!strcmp(m,"INCLINADA")) nova=uint32_t(t-inicio)>1200 || repeticoes>1?"DESCONFIADA":"CURIOSA";''',
'''      else if(!strcmp(m,"MOVIMENTO_BRUSCO")) nova=(insiste || uint32_t(t-inicio)>700)?"RESMUNGO":"SUSTO";
      else if(!strcmp(m,"INCLINADA")) nova=insiste?"RESMUNGO":"CURIOSA";''')
rep("h",'''      else if(!strcmp(fase,"RECOMPONDO") && uint32_t(t-inicio)<3000) nova="RECOMPONDO";''',
'''      else if(!strcmp(fase,"RECOMPONDO") && uint32_t(t-inicio)<perfil.recuperacao) nova="RECOMPONDO";''')
rep("h",'''      && uint32_t(agora-ultimoPacote)<ttl,posturaPelaGravidade());''',
'''      && uint32_t(agora-ultimoPacote)<ttl,posturaPelaGravidade(),emocao,nivel);''')
rep("h",'''  if(conectado && uint32_t(agora-ultimoPacote)<ttl && episodioManuseio.sequencia!=anteriorFase
      && expressaoManuseio() && uint32_t(agora-ultimoSomManuseio)>3500
      && !somExpressivoAtivo) {
    const int expressao=expressaoManuseio();
    tipoSomExpressivo=expressao==3 || expressao==9 ? 11 : expressao==4 || expressao==5 ? 6 : 9;
    indiceNotaSom=0;
    ultimoInicioSom=inicioNotaSom=ultimoSomManuseio=agora;
    somExpressivoAtivo=somJaTocou=true;aplicarNotaSom();
  }''',
'''  const auto &ep=episodioManuseio;
  const int expressao=expressaoManuseio();
  const bool transicao=ep.sequencia!=anteriorFase;
  const bool protesto=expressao==3||expressao==9;
  const bool repeticaoSom=protesto && uint32_t(agora-ultimoSomManuseio)>=ep.perfil.intervaloSom;
  if(conectado && uint32_t(agora-ultimoPacote)<ttl && !falando && !bipInicioAtivo
      && expressao && (transicao || repeticaoSom) && !somExpressivoAtivo
      && (!somJaTocou || uint32_t(agora-ultimoInicioSom)>=1500)) {
    // A postura extrema conserva o som de susto, mesmo alegre.
    tipoSomExpressivo=expressao==4?ep.perfil.somRecuperacao:
      protesto?ep.perfil.somProtesto:expressao==1||expressao==8?9:ep.perfil.somInicial;
    indiceNotaSom=0;++ocorrenciaSomAlerta;
    ultimoInicioSom=inicioNotaSom=ultimoSomManuseio=agora;
    somExpressivoAtivo=somJaTocou=true;aplicarNotaSom();
  }''')
rep("h",'''void atualizarReacaoManuseio(uint32_t agora) {''',
'''// Return expressive geometry only, preserving the safety classifier.
int emocaoManuseioVisual(){return episodioManuseio.emocaoInicial;}
float recuperacaoManuseioVisual(uint32_t agora){
  const auto &ep=episodioManuseio;
  return !strcmp(ep.fase,"RECOMPONDO")?min(1.f,float(uint32_t(agora-ep.inicio))/ep.perfil.recuperacao):0.f;
}
void atualizarReacaoManuseio(uint32_t agora) {''')
rep("h","int expressaoManuseio() {return 0;}","int expressaoManuseio() {return 0;}\nint emocaoManuseioVisual(){return 0;}\nfloat recuperacaoManuseioVisual(uint32_t){return 0;}")
rep("h",'''%s %u %s %lu %lu %u\\n",''','''%s %u %s %lu %lu %u %lu\\n",''')
rep("h","      episodioManuseio.repeticoes);","      episodioManuseio.repeticoes,(unsigned long)episodioManuseio.idEpisodio);")
# No automatic wall search during the measured recovery period.
rep("h",'''  return imu.bloqueia(agora) || !strcmp(manuseioImu(),"POSSIVEL_LEVANTAMENTO");''',
'''  return imu.bloqueia(agora) || !strcmp(manuseioImu(),"POSSIVEL_LEVANTAMENTO");''')
rep("ino","int expressaoManuseio();","int expressaoManuseio();\nint emocaoManuseioVisual();\nfloat recuperacaoManuseioVisual(uint32_t agora);\n#include \"manuseio_emocional.h\"")
rep("ino",'''    detalhe=1;brilhoDetalhe=.8f;
  }
  if (medoLocal)''','''    // Blend measured posture with the emotion at the start of handling.
    const int emoM=emocaoManuseioVisual();
    const auto p=perfilManuseio(emoM);
    const bool protesto=reacaoManuseio==3||reacaoManuseio==9;
    const float pesoM=(reacaoManuseio==1||reacaoManuseio==8)?0.f:
      reacaoManuseio==4?1.f-recuperacaoManuseioVisual(agora):protesto?.8f:.65f;
    alturaAlvo=misturar(alturaAlvo,p.altura,pesoM);
    inclinacaoDetalhe=misturar(inclinacaoDetalhe,p.inclinacao,pesoM);
    assimetriaDetalhe=misturar(assimetriaDetalhe,p.assimetria,pesoM);
    if(protesto && (emoM==3||emoM==4)){
      alturaAlvo-=2.f;inclinacaoDetalhe+=2.f;
      verticalDetalhe+=1.5f*sinf(agora*.025f);
    }
    if(emoM==1 && !protesto)alegriaDetalhe=.9f;
    if(emoM==2)tristezaDetalhe=1.f;
    if(emoM==6)ruborDetalhe=1.f;
    detalhe=1;brilhoDetalhe=.8f;
  }
  if (medoLocal)''')
rep("ino","if(reacaoManuseio==3 || reacaoManuseio==4 || reacaoManuseio==6 || reacaoManuseio==9) palpebraAlvo=inclinacaoDetalhe;",
'''if(reacaoManuseio) palpebraAlvo=inclinacaoDetalhe;''')
rep("ino",'''irritacaoLocal ? .25f : !dormindo && (emocao == 3 || emocao == 4)''',
'''irritacaoLocal ? .25f : reacaoManuseio==9 && (emocaoManuseioVisual()==3||emocaoManuseioVisual()==4)?1.2f : !dormindo && (emocao == 3 || emocao == 4)''')
rep("p","len(p) not in {13, 14, 18}","len(p) not in {13, 14, 18, 19}")
rep("p","if len(p) == 18:","if len(p) in {18,19}:")
rep("p",'''                    "idade_fase_ms": idade_fase, "repeticoes_manuseio": repeticoes}''',
'''                    "idade_fase_ms": idade_fase, "repeticoes_manuseio": repeticoes}
        if len(p)==19:
            identidade_episodio=int(p[18])
            if not 0<=identidade_episodio<=4294967295:raise ValueError("id_episodio_manuseio_invalido")
            episodio["id_episodio_manuseio"]=identidade_episodio''')
rep("e",'''                 "repeticoes_manuseio": i.get("repeticoes_manuseio", 0),''',
'''                 "repeticoes_manuseio": i.get("repeticoes_manuseio", 0),
                 "id_episodio_manuseio": i.get("id_episodio_manuseio",0),''')
rep("m",'''            ref=f"{sessao}:imu:{evento}"
            if fase in {"SUSTO","DESORIENTADA","INVERTIDA","DESCONFIADA"}:''',
'''            episodio=e.get("id_episodio_manuseio")
            if type(episodio) is int and episodio>0 and episodio==i.get("id_episodio_manuseio"):
                ref=f"{sessao}:imu_ep:{episodio}"
            else:ref=f"{sessao}:imu:{evento}"
            if fase in {"SUSTO","DESORIENTADA","INVERTIDA","DESCONFIADA","CURIOSA","LATERAL","EM_PE"}:''')
rep("c",'''            conversa = self._conversa()
            vigente = bool(c.get("passeio")''',
'''            conversa = self._conversa()
            vigente = bool(c.get("passeio")
                and imu.get("fase_manuseio","TRANQUILA")=="TRANQUILA"''')
# Real ground recovery uses the non-motor decision only, one per phase.
rep("c",'''recompor = (diag.get("transporte") == "simulado" and not proposta''',
'''recompor = ((self.perfil_corporal == PERFIL_EXPLORACAO_CHAO or diag.get("transporte") == "simulado") and not proposta''')
# use correct indentation of quiet branch
rep("c",'''                            ate=self.monotonic()+4
                            self._concessao["proximo_passeio"]''',
'''                            if decisao.nome=="recompor":self._concessao["manuseio_expresso"]=evento_manuseio
                            ate=self.monotonic()+(1.5 if decisao.nome=="recompor" else 4)
                            self._concessao["proximo_passeio"]''')
for k,p in paths.items():
    if p.suffix==".py":compile(s[k],str(p),"exec")
old=root/"artifacts/rosto_oled/reintegracao_wifi_20261201/build"
b=root/"artifacts/rosto_oled"/("antes_manuseio_emocional_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
b.mkdir(parents=True)
for p in list(paths.values())+[old/"rosto_laylay.ino.bin",old/"rosto_laylay.ino.partitions.bin",old/"build.options.json"]:
    shutil.copy2(p,b/p.name)
for k,p in paths.items():p.write_text(s[k],encoding="utf-8")
print("BACKUP:",b)
