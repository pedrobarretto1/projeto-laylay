#pragma once
#include <stdint.h>
// Expressive profiles only. No motor authority.
struct PerfilManuseioEmocional {
  uint16_t tolerancia, recuperacao, intervaloSom;
  uint8_t somInicial,somProtesto,somRecuperacao;
  int8_t altura,inclinacao,assimetria;
};
constexpr PerfilManuseioEmocional PERFIS_MANUSEIO[9]={
  {6500,2600,6500,12,11,0,26,0,2},
  {8500,2100,7000,3,6,3,29,0,3},
  {4000,4200,8000,4,4,4,18,-5,-2},
  {1800,4500,2800,5,11,5,17,11,-4},
  {3000,4000,3800,11,5,6,20,7,-3},
  {4200,3000,4800,7,9,0,35,0,1},
  {3000,3600,6500,6,6,6,19,-2,4},
  {4800,3200,5000,12,11,6,22,3,-7},
  {6000,3200,7000,6,12,0,24,1,1}
};
constexpr PerfilManuseioEmocional perfilManuseio(int e){
 return PERFIS_MANUSEIO[e>=0&&e<9?e:0];
}
constexpr unsigned toleranciaManuseio(int e,int n,unsigned repeticoes){
 auto p=perfilManuseio(e);
 unsigned reducao=(n>=3?600:n==2?300:0)+(repeticoes>1?(repeticoes-1)*650:0);
 return p.tolerancia>reducao+800?p.tolerancia-reducao:800;
}
constexpr bool validarManuseioEmocional(){
 for(int e=0;e<9;++e){
  auto p=perfilManuseio(e);
  if(p.recuperacao<2000||p.recuperacao>4500||p.intervaloSom<2500||p.somInicial>12||p.somProtesto>12||p.somRecuperacao>12)return false;
  for(int n=1;n<=3;++n)for(unsigned r=1;r<=3;++r)
   if(toleranciaManuseio(e,n,r)<800||toleranciaManuseio(e,n,r)>8500)return false;
 }
 return true;
}
static_assert(validarManuseioEmocional(),"Expressive bounded handling");
