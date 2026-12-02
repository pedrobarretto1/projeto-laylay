#pragma once
#include <stdint.h>
// Decisao independente do transporte e do hardware.
enum class Frente { Livre, SemRetorno, Obstaculo, Falha };
inline Frente classificarFrente(bool presente,bool amostra,bool erro,uint32_t idade,uint8_t status,uint16_t mm) {
  if(!presente || !amostra || erro || idade>150) return Frente::Falha;
  if(status==2) return Frente::SemRetorno;
  if(status!=0 || mm==0 || mm>=8190) return Frente::Falha;
  return mm<=100 ? Frente::Obstaculo : Frente::Livre;
}
struct Pulso { int e,d; uint32_t ms; };
inline Pulso escolherPulso(Frente f,bool imuEstavel,bool lado) {
  if(!imuEstavel || f==Frente::Falha) return {0,0,0};
  if(f==Frente::Obstaculo) return {lado?200:-200,lado?-200:200,350};
  return {200,200,f==Frente::SemRetorno?350u:500u};
}
inline bool interromperPulso(Frente f,bool imuEstavel,int e,int d) {
  return !imuEstavel || f==Frente::Falha || (f==Frente::Obstaculo && (e>0 || d>0) && !(e*d<0));
}
