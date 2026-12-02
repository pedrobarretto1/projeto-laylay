from pathlib import Path
import shutil, datetime
root=Path(__file__).resolve().parents[1]
files={k:root/v for k,v in {
'fw':'firmware/rosto_laylay/rosto_laylay.ino',
'pc':'mente_laylay/especialistas/rosto_oled_runtime.py',
'plan':'mente_laylay/autonomia/companhia_corporal.py'}.items()}
s={k:p.read_text(encoding='utf-8') for k,p in files.items()}
def rep(k,a,b):
 assert s[k].count(a)==1,(k,a[:90],s[k].count(a))
 s[k]=s[k].replace(a,b,1)
rep('fw','constexpr uint32_t ROTA_VIVA_MAX_MS = 3200;','constexpr uint32_t ROTA_VIVA_MAX_MS = 5000;')
rep('fw','bool rotaFrenteMedida(uint32_t agora);','bool rotaFrenteMedida(uint32_t agora);\nint rotaDistanciaFrontal(uint32_t agora);')
a=s['fw'].index('void pwmRotaViva(uint32_t idade, int &e, int &d) {')
b=s['fw'].index('// Telemetria apenas',a)
s['fw']=s['fw'][:a]+'''// Cada plano alterna microacoes de locomocao sem parar a ponte.
#include "rota_curiosa.h"
void pwmRotaViva(uint32_t idade, int &e, int &d) {
  if (!ackMotorEmitido) return; // O MACK ainda confirma o PWM solicitado.
  const bool espelhar = pwmEsquerdo < pwmDireito ||
      (pwmEsquerdo == pwmDireito && (sequenciaMotor & 1));
  const auto pose = poseRotaCuriosa(sequenciaMotor % 4, espelhar,
      idade, duracaoMotor, pwmEsquerdo, pwmDireito, rotaDistanciaFrontal(millis()));
  e = pose.e; d = pose.d;
}
'''+s['fw'][b:]
rep('fw','bool rotaVivaFrenteVigente(uint32_t agora) {','''int rotaDistanciaFrontal(uint32_t agora) {
#if LAYLAY_PROTECAO_CORPORAL
  return rotaFrenteMedida(agora) ? int(distancias[0].mm) : -1;
#else
  (void)agora; return -1;
#endif
}
bool rotaVivaFrenteVigente(uint32_t agora) {''')
rep('fw','  if (!strncmp(entrada, "RLCAPS", 6)) {','''  if (!strncmp(entrada, "RVCAPS", 6)) {
    processarCapacidade(entrada, "RVCAPS", rotaVivaDisponivel() ? "CURIOSA1" : "CURIOSA0"); return;
  }
  if (!strncmp(entrada, "RLCAPS", 6)) {''')
# Older ROTA1/LONGAROTA1 boards must keep the original duration.
assert s['pc'].count('self._rota_viva_longa = False')==2
s['pc']=s['pc'].replace('self._rota_viva_longa = False','self._rota_viva_longa = False\n        self._rota_curiosa = False')
rep('pc','"rota_viva_longa": self._rota_viva_longa,','"rota_viva_longa": self._rota_viva_longa,\n                    "rota_curiosa": self._rota_curiosa,')
rep('pc','                        self._rota_viva_longa = self._esperar(f"RLCAPS 1 {self._sessao} LONGAROTA1", .3, opcional=True)','''                        self._rota_viva_longa = self._esperar(f"RLCAPS 1 {self._sessao} LONGAROTA1", .3, opcional=True)
                        if self._rota_viva_longa:
                            self._escrever(f"RVCAPS 1 {self._sessao}")
                            self._rota_curiosa = self._esperar(f"RVCAPS 1 {self._sessao} CURIOSA1", .3, opcional=True)''')
rep('pc','and 350 <= duracao_ms <= 3200','and 350 <= duracao_ms <= 5000')
rep('pc','(duracao_ms > 1400 and not self._rota_viva_longa) or','(duracao_ms > 1400 and not self._rota_viva_longa) or\n                        (duracao_ms > 3200 and not self._rota_curiosa) or')
rep('plan','''            duracao = (2400, 2800, 3200)[self._passeios % 3] if livre and motor.get("rota_viva_longa") is True else 1400''','''            if livre and motor.get("rota_curiosa") is True:
                duracao = (4500, 5000, 4000, 4800)[self._passeios % 4]
            elif livre and motor.get("rota_viva_longa") is True:
                duracao = (2400, 2800, 3200)[self._passeios % 3]
            else:
                duracao = 1400''')
# Expose negotiated limit without changing activation requirements for older firmware.
rep('plan','"duracao_maxima_gesto_ms": (DURACAO_MAXIMA_PASSEIO_EXPLORACAO_MS if self.perfil_corporal == PERFIL_EXPLORACAO_CHAO else','"duracao_maxima_gesto_ms": (5000 if self.perfil_corporal == PERFIL_EXPLORACAO_CHAO else')
header='''#pragma once
#include <stdint.h>
// Perfis de exploracao continua inspirados em frente, curva, observacao
// movel e improviso do control_display. Sem giro no proprio eixo ou re.
struct PoseRotaCuriosa { int e, d; };
constexpr PoseRotaCuriosa ROTAS_CURIOSAS[4][6] = {
  {{190,190},{200,170},{195,195},{170,200},{180,180},{195,195}}, // serpente
  {{190,190},{200,180},{200,170},{195,180},{180,180},{195,195}}, // arco
  {{180,180},{190,190},{170,200},{200,180},{200,200},{175,175}}, // investigacao
  {{190,190},{200,200},{175,200},{180,180},{200,175},{190,190}}  // improviso
};
constexpr int rotaLimitar(int v,int lo,int hi) {
  return v < lo ? lo : v > hi ? hi : v;
}
constexpr int rotaMisturar(int a,int b,uint32_t fase) {
  return a + (b-a)*int(fase)/1000;
}
constexpr PoseRotaCuriosa poseRotaCuriosa(unsigned estilo,bool espelhar,
    uint32_t idade,uint32_t duracao,int inicioE,int inicioD,int distancia) {
  if (!duracao) return {0,0};
  const uint32_t pos = (idade < duracao ? idade : duracao-1)*6000/duracao;
  const unsigned etapa = pos/1000;
  const auto prox = ROTAS_CURIOSAS[estilo%4][etapa];
  const auto ant = etapa ? ROTAS_CURIOSAS[estilo%4][etapa-1] : PoseRotaCuriosa{inicioE,inicioD};
  const int aE = etapa && espelhar ? ant.d : ant.e;
  const int aD = etapa && espelhar ? ant.e : ant.d;
  int e=rotaMisturar(aE,espelhar?prox.d:prox.e,pos%1000);
  int d=rotaMisturar(aD,espelhar?prox.e:prox.d,pos%1000);
  // Aproximacao de objeto: nao faz curva fechada perto da barreira.
  if (distancia > 0 && distancia <= 220) {
    e=rotaLimitar(e,170,180); d=rotaLimitar(d,170,180);
  } else if (distancia < 0) {
    e=rotaLimitar(e,180,195); d=rotaLimitar(d,180,195);
  }
  return {rotaLimitar(e,170,200),rotaLimitar(d,170,200)};
}
constexpr bool rotasDentroDosLimites() {
  for (unsigned r=0;r<4;r++) for (unsigned t=0;t<5000;t+=37)
    for (int dist : { -1, 150, 500 }) for (int lado=0;lado<2;lado++) {
      const auto p=poseRotaCuriosa(r,lado,t,5000,190,190,dist);
      if (p.e<170 || p.d<170 || p.e>200 || p.d>200) return false;
      if (dist==150 && (p.e>180 || p.d>180)) return false;
      if (dist<0 && (p.e>195 || p.d>195)) return false;
    }
  return true;
}
static_assert(rotasDentroDosLimites(),"Rotas devem manter ambas rodas para frente no perfil PWM seguro");
static_assert(poseRotaCuriosa(0,false,2500,5000,190,190,500).e !=
              poseRotaCuriosa(0,false,2500,5000,190,190,500).d,
              "Serpente deve ter curva, nao somente reta");
'''
# Avoid initializer-list dependency in constexpr.
header=header.replace('for (int dist : { -1, 150, 500 })','for (int caso=0;caso<3;caso++)').replace('      const auto p=poseRotaCuriosa(r,lado,t,5000,190,190,dist);','      const int dist=caso==0?-1:caso==1?150:500;\n      const auto p=poseRotaCuriosa(r,lado,t,5000,190,190,dist);')
# At half way in serpent, phase 3 begins from straight. Test mid curve instead.
header=header.replace('0,false,2500,5000','0,false,1400,5000')
backup=root/'artifacts/rosto_oled'/('rota_v3_recuperacao_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
backup.mkdir(parents=True)
for k,p in files.items(): shutil.copy2(p,backup/p.name)
build=root/'artifacts/rosto_oled/rota_viva_v3/build'
for name in ('rosto_laylay.ino.bin','rosto_laylay.ino.partitions.bin','rosto_laylay.ino.bootloader.bin','build.options.json'):
 shutil.copy2(build/name,backup/name)
for k,p in files.items(): p.write_text(s[k],encoding='utf-8')
(files['fw'].parent/'rota_curiosa.h').write_text(header,encoding='utf-8')
print('Backup V3:',backup)
