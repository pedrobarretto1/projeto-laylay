#include <Arduino.h>

// Implementacao em C++ para evitar erros de prototipos automaticos da IDE.
void firmwareSetup();
void firmwareLoop();

void setup() {
  firmwareSetup();
}

void loop() {
  firmwareLoop();
}
