#pragma once
#include <stdint.h>
// Memoria de orientacoes relativas, nao mapa ou medicao de posicao.
struct EstrategiaBusca { int graus; uint16_t prazo; int lado; };
constexpr int ANGULOS_BUSCA[]={42,76,115,58,92,135};
constexpr uint16_t PRAZOS_BUSCA[]={1000,1400,1800,1200,1600,1950};
constexpr int setorBusca(int graus) {
  int n=graus%360; if(n<0)n+=360;
  return ((n+15)/30)%12;
}
constexpr int custoBusca(const uint8_t *bloqueios,int yaw,int lado,int graus,int sinal=-1) {
  // Prefere direcoes menos vistas como bloqueadas, nunca presume livres.
  return 2*bloqueios[setorBusca(yaw+sinal*lado*graus)] +
      bloqueios[setorBusca(yaw+sinal*lado*graus/2)];
}
constexpr EstrategiaBusca escolherBusca(unsigned rodada,int yaw,int anterior,const uint8_t *bloqueios,int sinal=-1) {
  unsigned i=rodada%6;
  int a=ANGULOS_BUSCA[i];
  int e=custoBusca(bloqueios,yaw,1,a,sinal), d=custoBusca(bloqueios,yaw,-1,a,sinal);
  int lado=e<d?1:d<e?-1:(anterior==1?-1:1);
  return {a,PRAZOS_BUSCA[i],lado};
}
constexpr bool validarBuscaAdaptativa() {
  uint8_t vazios[12]={};
  for(unsigned i=0;i<12;i++) {
    auto p=escolherBusca(i,0,1,vazios);
    if(p.graus<40||p.graus>135||p.prazo>1950||p.prazo<600||p.lado!=-1)return false;
    if(i && p.graus==escolherBusca(i-1,0,1,vazios).graus)return false;
  }
  uint8_t parede[12]={};
  parede[setorBusca(-42)]=3;
  if(escolherBusca(0,0,-1,parede).lado!=-1)return false;
  parede[setorBusca(-42)]=0; parede[setorBusca(42)]=3;
  return escolherBusca(0,0,1,parede).lado==1;
}
static_assert(validarBuscaAdaptativa(),"Estrategias variadas e preferencia por setores menos bloqueados");
