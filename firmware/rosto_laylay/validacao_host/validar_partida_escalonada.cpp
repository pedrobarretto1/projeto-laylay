#include <cassert>
#include <cstdio>
#define LAYLAY_HABILITAR_MOTORES_BANCADA 1
#define LAYLAY_TESTE_PARTIDA_ESCALONADA 1
#include "../rosto_laylay.ino"
void parados() {
  assert(!motorEmUso() && niveisGpio[PINO_NSLEEP]==LOW);
  for(int p : {1,2,3,4}) assert(dutiesPwm[p]==0);
}
int main() {
  setup(); tempoSimulado=1000;
  processarLinha("HELLO 1 abcd0123");
  processarLinha("FACE 1 abcd0123 1 0 1 0 3500");
  processarLinha("MOTOR 3 abcd0123 1 200 200 700"); parados();
  processarLinha("MOTOR 3 abcd0123 1 255 255 500"); parados();
  Serial.saida.clear();
  processarLinha("MOTOR 3 abcd0123 1 200 200 500");
  assert(motorPendente);
  tempoSimulado=1002; atualizarMotor(tempoSimulado);
  assert(dutiesPwm[1]==200 && dutiesPwm[3]==0);
  assert(Serial.saida.find("MACK 3")==std::string::npos);
  tempoSimulado=1199; atualizarMotor(tempoSimulado);
  assert(dutiesPwm[1]==200 && dutiesPwm[3]==0);
  tempoSimulado=1200; atualizarMotor(tempoSimulado);
  assert(dutiesPwm[1]==200 && dutiesPwm[3]==200);
  assert(Serial.saida.find("MACK 3 abcd0123 1 200 200 500")!=std::string::npos);
  tempoSimulado=1500; atualizarMotor(tempoSimulado); parados();
  processarLinha("MOTOR 3 abcd0123 2 200 200 500");
  tempoSimulado=1502; atualizarMotor(tempoSimulado);
  assert(dutiesPwm[1]==200 && dutiesPwm[3]==0);
  processarLinha("STOP"); parados();
  tempoSimulado=1800; atualizarMotor(tempoSimulado); parados();
  processarLinha("MOTOR 1 abcd0123 3 200 200 500");
  tempoSimulado=1802; atualizarMotor(tempoSimulado);
  assert(dutiesPwm[1]==200 && dutiesPwm[3]==200);
  processarLinha("STOP"); parados();
  puts("PARTIDA_ESCALONADA_OK");
}
