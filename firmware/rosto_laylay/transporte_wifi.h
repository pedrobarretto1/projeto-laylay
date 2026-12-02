#pragma once
#include <cstdarg>

#ifndef LAYLAY_WIFI
#ifdef ARDUINO_ARCH_ESP32
#define LAYLAY_WIFI 1
#else
#define LAYLAY_WIFI 0
#endif
#endif
#if LAYLAY_WIFI
#include <atomic>
#include <WiFi.h>
#include <Preferences.h>
#include <ESPmDNS.h>
#include <lwip/sockets.h>
#include <fcntl.h>
#include <errno.h>
#include <esp_random.h>
#include <mbedtls/md.h>
#endif

// Um endpoint controla a sessão; conexão/autenticação não autorizam movimento.
enum class OrigemControle { NENHUMA, USB, TCP, BLE };
#if defined(LAYLAY_BLE) && LAYLAY_BLE
bool enfileirarRespostaBle(const char *texto);
#endif
OrigemControle donoControle = OrigemControle::NENHUMA;
OrigemControle origemEmProcessamento = OrigemControle::NENHUMA;
constexpr uint16_t PORTA_WIFI = 8765;
struct ConfigWifi {
  uint32_t versao;
  char ssid[33], senha[64], token[65];
};
ConfigWifi configWifi = {};
struct PerfisWifi {
  uint32_t versao, total, preferido;
  ConfigWifi redes[2];
};
PerfisWifi perfisWifi = {};
uint32_t indiceWifi = 0, inicioProvisionamentoWifi = 0;
bool provisionandoWifi = false;
// Configuração independente: preservar o formato NVS existente de credenciais.
struct ConfigIpWifi {
  uint32_t versao, ip, gateway, mascara;
  char ssid[33];
};
ConfigIpWifi configIpWifi = {};
bool ipFixoDaRede() {
  return configIpWifi.versao == 1 && !strcmp(configIpWifi.ssid, configWifi.ssid);
}
bool lerIpv4Wifi(const char *texto, uint32_t &valor) {
  valor = 0;
  for (int parte = 0; parte < 4; ++parte) {
    unsigned numero = 0, digitos = 0;
    while (*texto >= '0' && *texto <= '9') {
      numero = numero * 10 + unsigned(*texto++ - '0');
      if (++digitos > 3 || numero > 255) return false;
    }
    if (!digitos || (parte < 3 ? *texto++ != '.' : *texto != 0)) return false;
    valor = (valor << 8) | numero;
  }
  return true;
}
bool configIpWifiValida(const ConfigIpWifi &config) {
  if (config.versao == 0) return true; // DHCP explícito.
  uint32_t hosts = ~config.mascara;
  auto hostValido = [hosts](uint32_t ip) {
    unsigned primeiro = ip >> 24;
    return primeiro > 0 && primeiro < 224 && primeiro != 127
        && (ip & hosts) != 0 && (ip & hosts) != hosts;
  };
  return config.versao == 1 && memchr(config.ssid, 0, sizeof(config.ssid)) && config.ssid[0]
      && config.mascara && hosts >= 3 && !(hosts & (hosts + 1))
      && hostValido(config.ip) && hostValido(config.gateway) && config.ip != config.gateway
      && (config.ip & config.mascara) == (config.gateway & config.mascara);
}
bool salvarConfigIpWifi(const ConfigIpWifi &config) {
#if LAYLAY_WIFI
  Preferences preferencias;
  if (!preferencias.begin("laylay-wifi", false)) return false;
  bool salvo = preferencias.putBytes("endereco", &config, sizeof(config)) == sizeof(config);
  preferencias.end(); return salvo;
#else
  (void)config; return true;
#endif
}
bool wifiConfigurado = false, wifiConectado = false, wifiConectando = false;
bool tcpAutenticado = false, tcpClientePresente = false, tcpTinhaSessao = false;
char linhaTcp[128], saidaTcp[1024];
size_t tamanhoLinhaTcp = 0, tamanhoSaidaTcp = 0;
uint32_t inicioClienteTcp = 0, inicioSaidaTcp = 0, ultimaTentativaWifi = 0;
bool tentativaWifiIniciada = false;
#if LAYLAY_WIFI
int servidorFd = -1, clienteFd = -1;
bool mdnsIniciado = false;
char nonceClienteWifi[33] = "", nonceServidorWifi[33] = "";
std::atomic<unsigned int> motivoDesconexaoWifi{0};
// Diagnostic scan of the configured SSID only, with no session or motor.
enum class EstadoSondaWifi { OCIOSA, PREPARANDO, BUSCANDO, PRONTA, AUSENTE, FALHA };
EstadoSondaWifi sondaWifi = EstadoSondaWifi::OCIOSA;
uint32_t inicioSondaWifi = 0;
int32_t sondaRssi = -127, sondaCanal = 0, sondaAuth = -1;
bool sondaWifiAtiva() {
  return sondaWifi == EstadoSondaWifi::PREPARANDO || sondaWifi == EstadoSondaWifi::BUSCANDO;
}
#endif

void invalidarSessao();
void atualizarMotor(uint32_t agora);
bool motorEmUso();
bool sessaoTcpExpirada();
void processarLinha(const char *entrada, OrigemControle origem = OrigemControle::USB);

void fecharClienteWifi() {
  if (donoControle == OrigemControle::TCP) invalidarSessao();
#if LAYLAY_WIFI
  if (clienteFd >= 0) { close(clienteFd); clienteFd = -1; }
  nonceClienteWifi[0] = nonceServidorWifi[0] = 0;
#endif
  tcpAutenticado = tcpClientePresente = tcpTinhaSessao = false;
  tamanhoLinhaTcp = tamanhoSaidaTcp = 0;
}

bool enfileirarRespostaWifi(const char *texto) {
  size_t tamanho = strlen(texto);
  if (!tcpClientePresente || tamanho > sizeof(saidaTcp) - tamanhoSaidaTcp) {
    fecharClienteWifi(); return false;
  }
  if (!tamanhoSaidaTcp) inicioSaidaTcp = millis();
  memcpy(saidaTcp + tamanhoSaidaTcp, texto, tamanho); tamanhoSaidaTcp += tamanho;
  return true;
}

void responder(const char *formato, ...) {
  char texto[256]; va_list args; va_start(args, formato);
  int tamanho = vsnprintf(texto, sizeof(texto), formato, args); va_end(args);
  OrigemControle destino = origemEmProcessamento != OrigemControle::NENHUMA
                         ? origemEmProcessamento : donoControle;
  if (tamanho < 0 || size_t(tamanho) >= sizeof(texto)) {
    if (destino == OrigemControle::TCP) fecharClienteWifi();
    return;
  }
  if (destino == OrigemControle::TCP) enfileirarRespostaWifi(texto);
#if defined(LAYLAY_BLE) && LAYLAY_BLE
  else if (destino == OrigemControle::BLE) enfileirarRespostaBle(texto);
#endif
  else Serial.printf("%s", texto);
}
void responderLinha(const char *texto) { responder("%s\n", texto); }
struct EscopoOrigem {
  OrigemControle anterior;
  explicit EscopoOrigem(OrigemControle origem) : anterior(origemEmProcessamento) { origemEmProcessamento = origem; }
  ~EscopoOrigem() { origemEmProcessamento = anterior; }
};

int valorHex(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}
bool tokenWifiValido(const char *token) {
  if (strlen(token) != 64) return false;
  for (size_t i = 0; i < 64; ++i) if (valorHex(token[i]) < 0) return false;
  return true;
}
bool decodificarHexWifi(const char *hex, char *destino, size_t capacidade, bool vazio) {
  if (vazio && !strcmp(hex, "-")) { destino[0] = 0; return true; }
  size_t tamanho = strlen(hex);
  if (!tamanho || tamanho % 2 || tamanho / 2 >= capacidade) return false;
  for (size_t i = 0; i < tamanho / 2; ++i) {
    int a = valorHex(hex[i * 2]), b = valorHex(hex[i * 2 + 1]);
    if (a < 0 || b < 0 || !(a * 16 + b)) return false;
    destino[i] = char(a * 16 + b);
  }
  destino[tamanho / 2] = 0; return true;
}
bool configWifiValida(const ConfigWifi &config) {
  return config.versao == 1 && memchr(config.ssid, 0, sizeof(config.ssid))
      && config.ssid[0] && memchr(config.senha, 0, sizeof(config.senha))
      && memchr(config.token, 0, sizeof(config.token)) && tokenWifiValido(config.token);
}
bool perfisWifiValidos(const PerfisWifi &perfis) {
  if (perfis.versao != 1 || perfis.total < 1 || perfis.total > 2
      || perfis.preferido >= perfis.total || !configWifiValida(perfis.redes[0])) return false;
  return perfis.total == 1 || (configWifiValida(perfis.redes[1])
      && strcmp(perfis.redes[0].ssid, perfis.redes[1].ssid)
      && !strcmp(perfis.redes[0].token, perfis.redes[1].token));
}
void selecionarPerfilWifi(uint32_t indice) {
  indiceWifi = indice;
  configWifi = perfisWifi.redes[indice];
  wifiConfigurado = true;
}
bool salvarPerfisWifi(const PerfisWifi &perfis) {
#if LAYLAY_WIFI
  Preferences preferencias;
  if (!preferencias.begin("laylay-wifi", false)) return false;
  bool salvo = preferencias.putBytes("redes", &perfis, sizeof(perfis)) == sizeof(perfis);
  preferencias.end(); return salvo;
#else
  (void)perfis; return true; // Porta de persistência ausente somente no host.
#endif
}
void carregarConfigWifi() {
#if LAYLAY_WIFI
  Preferences preferencias;
  if (!preferencias.begin("laylay-wifi", true)) return;
  PerfisWifi salvos = {};
  if (preferencias.getBytesLength("redes") == sizeof(salvos)
      && preferencias.getBytes("redes", &salvos, sizeof(salvos)) == sizeof(salvos)
      && perfisWifiValidos(salvos)) {
    perfisWifi = salvos;
    selecionarPerfilWifi(salvos.preferido);
  } else {
    ConfigWifi legado = {};
    if (preferencias.getBytesLength("rede") == sizeof(legado)
        && preferencias.getBytes("rede", &legado, sizeof(legado)) == sizeof(legado)
        && configWifiValida(legado)) {
      perfisWifi = {1, 1, 0, {legado, {}}};
      selecionarPerfilWifi(0);
    }
  }
  ConfigIpWifi endereco = {};
  if (preferencias.getBytesLength("endereco") == sizeof(endereco)
      && preferencias.getBytes("endereco", &endereco, sizeof(endereco)) == sizeof(endereco)
      && configIpWifiValida(endereco)) configIpWifi = endereco;
  preferencias.end();
#endif
}
bool alternarPerfilWifiNaRetentativa(uint32_t agora) {
  // O configurador USB observa por 65 s e deve receber o IP apenas da rede solicitada.
  if (provisionandoWifi && agora - inicioProvisionamentoWifi < 70000) return false;
  provisionandoWifi = false;
  if (perfisWifi.total < 2 || !tentativaWifiIniciada) return false;
  selecionarPerfilWifi((indiceWifi + 1) % perfisWifi.total);
  return true;
}
void reiniciarWifi() {
  invalidarSessao(); fecharClienteWifi();
#if LAYLAY_WIFI
  if (servidorFd >= 0) { close(servidorFd); servidorFd = -1; }
  if (mdnsIniciado) { MDNS.end(); mdnsIniciado = false; }
  WiFi.disconnect(false, false);
#endif
  wifiConectado = wifiConectando = tentativaWifiIniciada = false;
}
bool separarCamposWifi(const char *entrada, char *pacote, size_t capacidade, char **campos, int total) {
  if (strlen(entrada) >= capacidade) return false;
  strcpy(pacote, entrada); char *cursor = pacote;
  for (int i = 0; i < total; ++i) {
    while (*cursor && isspace(static_cast<unsigned char>(*cursor))) ++cursor;
    if (!*cursor) return false;
    campos[i] = cursor;
    while (*cursor && !isspace(static_cast<unsigned char>(*cursor))) ++cursor;
    if (*cursor) *cursor++ = 0;
  }
  while (*cursor && isspace(static_cast<unsigned char>(*cursor))) ++cursor;
  return !*cursor;
}
bool processarConfiguracaoWifi(const char *entrada, OrigemControle origem) {
  if (!strcmp(entrada, "WIFI_SCAN 1") || !strcmp(entrada, "WIFI_SCAN_STATUS 1")) {
    if (origem != OrigemControle::USB) { responderLinha("ERROR 1 WIFI_SCAN_USB"); return true; }
#if LAYLAY_WIFI
    if (!strcmp(entrada, "WIFI_SCAN 1")) {
      if (!wifiConfigurado) { responderLinha("WIFI_SCAN 1 UNCONFIGURED"); return true; }
      if (sondaWifiAtiva() || motorEmUso() || donoControle != OrigemControle::NENHUMA
          || WiFi.status() == WL_CONNECTED || tcpClientePresente) {
        responderLinha("WIFI_SCAN 1 BUSY"); return true;
      }
      WiFi.disconnect(false, false);
      sondaWifi = EstadoSondaWifi::PREPARANDO; inicioSondaWifi = millis();
      sondaRssi = -127; sondaCanal = 0; sondaAuth = -1;
    }
    switch (sondaWifi) {
      case EstadoSondaWifi::PREPARANDO: case EstadoSondaWifi::BUSCANDO:
        responderLinha("WIFI_SCAN 1 RUNNING"); break;
      case EstadoSondaWifi::PRONTA:
        responder("WIFI_SCAN 1 FOUND RSSI %ld CHANNEL %ld AUTH %ld\n", (long)sondaRssi, (long)sondaCanal, (long)sondaAuth); break;
      case EstadoSondaWifi::AUSENTE: responderLinha("WIFI_SCAN 1 NOT_FOUND"); break;
      case EstadoSondaWifi::FALHA: responderLinha("WIFI_SCAN 1 FAILED"); break;
      default: responderLinha("WIFI_SCAN 1 IDLE"); break;
    }
#else
    responderLinha("WIFI_SCAN 1 DISABLED");
#endif
    return true;
  }
#if LAYLAY_WIFI
  if (sondaWifiAtiva() && (!strncmp(entrada, "WIFI_CONFIG", 11)
      || (!strncmp(entrada, "WIFI_IP ", 8)))) {
    responderLinha("ERROR 1 WIFI_SCAN_BUSY"); return true;
  }
#endif
  if (!strcmp(entrada, "WIFI_IP_STATUS 1") && origem == OrigemControle::USB) {
    if (!ipFixoDaRede()) responderLinha("WIFI_IP_STATUS 1 DHCP");
    else {
      auto &c = configIpWifi;
      responder("WIFI_IP_STATUS 1 STATIC %u.%u.%u.%u %u.%u.%u.%u %u.%u.%u.%u\n",
        unsigned(c.ip >> 24), unsigned((c.ip >> 16) & 255), unsigned((c.ip >> 8) & 255), unsigned(c.ip & 255),
        unsigned(c.gateway >> 24), unsigned((c.gateway >> 16) & 255), unsigned((c.gateway >> 8) & 255), unsigned(c.gateway & 255),
        unsigned(c.mascara >> 24), unsigned((c.mascara >> 16) & 255), unsigned((c.mascara >> 8) & 255), unsigned(c.mascara & 255));
    }
    return true;
  }
  if (!strncmp(entrada, "WIFI_IP", 7)) {
    ConfigIpWifi candidata = {};
    char pacote[128]; char *campos[5];
    bool dhcp = !strcmp(entrada, "WIFI_IP 1 DHCP");
    bool valido = origem == OrigemControle::USB && wifiConfigurado;
    if (valido && !dhcp) {
      candidata.versao = 1; strcpy(candidata.ssid, configWifi.ssid);
      valido = separarCamposWifi(entrada, pacote, sizeof(pacote), campos, 5)
          && !strcmp(campos[0], "WIFI_IP") && !strcmp(campos[1], "1")
          && lerIpv4Wifi(campos[2], candidata.ip) && lerIpv4Wifi(campos[3], candidata.gateway)
          && lerIpv4Wifi(campos[4], candidata.mascara) && configIpWifiValida(candidata);
    }
    if (!valido) { responderLinha("ERROR 1 WIFI_IP_INVALIDO"); return true; }
    reiniciarWifi(); // Cortar sessão/tração antes da escrita e da nova associação.
    if (!salvarConfigIpWifi(candidata)) { responderLinha("ERROR 1 WIFI_PERSISTENCIA"); return true; }
    configIpWifi = candidata; responderLinha("WIFI_IP_CONFIGURED 1"); return true;
  }
  if (!strcmp(entrada, "WIFI_DIAG 1") && origem == OrigemControle::USB) {
#if LAYLAY_WIFI
    responder("WIFI_DIAG 1 STATUS %u REASON %u\n", unsigned(WiFi.status()), motivoDesconexaoWifi.load());
#else
    responderLinha("WIFI_DIAG 1 STATUS 0 REASON 0");
#endif
    return true;
  }
  if (!strncmp(entrada, "WIFI_STATUS", 11)) {
    if (origem != OrigemControle::USB || strcmp(entrada, "WIFI_STATUS 1")) {
      responderLinha("ERROR 1 WIFI_COMANDO_INVALIDO"); return true;
    }
    if (!wifiConfigurado) responderLinha("WIFI_STATUS 1 UNCONFIGURED");
    else if (wifiConectado) {
#if LAYLAY_WIFI
      auto ip = WiFi.localIP();
      responder("WIFI_STATUS 1 CONNECTED %u.%u.%u.%u %u\n", ip[0], ip[1], ip[2], ip[3], PORTA_WIFI);
#else
      responder("WIFI_STATUS 1 CONNECTED 127.0.0.1 %u\n", PORTA_WIFI);
#endif
    } else responderLinha(wifiConectando ? "WIFI_STATUS 1 CONNECTING" : "WIFI_STATUS 1 DISCONNECTED");
    return true;
  }
  if (strncmp(entrada, "WIFI_CONFIG", 11)) return false;
  char pacote[384]; char *campos[5]; ConfigWifi candidata = {};
  if (origem != OrigemControle::USB || !separarCamposWifi(entrada, pacote, sizeof(pacote), campos, 5)
      || strcmp(campos[0], "WIFI_CONFIG") || strcmp(campos[1], "1")
      || !decodificarHexWifi(campos[2], candidata.ssid, sizeof(candidata.ssid), false)
      || !decodificarHexWifi(campos[3], candidata.senha, sizeof(candidata.senha), true)
      || !tokenWifiValido(campos[4])) {
    responderLinha("ERROR 1 WIFI_CONFIG_INVALIDA"); return true;
  }
  candidata.versao = 1;
  for (size_t i = 0; i < 64; ++i) candidata.token[i] = "0123456789abcdef"[valorHex(campos[4][i])];
  PerfisWifi novos = perfisWifi;
  uint32_t indice = 0;
  while (indice < novos.total && strcmp(novos.redes[indice].ssid, candidata.ssid)) ++indice;
  if (indice == 2) { responderLinha("ERROR 1 WIFI_PERFIS_CHEIOS"); return true; }
  novos.versao = 1;
  if (indice == novos.total) ++novos.total;
  novos.preferido = indice;
  novos.redes[indice] = candidata;
  // O token autentica o corpo em qualquer rede, inclusive após troca explícita pela USB.
  for (uint32_t i = 0; i < novos.total; ++i)
    memcpy(novos.redes[i].token, candidata.token, sizeof(candidata.token));
  // Provisionamento é operação local USB; nunca ocorre com ponte energizada.
  reiniciarWifi();
  if (!salvarPerfisWifi(novos)) { responderLinha("ERROR 1 WIFI_PERSISTENCIA"); return true; }
  perfisWifi = novos;
  selecionarPerfilWifi(indice);
  inicioProvisionamentoWifi = millis();
  provisionandoWifi = true;
  responderLinha("WIFI_CONFIGURED 1"); return true;
}

#if LAYLAY_WIFI
void hexDescobertaWifi(const uint8_t *bytes, size_t tamanho, char *saida) {
  constexpr char digitos[] = "0123456789abcdef";
  for (size_t i = 0; i < tamanho; ++i) {
    saida[2*i] = digitos[bytes[i] >> 4];
    saida[2*i+1] = digitos[bytes[i] & 15];
  }
  saida[2*tamanho] = 0;
}

bool provaDescobertaWifi(char papel, char *saida) {
  char mensagem[80];
  snprintf(mensagem, sizeof(mensagem), "WIFI:%c:%s:%s", papel, nonceClienteWifi, nonceServidorWifi);
  uint8_t hash[32];
  if (mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256),
      reinterpret_cast<const uint8_t *>(configWifi.token), 64,
      reinterpret_cast<const uint8_t *>(mensagem), strlen(mensagem), hash)) return false;
  hexDescobertaWifi(hash, sizeof(hash), saida);
  return true;
}
#endif

void processarLinhaTcp(const char *entrada) {
  if (!tcpClientePresente) return;
  if (!tcpAutenticado) {
#if LAYLAY_WIFI
    if (wifiConfigurado && !nonceClienteWifi[0] && !strncmp(entrada, "WIFI_HELLO 1 ", 13)
        && strlen(entrada+13)==32 && strspn(entrada+13,"0123456789abcdef")==32) {
      strcpy(nonceClienteWifi, entrada+13);
      uint8_t bytes[16];
      esp_fill_random(bytes, sizeof(bytes));
      hexDescobertaWifi(bytes, sizeof(bytes), nonceServidorWifi);
      char prova[65], resposta[116];
      if (!provaDescobertaWifi('S', prova)) { fecharClienteWifi(); return; }
      snprintf(resposta, sizeof(resposta), "WIFI_CHALLENGE 1 %s %s\n", nonceServidorWifi, prova);
      enfileirarRespostaWifi(resposta);
      return;
    }
    if (nonceClienteWifi[0]) {
      char prova[65];
      if (strncmp(entrada, "WIFI_AUTH 1 ", 12) || strlen(entrada+12)!=64
          || !provaDescobertaWifi('C', prova)) { fecharClienteWifi(); return; }
      unsigned diferenca=0;
      for (size_t i=0; i<64; ++i) diferenca |= unsigned(entrada[12+i]^prova[i]);
      if (diferenca) { fecharClienteWifi(); return; }
      tcpAutenticado = true;
      inicioClienteTcp = millis();
      enfileirarRespostaWifi("AUTH_OK 1\n");
      return;
    }
#endif
    char pacote[128]; char *campos[3];
    bool valido = wifiConfigurado && separarCamposWifi(entrada, pacote, sizeof(pacote), campos, 3)
               && !strcmp(campos[0], "AUTH") && !strcmp(campos[1], "1") && tokenWifiValido(campos[2]);
    unsigned int diferenca = 0;
    if (valido) for (size_t i = 0; i < 64; ++i) diferenca |= valorHex(campos[2][i]) ^ valorHex(configWifi.token[i]);
    if (!valido || diferenca) { fecharClienteWifi(); return; }
    tcpAutenticado = true; inicioClienteTcp = millis(); enfileirarRespostaWifi("AUTH_OK 1\n"); return;
  }
  if (!strncmp(entrada, "AUTH", 4) || !strncmp(entrada, "WIFI_", 5)
      || !strncmp(entrada, "DEMO", 4)) { fecharClienteWifi(); return; }
  processarLinha(entrada, OrigemControle::TCP);
}

bool receberByteWifi(char c) {
  if (c == '\r') return true;
  if (c == '\n') {
    linhaTcp[tamanhoLinhaTcp] = 0;
    atualizarMotor(millis()); processarLinhaTcp(linhaTcp); tamanhoLinhaTcp = 0;
    return tcpClientePresente;
  }
  if (!c || tamanhoLinhaTcp >= sizeof(linhaTcp) - 1) { fecharClienteWifi(); return false; }
  linhaTcp[tamanhoLinhaTcp++] = c; return true;
}
void atualizarPrazoWifi() {
  uint32_t agora = millis();
  if (tcpClientePresente && (((!tcpAutenticado || !tcpTinhaSessao) && agora - inicioClienteTcp >= 5000)
      || (tcpTinhaSessao && sessaoTcpExpirada())
      || (tamanhoSaidaTcp && agora - inicioSaidaTcp >= 100))) fecharClienteWifi();
}

void atualizarWifi() {
  atualizarPrazoWifi();
#if LAYLAY_WIFI
  if (!wifiConfigurado) return;
  if (sondaWifiAtiva()) {
    if (sondaWifi == EstadoSondaWifi::PREPARANDO) {
      if (donoControle != OrigemControle::NENHUMA || motorEmUso()) {
        sondaWifi = EstadoSondaWifi::FALHA;
      } else if (millis() - inicioSondaWifi >= 500) {
        WiFi.mode(WIFI_STA);
        WiFi.scanDelete();
        int16_t resultado = WiFi.scanNetworks(true, true, false, 120, 0, configWifi.ssid);
        sondaWifi = resultado == WIFI_SCAN_RUNNING ? EstadoSondaWifi::BUSCANDO : EstadoSondaWifi::FALHA;
        inicioSondaWifi = millis();
      }
    } else {
      int16_t total = WiFi.scanComplete();
      if (total >= 0) {
        for (int i = 0; i < total && i < 256; ++i) {
          if (WiFi.SSID(i) == configWifi.ssid && (sondaCanal == 0 || WiFi.RSSI(i) > sondaRssi)) {
            sondaRssi = WiFi.RSSI(i); sondaCanal = WiFi.channel(i); sondaAuth = WiFi.encryptionType(i);
          }
        }
        sondaWifi = sondaCanal ? EstadoSondaWifi::PRONTA : EstadoSondaWifi::AUSENTE;
        WiFi.scanDelete();
      } else if (total != WIFI_SCAN_RUNNING || millis() - inicioSondaWifi >= 15000) {
        sondaWifi = EstadoSondaWifi::FALHA;
      }
    }
    if (!sondaWifiAtiva()) { tentativaWifiIniciada = false; wifiConectando = false; }
    return;
  }
  bool conectadoAgora = WiFi.status() == WL_CONNECTED && WiFi.SSID() == configWifi.ssid;
  if (!conectadoAgora) {
    if (wifiConectado) {
      tentativaWifiIniciada = false;
      fecharClienteWifi();
      if (servidorFd >= 0) { close(servidorFd); servidorFd = -1; }
      if (mdnsIniciado) { MDNS.end(); mdnsIniciado = false; }
    }
    wifiConectado = false;
    uint32_t agora = millis();
    if (!tentativaWifiIniciada || agora - ultimaTentativaWifi >= 15000) {
      // Inicialização da pilha nunca compete com um pulso. USB permanece utilizável.
      if (motorEmUso()) return;
      if (alternarPerfilWifiNaRetentativa(agora)) WiFi.disconnect(false, false);
      ultimaTentativaWifi = agora; tentativaWifiIniciada = wifiConectando = true;
      WiFi.mode(WIFI_STA); WiFi.setHostname("laylay-corpo"); WiFi.setAutoReconnect(false);
      auto ipv4 = [](uint32_t valor) {
        return IPAddress(valor >> 24, (valor >> 16) & 255, (valor >> 8) & 255, valor & 255);
      };
      // Sem fallback silencioso para DHCP se o IP fixo não puder ser aplicado.
      bool enderecoAplicado = ipFixoDaRede()
        ? WiFi.config(ipv4(configIpWifi.ip), ipv4(configIpWifi.gateway), ipv4(configIpWifi.mascara))
        : WiFi.config(IPAddress(0, 0, 0, 0), IPAddress(0, 0, 0, 0), IPAddress(0, 0, 0, 0));
      if (!enderecoAplicado) { wifiConectando = false; return; }
      WiFi.begin(configWifi.ssid, configWifi.senha);
#if defined(LAYLAY_WIFI_POTENCIA_BAIXA) && LAYLAY_WIFI_POTENCIA_BAIXA == 1
      // Perfil experimental da Super Mini: comparar associação com potência menor.
      WiFi.setTxPower(WIFI_POWER_8_5dBm);
#endif
    }
    return;
  }
  wifiConectado = true; wifiConectando = false;
  if (servidorFd < 0) {
    if (motorEmUso()) return;
    servidorFd = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (servidorFd < 0) return;
    int reuse = 1; setsockopt(servidorFd, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof(reuse));
    sockaddr_in enderecoWifi = {}; enderecoWifi.sin_family = AF_INET;
    enderecoWifi.sin_port = htons(PORTA_WIFI); enderecoWifi.sin_addr.s_addr = htonl(INADDR_ANY);
    if (fcntl(servidorFd, F_SETFL, O_NONBLOCK) < 0 || bind(servidorFd, reinterpret_cast<sockaddr *>(&enderecoWifi), sizeof(enderecoWifi)) < 0
        || listen(servidorFd, 1) < 0) { close(servidorFd); servidorFd = -1; return; }
    // mDNS não participa de execução/receipt e é opcional para descoberta.
    if (!mdnsIniciado && MDNS.begin("laylay-corpo")) { mdnsIniciado = true; MDNS.addService("laylay-corpo", "tcp", PORTA_WIFI); }
  }
  if (clienteFd < 0) {
    clienteFd = accept(servidorFd, nullptr, nullptr);
    if (clienteFd < 0) return;
    if (fcntl(clienteFd, F_SETFL, O_NONBLOCK) < 0) { fecharClienteWifi(); return; }
    tcpClientePresente = true; inicioClienteTcp = millis();
  }
  char bytes[256]; int recebidos = recv(clienteFd, bytes, sizeof(bytes), MSG_DONTWAIT);
  if (!recebidos || (recebidos < 0 && errno != EWOULDBLOCK && errno != EAGAIN)) { fecharClienteWifi(); return; }
  for (int i = 0; i < recebidos; ++i) if (!receberByteWifi(bytes[i])) return;
  atualizarMotor(millis()); atualizarPrazoWifi();
  if (clienteFd < 0 || !tamanhoSaidaTcp) return;
  int enviados = send(clienteFd, saidaTcp, min(size_t(256), tamanhoSaidaTcp), MSG_DONTWAIT);
  if (!enviados || (enviados < 0 && errno != EWOULDBLOCK && errno != EAGAIN)) { fecharClienteWifi(); return; }
  if (enviados > 0) {
    tamanhoSaidaTcp -= enviados; memmove(saidaTcp, saidaTcp + enviados, tamanhoSaidaTcp);
  }
#endif
}

void iniciarWifi() {
#if LAYLAY_WIFI
  WiFi.onEvent([](WiFiEvent_t evento, WiFiEventInfo_t info) {
    if (evento == ARDUINO_EVENT_WIFI_STA_DISCONNECTED)
      motivoDesconexaoWifi.store(info.wifi_sta_disconnected.reason);
  });
#endif
  carregarConfigWifi();
}
