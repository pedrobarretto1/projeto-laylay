# Corpo emocional da Laylay - pacote de distribuicao

Firmware da montagem atual (ESP32-C3 Super Mini, N20, OLED, VL53L0X frontal e MPU), compilado e gravado em 02/12/2026. Inclui rotas continuas emocionais, busca de obstaculos, manuseio e Wi-Fi com dois perfis. A mente Python no mesmo repositorio executa motivacao e deliberacao. O firmware nao se move autonomamente sem a concessao da mente.

## Instalacao nova do GitHub

### Atalho para o SENAI

Extraia o ZIP inteiro e abra `ABRIR_LAYLAY_CORPO.cmd` na raiz. Feche qualquer
outra Laylay e monitor serial primeiro. Na primeira vez, importe
`corpo_wifi.json` por pendrive ou faca o pareamento com o ESP32 pela USB.
Um pareamento novo gera uma chave nova: outras instalacoes precisam dessa
mesma chave. O atalho oferece guardar o pareamento em
`%LOCALAPPDATA%/Laylay/corpo/corpo_wifi.json` para futuras extracoes, somente
se voce autorizar. Nao salve em contas compartilhadas. Para trocar a rede
sem trocar a chave, importe o pareamento existente e use a opcao de
configurar a rede pela USB. A rede precisa permitir comunicacao local;
no SENAI, caso ela bloqueie a comunicacao, use uma rede local autorizada.

### Preparacao manual (alternativa)


Na raiz do projeto, com a Laylay fechada:

```powershell
powershell -ExecutionPolicy Bypass -File .\empacotamento\iniciar_codigo.ps1 -SomentePreparar -Corpo -Explorar
```

Isso instala as dependencias e prepara o perfil local exploracao_chao, PWM 170-255, Wi-Fi explicito e companhia/passeio ao iniciar. Nao abre a Laylay nem aciona motores. Omita -Explorar para manter os passeios desativados. A configuracao de modelo existente e preservada.

Conecte a placa por USB e execute o configurador com o mesmo Python:
```powershell
& "$env:LOCALAPPDATA\Laylay\python314\Scripts\python.exe" -m scripts.configurar_corpo_wifi
```
Confirme a rede de 2,4 GHz e o pareamento. O arquivo memoria/corpo_wifi.json e privado e local. Nao copie credenciais para o Git. Se estiver usando a mesma placa ja pareada, prefira copiar privadamente o arquivo memoria/corpo_wifi.json da instalacao funcional, sem publica-lo. Se a rede mudou, use o configurador USB apos essa copia para reutilizar o token. Sem o arquivo anterior, um novo pareamento pode mudar a chave da placa; nesse caso atualize tambem as outras instalacoes por meio de copia privada. Veja ../WIFI.md.

Desconecte o USB, ligue a bateria e abra:
```powershell
powershell -ExecutionPolicy Bypass -File .\empacotamento\iniciar_codigo.ps1
```
A concessao ainda exige sessao autenticada, sensores e IMU em condicoes seguras. Pare a companhia antes de manusear o robo. O sensor inferior esta desativado: use piso plano longe de degraus e bordas.

## Firmware

Se a mesma placa ja possui o firmware emocional desta versao, nao precisa regravar. Para restaurar em uma placa ja preparada com a mesma tabela de particoes, use esptool 5.x, com a Laylay fechada, rodas sem contato com o chao e porta COM correta. Confira o SHA-256 em manifesto.json e a tabela antes de gravar:

```powershell
Get-FileHash .\firmware\rosto_laylay\distribuicao\rosto_laylay.ino.bin
python -m esptool --chip esp32c3 --port COM4 verify-flash 0x8000 .\firmware\rosto_laylay\distribuicao\rosto_laylay.ino.partitions.bin
# Somente se verify-flash confirmar correspondencia:
python -m esptool --chip esp32c3 --port COM4 --baud 460800 write-flash 0x10000 .\firmware\rosto_laylay\distribuicao\rosto_laylay.ino.bin
```

Nao use erase-flash nem grave a tabela de particoes para atualizar o corpo existente. A imagem e somente app0 e nao inclui a NVS. Em placa virgem ou montagem diferente, compile e grave pelo Arduino CLI com o perfil do manifesto; confirme calibracao e pinagem antes de usar. Nao trate PWM como velocidade medida.

## Recompilar

Instale o core ESP32 3.3.11 e as bibliotecas/versoes do manifesto. Da raiz do repo:
```powershell
$m = Get-Content .\firmware\rosto_laylay\distribuicao\manifesto.json -Raw | ConvertFrom-Json
arduino-cli compile --fqbn $m.fqbn --build-property $m.build_property --output-dir .\build\corpo .\firmware\rosto_laylay
```

O binario distribuido corresponde ao commit indicado no manifesto; os flags sao parte indispensavel da montagem. Compilar somente o .ino com defaults pode desativar sensores, motores e IMU. Nao ha firmware merged com dados pessoais, nem senhas publicadas.
