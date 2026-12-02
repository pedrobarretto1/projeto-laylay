#pragma once
#include <stdint.h>
// Personality only shapes already authorized obstacle protection.
struct PerfilBuscaEmocional {
  uint8_t pwmMin,pwmMax,rodadas;
  uint16_t pausaInicial,pausaRepeticao;
  uint8_t somInicial,somBusca;
};
constexpr PerfilBuscaEmocional PERFIS_BUSCA_EMOCIONAL[9]={
  {170,185,4,150,700,12,12}, // calma
  {185,200,5,140,550,7,3},   // alegre
  {195,205,6,100,450,5,11},  // brava
  {185,200,5,120,500,11,5},  // irritada
  {170,175,2,300,1100,4,4},  // triste
  {170,185,3,350,850,7,12},  // surpresa
  {170,180,2,260,1000,6,6},  // envergonhada
  {180,195,4,220,700,12,11}, // debochada
  {170,190,3,240,850,0,12}   // acalmando
};
constexpr PerfilBuscaEmocional perfilBuscaEmocional(int e) {
  return PERFIS_BUSCA_EMOCIONAL[e>=0&&e<9?e:0];
}
constexpr int pwmBuscaEmocional(PerfilBuscaEmocional p,int nivel,unsigned rodada) {
  int n=nivel<1?1:nivel>3?3:nivel;
  int pwm=p.pwmMin+(p.pwmMax-p.pwmMin)*(n-1)/2;
  // Bounded escalation in repeated attempts, never above the profile.
  int extra=rodada>1?int(rodada-1)*3:0;
  return pwm+extra>p.pwmMax?p.pwmMax:pwm+extra;
}
constexpr bool validarPerfisBuscaEmocional(){
  for(auto p:PERFIS_BUSCA_EMOCIONAL){
    if(p.pwmMin<170||p.pwmMax>205||p.pwmMax<p.pwmMin||p.rodadas<2||p.rodadas>6)return false;
    if(250+p.pausaInicial+1950+400>=3000||p.pausaRepeticao<450||p.pausaRepeticao>1600)return false;
    if(p.somInicial>12||p.somBusca>12)return false;
    for(int n=1;n<=3;n++)for(unsigned r=1;r<=6;r++)
      if(pwmBuscaEmocional(p,n,r)<170||pwmBuscaEmocional(p,n,r)>205)return false;
  }
  return true;
}
static_assert(validarPerfisBuscaEmocional(),"Bounded emotional avoidance profiles");
