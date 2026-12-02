#include <cassert>
#include <cstdio>
#define LAYLAY_HABILITAR_MOTORES_BANCADA 1
#include "../rosto_laylay.ino"
int main() {
  setup(); tempoSimulado=1000;
  processarLinha("HELLO 1 abcd0123");
  processarLinha("FACE 1 abcd0123 1 0 1 0 3500");
  processarLinha("MOTOR 1 abcd0123 1 200 200 500");
  assert(motorPendente && !motorAtivo);
  tempoSimulado=1002; atualizarMotor(tempoSimulado);
  assert(motorAtivo && dutiesPwm[1]==200 && dutiesPwm[3]==200);
  tempoSimulado=1500; atualizarMotor(tempoSimulado);
  assert(!motorEmUso() && niveisGpio[PINO_NSLEEP]==LOW);
  const auto &t=tracasUltimas[0];
  assert(t.seq==1 && t.e==200 && t.d==200 && t.esqUs>=497000 && t.esqUs<=500000);
  assert(t.dirUs==t.esqUs && !strcmp(t.motivo,"PRAZO"));
  Serial.saida.clear();
  processarLinha("MTRACE 1 abcd0123");
  assert(Serial.saida.find("MTRACE 1 abcd0123 VOLUNTARIO 1")!=std::string::npos);
  assert(Serial.saida.find("REFLEXO")!=std::string::npos);
  processarLinha("MOTOR 1 abcd0123 2 200 -200 500");
  tempoSimulado=1502; atualizarMotor(tempoSimulado);
  assert(dutiesPwm[1]==200 && dutiesPwm[4]==200);
  tempoSimulado=1600; processarLinha("STOP");
  assert(!motorEmUso() && !strcmp(tracasUltimas[0].motivo,"STOP"));
  assert(tracasUltimas[0].esqUs>=97000 && tracasUltimas[0].esqUs<=100000);
  assert(tracasUltimas[0].d==-200);
  tempoSimulado=1700; iniciarTracao(true);
  tempoSimulado=1702; assert(aplicarTracaoMotor(200,-200));
  tempoSimulado=1900; pararMotorMotivo("TESTE_REFLEXO");
  assert(tracasUltimas[1].esqUs>=197000 && tracasUltimas[1].dirUs==tracasUltimas[1].esqUs);
  assert(tracasUltimas[1].d==-200 && !strcmp(tracasUltimas[1].motivo,"TESTE_REFLEXO"));
  assert(tracasUltimas[0].seq==2 && !strcmp(tracasUltimas[0].motivo,"STOP"));
  puts("TRACA_MOTOR_OK");
}
