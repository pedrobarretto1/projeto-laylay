from pathlib import Path
import datetime, shutil
root=Path(__file__).resolve().parents[1]
p=root/'firmware/rosto_laylay/rota_curiosa.h'
s=p.read_text(encoding='utf-8')
marker='// Quatro sequencias de exploracao. 0 significa roda interna em roda livre'
assert s.count(marker)==1
new='''// Rotas continuas com rampas S. Nenhum comando zero ou reverso durante
// curvas normais. O piso mecanico de 170 permanece; sem encoders, PWM
// e somente comando eletrico, nao uma medicao de velocidade.
struct ArcoFluido { uint16_t inicio, fim, rampa; int lado; };
constexpr ArcoFluido ARCOS_FLUIDOS[4][3] = {
  {{250,2350,450,1},{2550,4750,450,-1},{0,0,0,0}}, // serpente
  {{350,3350,600,1},{3550,4750,400,1},{0,0,0,0}}, // arco amplo
  {{250,2050,450,-1},{2650,4750,500,1},{0,0,0,0}}, // investigacao
  {{200,1800,400,1},{1850,3450,400,-1},{3550,4850,400,1}} // brincadeira
};
constexpr unsigned rampaS(unsigned x) {
  return x>=1000 ? 1000 : unsigned(uint64_t(x)*x*(3000-2*x)/1000000);
}
constexpr unsigned envelopeFluido(unsigned t,unsigned inicio,unsigned fim,unsigned rampa) {
  if (t<=inicio || t>=fim || !rampa) return 0;
  const unsigned borda=(t-inicio < fim-t)?t-inicio:fim-t;
  return rampaS(borda>=rampa ? 1000 : borda*1000/rampa);
}
constexpr PoseRotaCuriosa poseRotaExpressiva(unsigned estilo, bool espelhar,
    uint32_t idade, uint32_t duracao, int distancia) {
  if (!duracao) return {0,0};
  const unsigned t=(idade < duracao ? idade : duracao-1)*5000u/duracao;
  const unsigned r=estilo%4;
  // Sem eco: media maxima de 185, sem presumir distancia livre.
  // A 10-22cm, marcha mais lenta e curva pequena; obstaculos <=100mm
  // continuam sob o reflexo de protecao, antes deste planejador.
  const int baseNormal=distancia>0 && distancia<=220 ? 175:185;
  const int teto=distancia<0 ? 200 : distancia<=220 ? 185 :
      distancia>=350 ? 225 : 185+(distancia-220)*40/130;
  const unsigned pausa = r==2 ? envelopeFluido(t,2050,2650,250):
      r==3 ? envelopeFluido(t,3450,3550,50):0;
  const int base=rotaMisturar(baseNormal,175,pausa);
  for(const auto &arco: ARCOS_FLUIDOS[r]) {
    if(!arco.lado || t<arco.inicio || t>=arco.fim) continue;
    const unsigned f=envelopeFluido(t,arco.inicio,arco.fim,arco.rampa);
    const int fora=rotaMisturar(base,teto,f), dentro=rotaMisturar(base,170,f);
    const int lado=espelhar?-arco.lado:arco.lado;
    return lado>0?PoseRotaCuriosa{fora,dentro}:PoseRotaCuriosa{dentro,fora};
  }
  return {base,base};
}
constexpr bool validarRotasFluidas() {
  for(unsigned r=0;r<4;r++) for(int lado=0;lado<2;lado++)
    for(int caso=0;caso<4;caso++) {
      const int dist=caso==0?-1:caso==1?130:caso==2?280:500;
      unsigned diferentes=0;
      auto anterior=poseRotaExpressiva(r,lado,0,5000,dist);
      for(unsigned t=10;t<5000;t+=10) {
        const auto p=poseRotaExpressiva(r,lado,t,5000,dist);
        const int teto=dist<0?200:dist<=220?185:dist<350?185+(dist-220)*40/130:225;
        if(p.e<170||p.d<170||p.e>teto||p.d>teto) return false;
        if(dist<0 && p.e+p.d>370) return false;
        if(p.e!=p.d) ++diferentes;
        if(p.e-anterior.e>5||anterior.e-p.e>5||p.d-anterior.d>5||anterior.d-p.d>5) return false;
        anterior=p;
      }
      if(diferentes<100) return false;
      const auto inicial=poseRotaExpressiva(r,lado,0,5000,dist);
      if(anterior.e!=inicial.e||anterior.d!=inicial.d) return false;
    }
  return true;
}
static_assert(validarRotasFluidas(),"Rampas, continuidade e limites de tracao");
static_assert(poseRotaExpressiva(0,false,1250,5000,-1).e==200 &&
              poseRotaExpressiva(0,false,1250,5000,-1).d==170,"Curva sem eco");
static_assert(poseRotaExpressiva(0,false,1250,5000,500).e==225 &&
              poseRotaExpressiva(0,false,1250,5000,500).d==170,"Curva com espaco medido");
'''
backup=root/'artifacts/rosto_oled'/('antes_curvas_fluidas_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
backup.mkdir(parents=True)
shutil.copy2(p,backup/p.name)
build=root/'artifacts/rosto_oled/rota_viva_v3/build'
for n in ('rosto_laylay.ino.bin','rosto_laylay.ino.partitions.bin','rosto_laylay.ino.bootloader.bin','build.options.json'):shutil.copy2(build/n,backup/n)
p.write_text(s.split(marker)[0]+new,encoding='utf-8')
print('BACKUP:',backup)
