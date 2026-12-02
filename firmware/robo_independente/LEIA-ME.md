# Robozinho independente - diagnostico A/B da Laylay

Firmware separado. Nao usa o Python, protocolo MOTOR, Wi-Fi, Bluetooth, sessoes ou o codigo de tracao da Laylay. A saida LEDC e programada uma vez por pulso, antes do nSLEEP subir, e permanece ate a parada. GPIO 1/2 esquerdo, 3/4 direito, 7 nSLEEP, PWM 1 kHz 8 bits, faixa ativa 170-255, teste 200. OLED SSD1306 128x64 e VL53L0X frontal no I2C GPIO8/9, XSHUT GPIO0, endereco 0x30. IMU 0x68/69 com mesmo alinhamento fisico do firmware anterior (X invertido, roll -11.19, pitch 2.76). Sem sensor inferior; som desativado.

**Seguranca:** iniciar com rodas suspensas, fonte adequada aos motores, GND comum. Somente piso plano delimitado ao testar no chao, longe de degraus. O firmware inicia parado por padrao. A exploracao so e armada por A quando o sensor e a IMU estao prontos; apos isso roda independentemente do computador. S desarma. Falha real/atraso local do sensor ou IMU desarma. Nao presume que sinal fraco seja prova de caminho livre: pulsos de 350ms, corte a 100mm se medida valida. Sem sensor traseiro, re manual apenas 250ms, usar suspenso. ROBO_AUTO_BOOT=1 opcional para build futuro, so usar em area segura; nao esta habilitado no build de diagnostico.

Monitor Serial 115200: A explorar; S parar; F frente; B re; L/R giros; E/D rodas individuais; ? status. O rosto pisca, olha para os lados e reage ao obstaculo, erro e movimento. Sem alto-falante para isolar interferencias. LEDC e nSLEEP sao comandados sem atualizacao repetida de PWM durante o pulso. Nao mede corrente nem rotacao.

Teste A/B: comparar F, L, R, E, D (observar cada roda) e A sem o aplicativo Laylay aberto. Se funcionar, a diferenca de firmware/temporizacao passa a ser forte suspeita, mas nao demonstra por si so a causa exata. Se falhar, investigar ponte H, alimentacao, GPIOs e mapeamento; ainda pode existir bug comum de driver. Nunca gravar automaticamente sem confirmar placa/porta e bancada.

Para compilar: ESP32-C3, USB CDC On Boot, particao min_spiffs, bibliotecas Adafruit SSD1306/GFX/VL53L0X. Os testes de navegacao em C++ nao simulam eletrica, OLED, I2C nem IMU real.
