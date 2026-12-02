from pathlib import Path
import datetime, shutil
root=Path(__file__).resolve().parents[1]
fw=root/'firmware/rosto_laylay/rosto_laylay.ino'
header=fw.parent/'rota_curiosa.h'
s=fw.read_text(encoding='utf-8')
h=header.read_text(encoding='utf-8')
assert 'poseRotaExpressiva(' not in h
a='''  // Sem eco recente: sondagem lenta com watchdog e protecao local ativos.
  // Nao equivale a distancia livre, nem admite erro I2C ou amostra vencida.
  e = versaoMotor == 5 && distancia < 0 ? rotaLimitar(pose.e - 10,170,185) : pose.e;
  d = versaoMotor == 5 && distancia < 0 ? rotaLimitar(pose.d - 10,170,185) : pose.d;'''
b='''  // Apenas a marcha renovavel ganha personalidade. O reflexo de parede,
  // polaridade, vigilancia da IMU, lease e comandos manuais nao mudam.
  if (versaoMotor == 5) {
    const auto expressiva = poseRotaExpressiva(estilo, espelhar,
        idade % duracaoMotor, duracaoMotor, distancia);
    e = expressiva.e; d = expressiva.d;
  } else { e = pose.e; d = pose.d; }'''
assert s.count(a)==1
h+='''
// Quatro sequencias de exploracao. 0 significa roda interna em roda livre
// por uma janela curta, nunca duas rodas paradas ou sentidos opostos.
// Os arcos ficam nitidos mesmo com o piso eletrico de PWM=170.
struct ArcoExpressivo { uint16_t inicio, fim, centro; int lado; };
constexpr ArcoExpressivo ARCOS_EXPRESSIVOS[4][3] = {
  {{650,1850,1250,1},{2250,3450,2850,-1},{0,0,0,0}}, // serpente
  {{650,2450,1550,1},{3150,4250,3700,1},{0,0,0,0}}, // arco amplo
  {{500,1550,1000,-1},{2000,3200,2600,1},{0,0,0,0}}, // investiga os lados
  {{550,1150,850,1},{1450,2050,1750,-1},{2950,3950,3450,1}} // brincadeira
};
constexpr PoseRotaCuriosa poseRotaExpressiva(unsigned estilo, bool espelhar,
    uint32_t idade, uint32_t duracao, int distancia) {
  if (!duracao) return {0,0};
  const uint32_t t=(idade < duracao ? idade : duracao-1)*5000u/duracao;
  const unsigned r=estilo%4;
  // Sem eco nao e caminho comprovadamente livre: mantem teto 185,
  // e perto de objeto fica lento, sem arco fechado.
  if (distancia > 0 && distancia <= 220) return {175,175};
  const int teto = distancia < 0 ? 185 : 200;
  int base = (t < 450 || t >= 4350 || (r==2 && t>=1550 && t<2000)
      || (r==3 && t>=2100 && t<2750)) ? 175 : (distancia<0 ? 180 : 190);
  for (const auto &arco : ARCOS_EXPRESSIVOS[r]) {
    if (arco.lado==0 || t<arco.inicio || t>=arco.fim) continue;
    const int lado = espelhar ? -arco.lado : arco.lado;
    const unsigned borda = (t-arco.inicio < arco.fim-t) ? t-arco.inicio : arco.fim-t;
    const unsigned rampa = borda<200 ? borda*5 : 1000;
    int fora=rotaMisturar(base,teto,rampa), dentro=rotaMisturar(base,170,rampa);
    const int janela=distancia<0?100:150;
    // Uma unica janela de 200/300ms por arco, sem re ou giro no eixo.
    if (int(t)>=int(arco.centro)-janela && int(t)<int(arco.centro)+janela)
      dentro=0;
    return lado>0 ? PoseRotaCuriosa{fora,dentro} : PoseRotaCuriosa{dentro,fora};
  }
  return {base,base};
}
constexpr bool validarRotasExpressivas() {
  for (unsigned r=0;r<4;r++) for (int lado=0;lado<2;lado++)
    for (int caso=0;caso<3;caso++) {
      const int dist=caso==0?-1:caso==1?150:500;
      unsigned zerosSeguidos=0, maxZeros=0, desvios=0;
      for (unsigned t=0;t<5000;t+=10) {
        const auto p=poseRotaExpressiva(r,lado,t,5000,dist);
        if ((p.e==0 && p.d==0) || p.e<0 || p.d<0 ||
            p.e>(dist<0?185:200) || p.d>(dist<0?185:200)) return false;
        if ((p.e && p.e<170) || (p.d && p.d<170)) return false;
        if (dist==150 && (p.e<170 || p.d<170 || p.e>180 || p.d>180)) return false;
        if (p.e==0 || p.d==0) { zerosSeguidos+=10; if(zerosSeguidos>maxZeros) maxZeros=zerosSeguidos; }
        else zerosSeguidos=0;
        if (p.e!=p.d) ++desvios;
      }
      if (maxZeros>(dist<0?200u:300u) || (dist!=150 && (maxZeros==0 || desvios<50))) return false;
      if (dist==150 && desvios) return false;
    }
  return true;
}
static_assert(validarRotasExpressivas(),"Arcos limitados, sem re e sem cortar as duas rodas");
'''
backup=root/'artifacts/rosto_oled'/('antes_rota_expressiva_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
backup.mkdir(parents=True)
for f in (fw,header):shutil.copy2(f,backup/f.name)
build=root/'artifacts/rosto_oled/rota_viva_v3/build'
for n in ('rosto_laylay.ino.bin','rosto_laylay.ino.partitions.bin','rosto_laylay.ino.bootloader.bin','build.options.json'):shutil.copy2(build/n,backup/n)
fw.write_text(s.replace(a,b),encoding='utf-8')
header.write_text(h,encoding='utf-8')
print('BACKUP:',backup)
