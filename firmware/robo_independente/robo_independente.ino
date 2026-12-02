#include <Arduino.h>

const int E1 = 1;
const int E2 = 2;
const int D1 = 3;
const int D2 = 4;
const int SLEEP = 7;

const int PWM = 200;
const int TEMPO = 500;

void parar() {
  digitalWrite(SLEEP, LOW);

  ledcWrite(E1, 0);
  ledcWrite(E2, 0);
  ledcWrite(D1, 0);
  ledcWrite(D2, 0);
}

void mover(int esquerda, int direita) {
  parar();

  ledcWrite(E1, max(0, esquerda));
  ledcWrite(E2, max(0, -esquerda));

  ledcWrite(D1, max(0, direita));
  ledcWrite(D2, max(0, -direita));

  digitalWrite(SLEEP, HIGH);

  delay(TEMPO);

  parar();
}

void setup() {
  Serial.begin(115200);

  pinMode(SLEEP, OUTPUT);
  digitalWrite(SLEEP, LOW);

  bool ok = true;

  for (int pino : {E1, E2, D1, D2}) {
    ok = ledcAttach(pino, 1000, 8) && ok;
  }

  parar();

  if (!ok) {
    Serial.println("Erro ao configurar PWM");
    while (true) delay(100);
  }

  Serial.println("Teste de motores pronto!");
}

void loop() {
  if (Serial.available()) {
    char comando = Serial.read();

    switch (comando) {
      case 'F': mover(PWM, PWM); break;
      case 'B': mover(-PWM, -PWM); break;

      case 'E': mover(PWM, 0); break;
      case 'D': mover(0, PWM); break;

      case 'e': mover(-PWM, 0); break;
      case 'd': mover(0, -PWM); break;

      case 'L': mover(-PWM, PWM); break;
      case 'R': mover(PWM, -PWM); break;

      case 'S': parar(); break;
    }
  }
}