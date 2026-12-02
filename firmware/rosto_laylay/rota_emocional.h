#pragma once
#include "rota_curiosa.h"
// Motor5 only. No new authority, reverse or blind rotation.
// Calma preserves the validated fluid route exactly.
constexpr int EMO_PISO=170;
constexpr int nivelRota(int n) { return rotaLimitar(n,1,3); }
constexpr int ondaRota(unsigned t,unsigned periodo) {
  const unsigned p=t%periodo, h=periodo/2;
  return int((p<=h?p:periodo-p)*1000/h);
}
constexpr PoseRotaCuriosa curvaEmocional(int base,int fora,int dentro,unsigned f,bool lado) {
  const int e=rotaMisturar(base,fora,f),d=rotaMisturar(base,dentro,f);
  return lado?PoseRotaCuriosa{d,e}:PoseRotaCuriosa{e,d};
}
constexpr PoseRotaCuriosa limitarRotaEmocional(PoseRotaCuriosa p,int distancia) {
  // Preserve the previous limits for an unknown frontal measurement.
  if (!p.e && !p.d) return p;
  int teto=distancia<0?200:distancia<=220?185:distancia>=350?230:185+(distancia-220)*45/130;
  p.e=rotaLimitar(p.e,170,teto); p.d=rotaLimitar(p.d,170,teto);
  if(distancia<0) {
    int excesso=p.e+p.d-370;
    if(excesso>0) {
      if(p.e>p.d) p.e-=excesso;
      else if(p.d>p.e) p.d-=excesso;
      else {p.e=185;p.d=185;}
    }
  }
  return p;
}
constexpr PoseRotaCuriosa poseRotaEmocional(int emo,int nivel,unsigned estilo,bool espelhar,
    uint32_t idade,uint32_t duracao,int distancia) {
  if(!duracao || (distancia>=0 && distancia<=100))return {0,0};
  if(emo<=0||emo>8)return poseRotaExpressiva(estilo,espelhar,idade,duracao,distancia);
  const unsigned t=(idade<duracao?idade:duracao-1)*5000u/duracao;
  const int n=nivelRota(nivel);
  const bool lado=espelhar ^ bool((estilo+t/2500)%2);
  const bool amplo=distancia>=350;
  PoseRotaCuriosa p{185,185};
  switch(emo) {
    case 1: { // Alegre: accelerates in waves, playful alternating arcs.
      const int base=195+int(ondaRota(t,1250))*(15+n*5)/1000;
      p=curvaEmocional(base,230,175,envelopeFluido(t%1250,100,1150,220),lado ^ bool((t/1250)&1));
      break;
    }
    case 2: { // Triste: slow open curves, a long deliberate pause.
      if(t>=2650 && t<3350) return {0,0};
      int base=170+(n==1?5:0);
      p=curvaEmocional(base,180,170,envelopeFluido(t,450,2400,700),espelhar);
      break;
    }
    case 3: { // Brava: straight, stop, decisive forward arc, straight.
      const int base=215+(n-1)*7;
      const unsigned f=t%2500;
      if(f>=1400 && f<1570 && amplo) return {0,0};
      if(f>=1570 && f<2180) p=curvaEmocional(base,230,170,1000,lado);
      else p={base,base};
      break;
    }
    case 4: { // Irritada: short irregular curves; no continuous spin.
      const int base=185+int(ondaRota(t,1000))*(10+n*5)/1000;
      const unsigned f=t%1000;
      p=curvaEmocional(base,220,170,envelopeFluido(f,80,850,100),lado ^ bool((t/1000)&1));
      break;
    }
    case 5: { // Surpresa: brief hesitation, then resumes cautiously.
      if(t<300u+unsigned(n)*100u) return {0,0};
      const int base=170+int(rampaS(t>1800?1000:(t-300)*1000/1500))*20/1000;
      p=curvaEmocional(base,195,170,envelopeFluido(t,2000,4400,650),espelhar);
      break;
    }
    case 6: { // Envergonhada: subtle swaying, restrained pace.
      const int base=170+int(ondaRota(t,2500))*10/1000;
      p=curvaEmocional(base,185,170,envelopeFluido(t%2500,300,2000,650),lado);
      break;
    }
    case 7: { // Debochada: exaggerated arc, a deliberate hesitation.
      if(t>=2250 && t<2450 && amplo)return {0,0};
      int base=185+int(ondaRota(t,2500))*25/1000;
      p=curvaEmocional(base,225,170,envelopeFluido(t%2500,150,2200,280),espelhar);
      break;
    }
    case 8: { // Acalmando-se: reduced intensity, softening arc.
      int base=175+int(1000-rampaS(t/5))* (15+(n-1)*10)/1000;
      p=curvaEmocional(base,base+10,170,envelopeFluido(t,400,4450,850),espelhar);
      break;
    }
  }
  return limitarRotaEmocional(p,distancia);
}
constexpr bool validarRotasEmocionais() {
  for(int emo=0;emo<9;++emo)for(int n=1;n<=3;++n)for(int caso=0;caso<4;++caso) {
    const int dist=caso==0?-1:caso==1?150:caso==2?280:500;
    for(unsigned t=0;t<5000;t+=25) {
      const auto p=poseRotaEmocional(emo,n,1,false,t,5000,dist);
      if(!p.e&&!p.d)continue;
      int teto=dist<0?200:dist<=220?185:dist>=350?230:185+(dist-220)*45/130;
      if(p.e<170||p.d<170||p.e>teto||p.d>teto)return false;
      if(dist<0&&p.e+p.d>370)return false;
    }
  }
  return true;
}
static_assert(validarRotasEmocionais(),"Nine emotional routes: floor, frontal caps and no reversal");
static_assert(poseRotaEmocional(3,3,0,false,1500,5000,500).e==0,"Angry pause");
static_assert(poseRotaEmocional(3,3,0,false,1800,5000,500).e==230,"Angry sharp arc");
static_assert(poseRotaEmocional(2,3,0,false,3000,5000,500).e==0,"Sad pause");
static_assert(poseRotaEmocional(5,3,0,false,100,5000,500).e==0,"Surprise hesitation");
static_assert(poseRotaEmocional(8,3,0,false,0,5000,500).e>poseRotaEmocional(8,3,0,false,4999,5000,500).e,"Gradual calming");
