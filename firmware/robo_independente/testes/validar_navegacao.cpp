#include <cassert>
#include "../navegacao.h"
int main(){
 assert(classificarFrente(true,true,false,20,0,100)==Frente::Obstaculo);
 assert(classificarFrente(true,true,false,20,0,101)==Frente::Livre);
 assert(classificarFrente(true,true,false,20,2,8190)==Frente::SemRetorno);
 assert(classificarFrente(true,true,true,20,2,8190)==Frente::Falha);
 assert(classificarFrente(true,true,false,151,0,300)==Frente::Falha);
 assert(classificarFrente(true,true,false,20,4,8190)==Frente::Falha);
 assert(classificarFrente(false,true,false,20,0,300)==Frente::Falha);
 auto p=escolherPulso(Frente::Livre,true,true);assert(p.e==200&&p.d==200&&p.ms==500);
 p=escolherPulso(Frente::SemRetorno,true,true);assert(p.e==200&&p.d==200&&p.ms==350);
 p=escolherPulso(Frente::Obstaculo,true,true);assert(p.e==200&&p.d==-200);
 p=escolherPulso(Frente::Obstaculo,true,false);assert(p.e==-200&&p.d==200);
 assert(!escolherPulso(Frente::Falha,true,true).ms);
 assert(!escolherPulso(Frente::Livre,false,true).ms);
 assert(interromperPulso(Frente::Obstaculo,true,200,200));
 assert(!interromperPulso(Frente::Obstaculo,true,200,-200));
 assert(interromperPulso(Frente::Falha,true,200,-200));
 assert(interromperPulso(Frente::Livre,false,200,200));
}
