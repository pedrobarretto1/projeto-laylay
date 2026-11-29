# ESP32 do ventilador

Abra `Laylay_Home_Remote.ino` na Arduino IDE. Selecione **ESP32C3 Dev Module**,
**Huge APP** e **USB CDC On Boot: Enabled**. Grave com a alimentação de
potência do relé e o ventilador desconectados. Preserve a NVS para manter o
pareamento da placa.

Na configuração privada da Laylay, habilite `LAYLAY_IOT_ESP32=SIM` e
`IOT_CONTROLE_FISICO_AUTORIZADO=SIM` quando quiser autorizar o controle
físico. Preencha `LAYLAY_IOT_ESP32_KEY` com a chave da sua placa.

Para trocar a rede de uma placa já pareada, abra **Configurações → Hardware →
ESP32 do ventilador → Configurar Wi-Fi por USB**. O configurador mostra o
IPv4 devolvido pela placa e verifica a leitura do relé. Se o endereço
`laylay-home.local` não resolver, informe esse IPv4 em **Conexão e teste** e
salve. A leitura usada para verificar a conexão não comuta o relé.

Para o primeiro pareamento, use a opção **Abrir página de configuração** no
mesmo painel após conectar o PC ao ponto de acesso `Laylay-Setup` da placa.
O estado do relé relatado pelo firmware representa seu comando de saída.
