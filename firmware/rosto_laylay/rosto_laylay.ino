/* Laylay: rosto SSD1306 128x64, ESP32-C3 Super Mini, SDA=8 SCL/SCK=9.
 * DRV8833 bancada: esquerdo=GPIO1/2, direito=GPIO3/4, nSLEEP=GPIO7.
 * Biblioteca Adafruit SSD1306 (+ GFX/BusIO). Nenhum movimento automático.
 * USB CDC On Boot: Enabled. Protocolo v1 ASCII, 115200 baud.
 */
#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <math.h>
#include "fonte_terminal.h"
#include "transporte_wifi.h"
#include "pwm_motores.h"
#ifndef LAYLAY_TESTE_SOMENTE_IMU
#define LAYLAY_TESTE_SOMENTE_IMU 0
#endif
#ifndef LAYLAY_IMU
#define LAYLAY_IMU 0
#endif

// A atualização do rosto mantém tração desativada. Bancada é opt-in no build.
#ifndef LAYLAY_HABILITAR_MOTORES_BANCADA
#define LAYLAY_HABILITAR_MOTORES_BANCADA 0
#endif
// Perfil explícito e temporário de teste; o build normal conserva 500 ms.
#ifndef LAYLAY_LIMITE_MOTOR_TESTE_MS
#define LAYLAY_LIMITE_MOTOR_TESTE_MS 500
#endif
#if LAYLAY_LIMITE_MOTOR_TESTE_MS < 500 || LAYLAY_LIMITE_MOTOR_TESTE_MS > 5000
#error "Limite de bancada fora da janela 500..5000 ms"
#endif
#if LAYLAY_LIMITE_MOTOR_TESTE_MS > 500 && LAYLAY_HABILITAR_MOTORES_BANCADA != 1
#error "Janela estendida exige perfil de motores de bancada"
#endif

Adafruit_SSD1306 tela(128, 64, &Wire, -1, 400000, 400000);
constexpr int PINO_SDA = 8, PINO_SCL = 9;
// Teste em ponte opt-in: GPIO6 -> 220Ohm -> falante8Ohm -> GPIO5.
// Sem capacitor polarizado ou conexão do falante ao GND neste perfil.
#ifndef LAYLAY_SOM_PONTE
#define LAYLAY_SOM_PONTE 0
#endif
static_assert(LAYLAY_SOM_PONTE == 0 || LAYLAY_SOM_PONTE == 1, "Perfil de som invalido");
constexpr int PINO_SOM = 6;
constexpr int PINO_SOM_INV = 5;
constexpr uint32_t FREQUENCIA_BIP_HZ = 1200, DURACAO_BIP_MS = 2000;
bool bipInicioAtivo = false, bipInicioTentado = false;
bool pinosSomProntos[2] = {};
uint32_t inicioBip = 0;
uint8_t endereco = 0;
uint8_t resultadoSondaTela = 0;
char sessao[9] = "";
uint32_t sequencia = 0, ultimoPacote = 0, ttl = 3500, ultimoFrame = 0;
uint32_t proximaPiscada = 2500, inicioPiscada = 0, proximoOlhar = 1200;
int emocao = 0, nivel = 1, olharAlvo = 0;
bool falando = false, conectado = false, demonstracao = false, ackPendente = false;
bool telaInicializada = false;
bool falhaFrameI2c = false;
// Saída visual apenas. Estes campos nunca autorizam/renovam os motores.
bool atividade = false, ackAtividadePendente = false, demoHack = false;
uint32_t sequenciaAtividade = 0, ultimoPacoteAtividade = 0, ttlAtividade = 1000;
uint32_t inicioHack = 0, inicioDemoHack = 0;
float painelHack = 0;
bool glitch = false, ackGlitchPendente = false, demoGlitch = false, demoFala = false;
uint32_t sequenciaGlitch = 0, inicioGlitch = 0, ttlGlitch = 900, inicioDemoVisual = 0;
char sessaoSequenciaGlitch[9] = "";
float olhar = 0, alturaOlho = 22, larguraOlho = 24;
float inclinacaoPalpebra = 0;
bool estavaDormindo = true;
char linha[384]; // Provisionamento USB inclui SSID/senha codificados em hexadecimal.
size_t tamanhoLinha = 0;
bool descartandoLinha = false;
constexpr int PINOS_MOTOR[4] = {1, 2, 3, 4}, PINO_NSLEEP = 7;
// Mesma frequência/resolução do analogWrite no core ESP32 3.3.12 da referência.
constexpr uint32_t FREQUENCIA_MOTOR_HZ = 1000;
bool pinosMotorProntos[4] = {}, motoresProntos = false;
bool motorPendente = false, motorAtivo = false;
char sessaoSequenciaMotor[9] = "";
char sessaoSequenciaParada[9] = "";
uint32_t sequenciaParada = 0;
uint32_t sequenciaMotor = 0, inicioMotor = 0, duracaoMotor = 0;
uint32_t inicioWakeMicros = 0;
int pwmEsquerdo = 0, pwmDireito = 0;
// MOTOR 3: diagnostico de bancada, opt-in, um unico prazo absoluto.
#ifndef LAYLAY_TESTE_PARTIDA_ESCALONADA
#define LAYLAY_TESTE_PARTIDA_ESCALONADA 0
#endif
static_assert(!LAYLAY_TESTE_PARTIDA_ESCALONADA || LAYLAY_HABILITAR_MOTORES_BANCADA == 1,
              "Partida escalonada exige bancada");
constexpr uint32_t ATRASO_PARTIDA_TESTE_MS = 200;
int versaoMotor = 1;
bool ackMotorEmitido = false;
// Rota viva: um único movimento finito, sem desligar a ponte entre curvas.
constexpr uint32_t ROTA_VIVA_MAX_MS = 5000;
constexpr uint32_t ROTA_VIVA_SEM_RETORNO_MS = 1400;
// MOTOR5: concessao renovavel, nunca autorizacao eletrica permanente.
// O prazo independe de FACE: somente RKEEP correlacionado renova a tracao.
constexpr uint32_t ROTA_LEASE_MS = 2000;
uint32_t rotaRenovadaEm = 0, rotaRenovacaoSeq = 0;
constexpr bool leaseVencida(uint32_t agora, uint32_t renovada) {
  return uint32_t(agora - renovada) >= ROTA_LEASE_MS;
}
static_assert(!leaseVencida(1999,0) && leaseVencida(2000,0), "Prazo do watchdog");
static_assert(!leaseVencida(100,0xffffff00u), "Watchdog suporta overflow");
bool prazoMotorVencido(uint32_t agora) {
  return versaoMotor == 5 ? leaseVencida(agora, rotaRenovadaEm)
                         : uint32_t(agora - inicioMotor) >= duracaoMotor;
}
uint32_t rotaSemRetornoDesde = 0;
bool rotaSemRetorno = false;
bool rotaFrenteMedida(uint32_t agora);
int rotaDistanciaFrontal(uint32_t agora);
// Perfil explicito do control_display: direita 1/2, esquerda 3/4.
// Direita positiva no GPIO2, esquerda positiva no GPIO3.
// O perfil antigo permanece disponivel para outras montagens.
#ifndef LAYLAY_MAPA_CONTROL_DISPLAY
#define LAYLAY_MAPA_CONTROL_DISPLAY 0
#endif
bool rotaVivaDisponivel();
bool rotaVivaFrenteVigente(uint32_t agora);
// Cada plano alterna microacoes de locomocao sem parar a ponte.
#include "rota_emocional.h"
int rotaEmocaoAtiva=-1;
uint32_t rotaEmocaoDesde=0;
PoseRotaCuriosa rotaPoseAnterior{190,190}, rotaPoseTransicao{190,190};
uint32_t ultimoResmungoRota=0;
bool resmungouRota=false;
void pwmRotaViva(uint32_t idade, int &e, int &d) {
  if (!ackMotorEmitido) return; // O MACK ainda confirma o PWM solicitado.
  const uint32_t ciclo = versaoMotor == 5 ? idade / duracaoMotor : 0;
  const unsigned estilo = (sequenciaMotor + ciclo) % 4;
  const bool ladoInicial = pwmEsquerdo < pwmDireito ||
      (pwmEsquerdo == pwmDireito && (sequenciaMotor & 1));
  const bool espelhar = ladoInicial ^ bool(ciclo & 1);
  const int distancia = rotaDistanciaFrontal(millis());
  int baseE = pwmEsquerdo, baseD = pwmDireito;
  if (ciclo) {
    const auto anterior = poseRotaCuriosa((estilo+3)%4, !espelhar,
        duracaoMotor-1, duracaoMotor, baseE, baseD, distancia);
    baseE = anterior.e; baseD = anterior.d;
  }
  const auto pose = poseRotaCuriosa(estilo, espelhar,
      versaoMotor == 5 ? idade % duracaoMotor : idade,
      duracaoMotor, baseE, baseD, distancia);
  // Apenas a marcha renovavel ganha personalidade. O reflexo de parede,
  // polaridade, vigilancia da IMU, lease e comandos manuais nao mudam.
  if (versaoMotor == 5) {
    const bool mudou=rotaEmocaoAtiva!=emocao;
    if(mudou) {
      rotaPoseTransicao=rotaPoseAnterior;
      rotaEmocaoDesde=idade;
      rotaEmocaoAtiva=emocao;
    }
    const uint32_t idadeEmo=idade-rotaEmocaoDesde;
    const uint32_t fase=emocao==0 ? idade%duracaoMotor :
        emocao==8 ? min(idadeEmo,duracaoMotor-1) : idadeEmo%duracaoMotor;
    const unsigned estiloEmo=emocao==0 ? estilo : (sequenciaMotor+idadeEmo/duracaoMotor)%4;
    auto expressiva=poseRotaEmocional(emocao,nivel,estiloEmo,espelhar,fase,duracaoMotor,distancia);
    // Interpolate positive commands on emotion changes; deliberate full stops
    // are preserved, and the sensor caps apply even during a transition.
    if(idadeEmo<400 && expressiva.e && expressiva.d && rotaPoseTransicao.e && rotaPoseTransicao.d
        && (emocao!=0 || rotaEmocaoDesde>10)) {
      const unsigned f=rampaS(idadeEmo*1000/400);
      expressiva=limitarRotaEmocional({rotaMisturar(rotaPoseTransicao.e,expressiva.e,f),
                                      rotaMisturar(rotaPoseTransicao.d,expressiva.d,f)},distancia);
    }
    rotaPoseAnterior=expressiva;
    e=expressiva.e; d=expressiva.d;
  } else { e = pose.e; d = pose.d; }
}
// Telemetria apenas de GPIO/PWM, sem inferir corrente, torque ou rotacao.
struct TracaMotor {
  uint32_t seq=0, inicioUs=0, ultimoUs=0, esqUs=0, dirUs=0, escritas=0, totalUs=0;
  int e=0,d=0;
  char motivo[32]="NENHUM";
};
TracaMotor tracaAtual, tracasUltimas[2];
bool tracaEmCurso=false, tracaReflexo=false;
const char *motivoCorteMotor="OUTRO";
void acumularTracaMotor(uint32_t agora) {
  if (!tracaEmCurso) return;
  uint32_t delta=agora-tracaAtual.ultimoUs;
  if (tracaAtual.e) tracaAtual.esqUs+=delta;
  if (tracaAtual.d) tracaAtual.dirUs+=delta;
  tracaAtual.ultimoUs=agora;
}
void cancelarGiroMedido();
void confirmarPwmGiro();
bool atualizarGiroMedido(uint32_t agora);
bool manuseioBloqueiaMotor(uint32_t agora);
bool admitirMotorManuseio(uint32_t seq);
void interromperMotorPorManuseio();
void atualizarImuCorporal(uint32_t agora);
void atualizarReacaoManuseio(uint32_t agora);
float olharManuseio();
float olharVerticalManuseio();
float pesoOlharManuseio();
int expressaoManuseio();
int emocaoManuseioVisual();
float recuperacaoManuseioVisual(uint32_t agora);
#include "manuseio_emocional.h"
bool atualizarProtecaoCorporal(uint32_t agora);
bool admitirMovimentoProtegido(uint32_t seq);
bool reflexoProtecaoAtivo();
void cancelarProtecaoCorporal();
void reiniciarMemoriaBusca();
bool medoProtecaoCorporal(uint32_t agora);
int expressaoProtecaoCorporal(uint32_t agora);
enum class ReacaoFrontal { Neutra, Curiosa, Surpresa, Impaciente, Aliviada, Frustrada };
ReacaoFrontal expressaoFrontal();
float olharEsperaFrontal(uint32_t agora);
void atualizarSensoresDistancia(uint32_t agora);
void invalidarSessao();
void invalidarSessaoPor(const char *motivo);
void registrarPerdaSessao(const char *motivo);
void limparExpressao();
void pararSomExpressivo();
bool motorEmUso() { return motorPendente || motorAtivo; }
bool sessaoTcpExpirada() {
  if (donoControle != OrigemControle::TCP) return true;
  return conectado ? uint32_t(millis() - ultimoPacote) >= ttl
                   : uint32_t(millis() - inicioClienteTcp) >= 5000;
}

bool telaPresente() {
  if (!endereco) return false;
  Wire.beginTransmission(endereco);
  resultadoSondaTela=Wire.endTransmission();
  if (resultadoSondaTela) falhaFrameI2c=true;
  return resultadoSondaTela == 0;
}
const char *motivoFalhaTela() {
  return resultadoSondaTela==5 ? "TIMEOUT_OLED" : resultadoSondaTela==2 || resultadoSondaTela==3 ? "NACK_OLED" : "OLED";
}

void pararMotor() {
  cancelarGiroMedido();
  // Primeiro corta a ponte; falha de PWM nunca impede desligar nSLEEP.
  digitalWrite(PINO_NSLEEP, LOW);
  if (tracaEmCurso) {
    uint32_t agora=micros();
    acumularTracaMotor(agora);
    tracaAtual.totalUs=agora-tracaAtual.inicioUs;
    snprintf(tracaAtual.motivo,sizeof(tracaAtual.motivo),"%s",motivoCorteMotor);
    tracasUltimas[tracaReflexo?1:0]=tracaAtual;
    tracaEmCurso=false;
  }
  for (int i = 0; i < 4; ++i) {
    if (pinosMotorProntos[i] && !ledcWrite(PINOS_MOTOR[i], 0)) {
      ledcDetach(PINOS_MOTOR[i]); pinosMotorProntos[i] = false; motoresProntos = false;
    }
    if (!pinosMotorProntos[i]) { digitalWrite(PINOS_MOTOR[i], LOW); pinMode(PINOS_MOTOR[i], OUTPUT); }
  }
  motorPendente = motorAtivo = false; pwmEsquerdo = pwmDireito = 0;
}

void pararMotorMotivo(const char *motivo) {
  motivoCorteMotor=motivo;
  pararMotor();
  motivoCorteMotor="OUTRO";
}
void iniciarTracao(bool reflexo) {
  tracaAtual=TracaMotor{};
  tracaAtual.seq=sequenciaMotor;
  tracaAtual.inicioUs=tracaAtual.ultimoUs=micros();
  tracaEmCurso=true; tracaReflexo=reflexo;
  digitalWrite(PINO_NSLEEP,HIGH);
  inicioWakeMicros=micros(); motorPendente=true;
}
bool decimalSemSinal(const char *texto, uint32_t &valor) {
  if (!*texto) return false;
  valor = 0;
  for (; *texto; ++texto) {
    if (*texto < '0' || *texto > '9') return false;
    uint32_t digito = *texto - '0';
    if (valor > (UINT32_MAX - digito) / 10) return false;
    valor = valor * 10 + digito;
  }
  return true;
}

bool escreverPwmMotores(int esquerdo, int direito) {
  esquerdo = ajustarPwmMotor(esquerdo); direito = ajustarPwmMotor(direito);
  // Converte o sentido lógico do chassi apenas na escrita elétrica.
  const int eFio = esquerdo * LAYLAY_POLARIDADE_MOTOR_ESQUERDO;
  const int dFio = direito * LAYLAY_POLARIDADE_MOTOR_DIREITO;
#if LAYLAY_MAPA_CONTROL_DISPLAY
  int duties[4] = {max(0, -dFio), max(0, dFio), max(0, eFio), max(0, -eFio)};
#else
  int duties[4] = {max(0, eFio), max(0, -eFio), max(0, dFio), max(0, -dFio)};
#endif
  for (int i = 0; i < 4; ++i) if (!ledcWrite(PINOS_MOTOR[i], duties[i])) return false;
  if (tracaEmCurso) {
    acumularTracaMotor(micros());
    tracaAtual.e=esquerdo; tracaAtual.d=direito; ++tracaAtual.escritas;
  }
  return true;
}
// Mesmo wake e mesma aplicacao de PWM para reflexo e comando voluntario.
// Os chamadores conservam seus prazos, prioridades e guardas originais.
bool aplicarTracaoMotor(int e,int d) {
  if (!motorPendente && !motorAtivo) return false;
  if (uint32_t(micros()-inicioWakeMicros)<1000) return true;
  if (!escreverPwmMotores(e,d)) return false;
  motorPendente=false; motorAtivo=true;
  return true;
}

bool decimalPwm(const char *texto, int &valor) {
  bool negativo = *texto == '-';
  uint32_t magnitude;
  if (!decimalSemSinal(texto + (negativo ? 1 : 0), magnitude) || magnitude > 255) return false;
  valor = negativo ? -int(magnitude) : int(magnitude); return true;
}

void atualizarMotor(uint32_t agora) {
  if (manuseioBloqueiaMotor(agora)) {
    interromperMotorPorManuseio();
    reiniciarMemoriaBusca();
    if (reflexoProtecaoAtivo()) cancelarProtecaoCorporal();
    return;
  }
  if (atualizarGiroMedido(agora)) return;
  if (atualizarProtecaoCorporal(agora)) return;
  if (!motorPendente && !motorAtivo) return;
  // FACE mantém rosto apenas. Nunca renova o prazo absoluto do motor.
  if (!conectado || agora - ultimoPacote >= ttl || prazoMotorVencido(agora)) {
    pararMotorMotivo(!conectado || agora-ultimoPacote>=ttl ? "SESSAO_TTL" : versaoMotor==5 ? "ROTA_LEASE" : "PRAZO"); return;
  }
  if (!telaInicializada || !telaPresente()) {
    invalidarSessaoPor(motivoFalhaTela()); return;
  }
  agora = millis(); // Sondagem I2C também pode consumir a janela do pulso.
  if (agora - ultimoPacote >= ttl || prazoMotorVencido(agora)) {
    pararMotorMotivo(agora-ultimoPacote>=ttl ? "SESSAO_TTL" : versaoMotor==5 ? "ROTA_LEASE" : "PRAZO"); return;
  }
  if (motorAtivo || (motorPendente && uint32_t(micros()-inicioWakeMicros)>=1000)) {
    float fator = 1;
    if (versaoMotor == 2) {
      uint32_t idade = agora - inicioMotor;
      uint32_t subida = min(uint32_t(150), duracaoMotor / 4);
      uint32_t descida = min(uint32_t(220), duracaoMotor / 4);
      float fase = idade < subida ? float(idade) / subida
                  : duracaoMotor - idade < descida ? float(duracaoMotor - idade) / descida : 1;
      fator = .45f + .55f * fase * fase * (3 - 2 * fase);
    }
    int e = lroundf(pwmEsquerdo * fator), d = lroundf(pwmDireito * fator);
    if (versaoMotor == 4 || versaoMotor == 5) {
      if (!rotaVivaFrenteVigente(agora)) { pararMotorMotivo("ROTA_SENSOR"); return; }
      if (rotaFrenteMedida(agora)) {
        rotaSemRetorno = false;
      } else {
        if (!rotaSemRetorno) { rotaSemRetorno = true; rotaSemRetornoDesde = agora; }
        if (versaoMotor != 5 && uint32_t(agora - rotaSemRetornoDesde) >= ROTA_VIVA_SEM_RETORNO_MS) {
          pararMotorMotivo("ROTA_SEM_RETORNO"); return;
        }
      }
      pwmRotaViva(agora - inicioMotor, e, d);
    }
    const bool aguardandoSegundoMotor = versaoMotor == 3
        && uint32_t(agora - inicioMotor) < ATRASO_PARTIDA_TESTE_MS;
    if (aguardandoSegundoMotor) d = 0;
    if (!aplicarTracaoMotor(e, d)) {
      pararMotorMotivo("FALHA_PWM"); motoresProntos = false; responderLinha("ERROR 1 MOTOR_PWM_INDISPONIVEL"); return;
    }
    agora = millis();
    if (agora - ultimoPacote >= ttl || prazoMotorVencido(agora)) {
      pararMotorMotivo(agora-ultimoPacote>=ttl ? "SESSAO_TTL" : versaoMotor==5 ? "ROTA_LEASE" : "PRAZO"); return;
    }
    if (!ackMotorEmitido && fator == 1 && !aguardandoSegundoMotor) {
      ackMotorEmitido = true; // Confirma o alvo somente quando aplicado nos GPIOs.
      responder("MACK %d %s %lu %d %d %lu\n", versaoMotor, sessao, (unsigned long)sequenciaMotor,
                  pwmEsquerdo, pwmDireito, (unsigned long)duracaoMotor);
      confirmarPwmGiro();
    }
  }
}

bool sessaoValida(const char *s);

void limparAtividade() {
  atividade = false; ackAtividadePendente = false; sequenciaAtividade = 0;
  demoHack = false;
}

void atualizarAtividade(uint32_t agora) {
  if (atividade && (!conectado || agora - ultimoPacote >= ttl
                    || agora - ultimoPacoteAtividade >= ttlAtividade)) {
    atividade = false; ackAtividadePendente = false;
  }
}

void limparGlitch() {
  glitch = false; ackGlitchPendente = false; demoGlitch = demoFala = false;
}

void atualizarGlitch(uint32_t agora) {
  if (glitch && (!conectado || agora - ultimoPacote >= ttl || agora - inicioGlitch >= ttlGlitch)) {
    glitch = false; ackGlitchPendente = false;
  }
}

void invalidarSessao() {
  invalidarSessaoPor("TRANSPORTE");
}
void invalidarSessaoPor(const char *motivo) {
  registrarPerdaSessao(motivo);
  cancelarProtecaoCorporal();
  limparExpressao();
  pararSomExpressivo();
  pararMotorMotivo(motivo); limparAtividade(); painelHack = 0; limparGlitch();
  conectado = false; demonstracao = false; ackPendente = false;
  emocao = 0; nivel = 1; falando = false;
  sessao[0] = 0; // Reativação sempre começa por handshake e novo FACE.
  donoControle = OrigemControle::NENHUMA;
}

bool separarCampos(const char *entrada, char *pacote, size_t capacidade, char **campos, int total) {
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

#include "saude_corporal.h"

void processarAtividade(const char *entrada) {
  char pacote[128]; char *campos[6]; uint32_t seq, ativo, tempo;
  if (!separarCampos(entrada, pacote, sizeof(pacote), campos, 6)
      || strcmp(campos[0], "ACTIVITY") || strcmp(campos[1], "1")
      || !sessaoValida(campos[2]) || !decimalSemSinal(campos[3], seq) || !seq
      || !decimalSemSinal(campos[4], ativo) || ativo > 1
      || !decimalSemSinal(campos[5], tempo) || tempo < 500 || tempo > 2000) {
    responderLinha("ERROR 1 ACTIVITY_INVALIDA"); return;
  }
  uint32_t agora = millis();
  if (!conectado || !sessao[0] || strcmp(campos[2], sessao) || seq <= sequenciaAtividade
      || agora - ultimoPacote >= ttl || !telaInicializada) {
    responderLinha("ERROR 1 ACTIVITY_SEM_SESSAO"); return;
  }
  bool oledPresente = telaPresente(); agora = millis();
  if (!oledPresente || agora - ultimoPacote >= ttl) {
    invalidarSessaoPor(!oledPresente ? motivoFalhaTela() : "TTL");
    responderLinha("ERROR 1 ACTIVITY_SEM_SESSAO"); return;
  }
  if (ativo && !atividade) inicioHack = agora;
  sequenciaAtividade = seq; ultimoPacoteAtividade = agora; ttlAtividade = tempo;
  atividade = ativo; ackAtividadePendente = true;
}

void processarGlitch(const char *entrada) {
  char pacote[128]; char *campos[5]; uint32_t seq, tempo;
  if (!separarCampos(entrada, pacote, sizeof(pacote), campos, 5)
      || strcmp(campos[0], "GLITCH") || strcmp(campos[1], "1")
      || !sessaoValida(campos[2]) || !decimalSemSinal(campos[3], seq) || !seq
      || !decimalSemSinal(campos[4], tempo) || tempo < 500 || tempo > 1600) {
    responderLinha("ERROR 1 GLITCH_INVALIDO"); return;
  }
  uint32_t agora = millis();
  if (!conectado || !sessao[0] || strcmp(campos[2], sessao) || seq <= sequenciaGlitch
      || agora - ultimoPacote >= ttl || !telaInicializada) {
    responderLinha("ERROR 1 GLITCH_SEM_SESSAO"); return;
  }
  bool oledPresente = telaPresente(); agora = millis();
  if (!oledPresente || agora - ultimoPacote >= ttl) {
    invalidarSessaoPor(!oledPresente ? motivoFalhaTela() : "TTL");
    responderLinha("ERROR 1 GLITCH_SEM_SESSAO"); return;
  }
  sequenciaGlitch = seq; inicioGlitch = agora; ttlGlitch = tempo;
  glitch = true; ackGlitchPendente = true;
}

void processarCapacidade(const char *entrada, const char *nome, const char *resultado) {
  char pacote[128]; char *campos[3];
  if (!separarCampos(entrada, pacote, sizeof(pacote), campos, 3)
      || strcmp(campos[0], nome) || strcmp(campos[1], "1")
      || !sessaoValida(campos[2]) || !sessao[0] || strcmp(campos[2], sessao)
      || !telaInicializada || !telaPresente()) {
    responder("ERROR 1 %s_INVALIDAS\n", nome); return;
  }
  responder("%s 1 %s %s\n", nome, sessao, resultado);
}

#include "presenca_expressiva.h"

void processarMotor(const char *entrada) {
  // Separar tokens antes de validar: largura de sscanf pode dividir uma sessão
  // longa em sessão + sequência mesmo sem espaço e autorizar outro pacote.
  char pacote[128]; char *campos[7];
  if (strlen(entrada) >= sizeof(pacote)) { responderLinha("ERROR 1 MOTOR_INVALIDO"); return; }
  strcpy(pacote, entrada);
  char *cursor = pacote;
  for (int i = 0; i < 7; ++i) {
    while (*cursor && isspace(static_cast<unsigned char>(*cursor))) ++cursor;
    if (!*cursor) { responderLinha("ERROR 1 MOTOR_INVALIDO"); return; }
    campos[i] = cursor;
    while (*cursor && !isspace(static_cast<unsigned char>(*cursor))) ++cursor;
    if (*cursor) *cursor++ = 0;
  }
  while (*cursor && isspace(static_cast<unsigned char>(*cursor))) ++cursor;
  uint32_t seq, tempo; int esquerdo, direito;
  if (*cursor || strcmp(campos[0], "MOTOR") || (strcmp(campos[1], "1") && strcmp(campos[1], "2")
          && (!LAYLAY_TESTE_PARTIDA_ESCALONADA || strcmp(campos[1], "3"))
          && strcmp(campos[1], "4") && strcmp(campos[1], "5"))
      || !sessaoValida(campos[2]) || !decimalSemSinal(campos[3], seq) || !seq
      || !decimalPwm(campos[4], esquerdo) || !decimalPwm(campos[5], direito)
      || !decimalSemSinal(campos[6], tempo) || tempo < 50 || tempo > LAYLAY_LIMITE_MOTOR_TESTE_MS) {
    responderLinha("ERROR 1 MOTOR_INVALIDO"); return;
  }
  // Zero é desenergização, inclusive quando a correlação será rejeitada abaixo.
  bool parada = esquerdo == 0 && direito == 0;
  // Somente o pulso de diagnostico fixo; nunca ampliar a autorizacao normal.
  if (!strcmp(campos[1], "3") && !parada && (esquerdo != 200 || direito != 200 || tempo != 500)) {
    responderLinha("ERROR 1 MOTOR_INVALIDO"); return;
  }
  if ((!strcmp(campos[1], "4") || !strcmp(campos[1], "5")) && !parada &&
      (!rotaVivaDisponivel() || esquerdo < 170 || direito < 170 ||
       esquerdo > 200 || direito > 200 || tempo < 350 || tempo > ROTA_VIVA_MAX_MS ||
       !rotaVivaFrenteVigente(millis()) ||
       (!strcmp(campos[1], "4") && tempo > ROTA_VIVA_SEM_RETORNO_MS && !rotaFrenteMedida(millis())) ||
       (!strcmp(campos[1], "5") && tempo != ROTA_VIVA_MAX_MS))) {
    responderLinha("ERROR 1 ROTA_INVALIDA"); return;
  }
  if (parada) { cancelarProtecaoCorporal(); pararMotorMotivo("MOTOR_ZERO"); }
  uint32_t agora = millis();
  if (!conectado || !sessao[0] || strcmp(campos[2], sessao) || seq <= sequenciaMotor
      || agora - ultimoPacote >= ttl || !telaInicializada || !motoresProntos) {
    responderLinha("ERROR 1 MOTOR_NAO_AUTORIZADO"); return;
  }
  if (!pwmMotorNoPerfil(esquerdo) || !pwmMotorNoPerfil(direito)) {
    responderLinha("ERROR 1 MOTOR_PWM_FORA_PERFIL"); return;
  }
  if (!parada && (motorPendente || motorAtivo)) {
    if (reflexoProtecaoAtivo()) admitirMovimentoProtegido(seq);
    else responderLinha("ERROR 1 MOTOR_OCUPADO");
    return;
  }
  bool oledPresente = telaPresente();
  agora = millis(); // A consulta I2C pode ter consumido a vigência da FACE.
  if (!oledPresente || agora - ultimoPacote >= ttl) {
    invalidarSessaoPor(!oledPresente ? motivoFalhaTela() : "TTL");
    responderLinha("ERROR 1 MOTOR_NAO_AUTORIZADO"); return;
  }
  if (!parada && !admitirMotorManuseio(seq)) return;
  if (!parada && !admitirMovimentoProtegido(seq)) return;
  sequenciaMotor = seq; inicioMotor = agora; duracaoMotor = tempo;
  versaoMotor = campos[1][0] - '0'; ackMotorEmitido = false;
  rotaEmocaoAtiva=-1; rotaEmocaoDesde=0;
  rotaPoseAnterior=rotaPoseTransicao={esquerdo,direito};
  rotaSemRetorno = false;
  rotaRenovadaEm = agora; rotaRenovacaoSeq = 0;
  pwmEsquerdo = esquerdo; pwmDireito = direito;
  if (parada) {
    responder("MACK %d %s %lu 0 0 %lu\n", versaoMotor, sessao, (unsigned long)sequenciaMotor, (unsigned long)tempo);
  } else {
    // As entradas ainda estão zeradas. Wake de 1 ms acontece pelo loop.
    iniciarTracao(false);
  }
}

void processarRenovacaoRota(const char *entrada) {
  char pacote[96], *c[5]; uint32_t seq, renovacao;
  if (!separarCampos(entrada,pacote,sizeof(pacote),c,5) ||
      strcmp(c[0],"RKEEP") || strcmp(c[1],"1") || !sessaoValida(c[2]) ||
      !conectado || strcmp(c[2],sessao) || !decimalSemSinal(c[3],seq) ||
      seq != sequenciaMotor || !decimalSemSinal(c[4],renovacao) ||
      !renovacao || renovacao<=rotaRenovacaoSeq || versaoMotor!=5) {
    responderLinha("ERROR 1 RKEEP_INVALIDA"); return;
  }
  const uint32_t agora=millis();
  if (motorAtivo && !reflexoProtecaoAtivo() && prazoMotorVencido(agora))
    pararMotorMotivo("ROTA_LEASE");
  if (!motorAtivo || reflexoProtecaoAtivo() || !ackMotorEmitido ||
      uint32_t(agora-ultimoPacote)>=ttl || !telaInicializada ||
      !motoresProntos || manuseioBloqueiaMotor(agora) || !rotaVivaFrenteVigente(agora)) {
    const auto &t=tracasUltimas[0];
    const char *motivo = t.seq==seq ? t.motivo : "ROTA_GUARDA";
    responder("RSTOP 1 %s %lu %s\n",sessao,(unsigned long)seq,motivo);
    return; // jamais rearma ou altera o PWM aqui
  }
  rotaRenovacaoSeq=renovacao; rotaRenovadaEm=agora;
  responder("RACK 1 %s %lu %lu\n",sessao,(unsigned long)seq,(unsigned long)renovacao);
}

void processarParada(const char *entrada) {
  // A desenergização nunca depende da validade/correlação do pedido.
  cancelarProtecaoCorporal();
  pararMotorMotivo("STOP");
  if (!strcmp(entrada, "STOP")) { responderLinha("STOPPED 1"); return; }
  char pacote[128]; char *campos[4]; uint32_t seq;
  if (!separarCampos(entrada, pacote, sizeof(pacote), campos, 4)
      || strcmp(campos[0], "STOP") || strcmp(campos[1], "1")
      || !sessaoValida(campos[2]) || !decimalSemSinal(campos[3], seq) || !seq) {
    responderLinha("ERROR 1 STOP_INVALIDO"); return;
  }
  if (origemEmProcessamento != donoControle || !sessao[0] || strcmp(campos[2], sessao) || seq <= sequenciaParada) {
    responderLinha("ERROR 1 STOP_SEM_SESSAO"); return;
  }
  sequenciaParada = seq;
  responder("SACK 1 %s %lu\n", sessao, (unsigned long)sequenciaParada);
}

float misturar(float a, float b, float peso) { return a + (b - a) * peso; }
float aproximar(float atual, float alvo, float dt, float tempo) {
  return misturar(atual, alvo, 1 - expf(-dt / tempo));
}

// Todas as poses usam a mesma geometria. Emoção é apenas o alvo da animação.
float olhosAlegres = 0, repouso = 1, assimetriaOlhos = 0;
float repousoInicial = 1;
uint32_t inicioTransicaoSono = 0;
float rubor = 0, sobrancelhasTristes = 0, lagrima = 0;
float brilhoOlhos = 0;
float olharVertical = 0, enfaseOlhos = 0;
float velocidadeBalanco = 1.35f, amplitudeBalanco = 1.5f, amplitudeTremor = 0;
float faseBalanco = 0, faseTremor = 0, faseLagrima = 0;
uint32_t tempoAnimacao = 0;
bool animacaoIniciada = false;

void desenharZ(int x, int y, int tamanho) {
  if (tamanho < 2) return;
  tela.drawLine(x, y, x + tamanho, y, SSD1306_WHITE);
  tela.drawLine(x + tamanho, y, x, y + tamanho, SSD1306_WHITE);
  tela.drawLine(x, y + tamanho, x + tamanho, y + tamanho, SSD1306_WHITE);
}

void desenharBrilhoOlhos(int x, int y, float intensidade) {
  int raio = lroundf(2.5f * intensidade);
  if (raio < 1) return;
  tela.drawLine(x - raio, y, x + raio, y, SSD1306_WHITE);
  tela.drawLine(x, y - raio, x, y + raio, SSD1306_WHITE);
  if (raio >= 2) {
    tela.drawPixel(x - 1, y - 1, SSD1306_WHITE);
    tela.drawPixel(x + 1, y + 1, SSD1306_WHITE);
  }
}

#include "sono_vivo.h"

void desenharTerminal(uint32_t agora) {
  if (painelHack <= 0) return;
  // Suavização de entrada e saída: o rosto continua evoluindo por baixo.
  float fase = painelHack * painelHack * (3 - 2 * painelHack);
  int topo = lroundf(64 * (1 - fase));
  if (topo >= 64) return;
  for (int x = 0; x < 128; ++x) tela.drawFastVLine(x, topo, 64 - topo, SSD1306_BLACK);
  desenharTextoTerminal(tela, 2, topo + 2, "LAYLAY // TASK");
  tela.drawLine(0, topo + 11, 127, topo + 11, SSD1306_WHITE);
  uint32_t idade = agora - inicioHack;
  int giro = (idade / 120) % 4;
  if (giro == 0) tela.drawLine(117, topo + 2, 117, topo + 8, SSD1306_WHITE);
  if (giro == 1) tela.drawLine(114, topo + 2, 120, topo + 8, SSD1306_WHITE);
  if (giro == 2) tela.drawLine(114, topo + 5, 120, topo + 5, SSD1306_WHITE);
  if (giro == 3) tela.drawLine(114, topo + 8, 120, topo + 2, SSD1306_WHITE);
  static const char *const comandos[] = {
    "> LOAD TASK  0X03", "> MAP ROUTE  0XA1", "> LINK BUS   0X7F",
    "> QUEUE JOB  0X2C", "> DISPATCH   0XB0", "> WAIT ...   0X15", "> SYNC SLOT  0X09",
  };
  // Rótulos decorativos fixos: não são comandos nem resultados reais.
  uint32_t atual = idade / 420, dentro = idade % 420;
  int subida = dentro > 340 ? int((dentro - 340) * 8 / 80) : 0;
  for (int linha = 0; linha < 5; ++linha) {
    int indice = (atual % 7 + 7 - 4 + linha) % 7;
    int letras = linha == 4 ? min(21, int(dentro / 17)) : 21;
    int y = topo + 14 + linha * 8 - subida;
    desenharTextoTerminal(tela, 2, y, comandos[indice], letras, topo + 14, topo + 52);
    if (linha == 4 && dentro < 340 && (idade / 120) % 2 == 0) {
      int x = min(122, 2 + min(letras, int(strlen(comandos[indice]))) * 6);
      tela.drawLine(x, y + 6, min(127, x + 4), y + 6, SSD1306_WHITE);
    }
  }
  tela.drawLine(0, topo + 53, 127, topo + 53, SSD1306_WHITE);
  desenharTextoTerminal(tela, 2, topo + 56, "PROCESSANDO");
  // Indicador indeterminado: sem porcentagem nem promessa de conclusão.
  tela.drawLine(76, topo + 56, 124, topo + 56, SSD1306_WHITE);
  tela.drawLine(76, topo + 62, 124, topo + 62, SSD1306_WHITE);
  int deslocamento = (idade / 22) % 60 - 10;
  for (int x = max(77, 77 + deslocamento); x < min(124, 87 + deslocamento); ++x)
    tela.drawFastVLine(x, topo + 58, 3, SSD1306_WHITE);
}

float suavizarFase(float fase) { return fase * fase * (3 - 2 * fase); }

void desenharGlitch(uint32_t idade, uint32_t tempo) {
  if (idade >= tempo) return;
  float fase = idade / float(tempo);
  float forca = fase < 0.12f ? suavizarFase(fase / 0.12f)
              : fase > 0.72f ? 1 - suavizarFase((fase - 0.72f) / 0.28f) : 1;
  uint32_t quadro = idade / 42;
  if (quadro % 7 == 5 || forca < 0.05f) return; // Respiros entre falhas de sinal.
  uint8_t faixa[128];
  for (int parte = 0; parte < 3; ++parte) {
    int topo = 16 + parte * 14 + int((quadro * 3 + parte * 5) % 7);
    int sentido = ((quadro + parte) % 2) ? 1 : -1;
    int deslocamento = sentido * lroundf((3 + (quadro + parte) % 5) * forca);
    for (int y = topo; y < topo + 2 + int(quadro % 2); ++y) {
      for (int x = 0; x < 128; ++x) faixa[x] = tela.getPixel(x, y);
      for (int x = 0; x < 128; ++x) {
        int origem = x - deslocamento;
        tela.drawPixel(x, y, origem >= 0 && origem < 128 && faixa[origem] ? SSD1306_WHITE : SSD1306_BLACK);
      }
    }
  }
  // Ruído curto e localizado, sem piscar a tela inteira nem transmitir texto.
  for (int bloco = 0; bloco < lroundf(9 * forca); ++bloco) {
    int x = 16 + int((quadro * 37 + bloco * 19) % 96);
    int y = 14 + int((quadro * 13 + bloco * 7) % 42);
    tela.drawLine(x, y, x + 1 + int((quadro + bloco) % 3), y, SSD1306_WHITE);
    tela.drawLine(x + 1, y + 1, x + 4, y + 1, SSD1306_BLACK);
  }
}

void enviarFrameComProtecao() {
#if LAYLAY_PROTECAO_CORPORAL || LAYLAY_IMU
  if (!LAYLAY_IMU && !motorEmUso() && !medoProtecaoCorporal(millis())) {
    tela.display(); return; // Repouso conserva a cadência/fluidez já aprovada.
  }
  Wire.setClock(400000);
  Wire.beginTransmission(endereco); Wire.write(uint8_t(0));
  const uint8_t comandos[] = {0x22,0,7,0x21,0,127};
  Wire.write(comandos,sizeof(comandos));
  if (Wire.endTransmission()) { falhaFrameI2c=true; invalidarSessaoPor("I2C"); return; }
  auto *buffer = tela.getBuffer();
  // Um bloco leva menos de 1ms em I2C 400kHz. Entre blocos, a segurança
  // pode cortar os motores; não precisa esperar o frame de 1024 bytes.
  for (int inicio=0;inicio<1024;inicio+=32) {
    atualizarImuCorporal(millis()); atualizarReacaoManuseio(millis());
    atualizarSensoresDistancia(millis()); atualizarMotor(millis());
    Wire.beginTransmission(endereco); Wire.write(uint8_t(0x40));
    Wire.write(buffer+inicio,32);
    if (Wire.endTransmission()) { falhaFrameI2c=true; invalidarSessaoPor("I2C"); return; }
    atualizarMotor(millis());
  }
  falhaFrameI2c=false;
#else
  tela.display();
#endif
}

void renderizar(uint32_t agora) {
  // Relógio relativo conserva a fase ao trocar emoção e atravessa millis wrap.
  float dt = animacaoIniciada ? min(uint32_t(50), uint32_t(agora - tempoAnimacao)) / 1000.0f : 0;
  tempoAnimacao = agora; animacaoIniciada = true;
  bool dormindo = !conectado && !demonstracao;
  atualizarAtividade(agora);
  atualizarGlitch(agora);
  atualizarExpressao(agora);
  uint32_t idadeDemo = agora - inicioDemoVisual;
  bool demonstrandoGlitch = demoGlitch && idadeDemo % 3600 >= 900 && idadeDemo % 3600 < 1800;
  bool glitchAlvo = !dormindo && (glitch || demonstrandoGlitch);
  bool demonstrandoHack = demoHack && uint32_t(agora - inicioDemoHack) % 6000 >= 1200
                          && uint32_t(agora - inicioDemoHack) % 6000 < 4600;
  bool hackAlvo = !dormindo && (atividade || demonstrandoHack);
  if (demoHack) inicioHack = inicioDemoHack;
  // 300 ms para o percurso; curva suave aplicada à posição do painel.
  painelHack = hackAlvo ? min(1.0f, painelHack + dt / 0.3f) : max(0.0f, painelHack - dt / 0.3f);
  if (dormindo != estavaDormindo) {
    repousoInicial = repouso; inicioTransicaoSono = agora; estavaDormindo = dormindo;
  }
  // Curva quintica de ~3 s: velocidade e aceleração zeradas nas extremidades.
  float faseSono = min(1.0f, uint32_t(agora - inicioTransicaoSono) / (dormindo ? 3000.0f : 3200.0f));
  float curvaSono = faseSono * faseSono * faseSono * (faseSono * (6 * faseSono - 15) + 10);
  repouso = misturar(repousoInicial, dormindo ? 1 : 0, curvaSono);
  atualizarSonoVivo(dormindo, agora, dt);
  float ativo = 1 - repouso;
  misturaExpressao = aproximar(misturaExpressao, expressaoAtiva && !dormindo ? 1 : 0, dt, 0.18f);
  float detalhe = misturaExpressao * ativo;
  // A partitura recebida detalha a emoção causal; não infere um novo estado.
  // Entrada/saída finitas, com ênfases diferentes em cada frase de gesto.
  float frase = expressaoAtiva ? min(1.0f, uint32_t(agora - inicioExpressao) / float(ttlExpressao)) : 1;
  float envelope = expressaoAtiva ? min(1.0f, (1 - frase) * 5) : 0;
  detalhe *= envelope;
  float pulso = sinf(frase * 6.283185f) * detalhe;
  float alturaDetalhe = 0, larguraDetalhe = 0, inclinacaoDetalhe = 0;
  float alegriaDetalhe = 0, assimetriaDetalhe = 0, ruborDetalhe = 0;
  float tristezaDetalhe = 0, brilhoDetalhe = 0, verticalDetalhe = 0;
  bool medoLocal = medoProtecaoCorporal(agora) && !dormindo;
  int reacaoLocal = dormindo ? 0 : expressaoProtecaoCorporal(agora);
  bool pavorLocal = reacaoLocal==2, alertaLocal = reacaoLocal==4;
  const int reacaoManuseio = dormindo ? 0 : expressaoManuseio();
  const auto frontal = !dormindo && !reacaoManuseio && !medoLocal && !alertaLocal ? expressaoFrontal() : ReacaoFrontal::Neutra;
  const bool frustracaoLocal = frontal == ReacaoFrontal::Frustrada;
  const bool irritacaoLocal = frontal == ReacaoFrontal::Impaciente || frustracaoLocal;
  if (faseExpressao == 1 || faseExpressao == 3) {
    switch (estiloExpressao) {
      case 1: alegriaDetalhe = 1; ruborDetalhe = .8f; brilhoDetalhe = 1;
              larguraDetalhe = 2 * pulso; verticalDetalhe = -1.5f * fabsf(pulso); break;
      case 2: alturaDetalhe = -6; inclinacaoDetalhe = -5;
              tristezaDetalhe = 1; verticalDetalhe = 2.5f; break;
      case 3: inclinacaoDetalhe = 10; alturaDetalhe = -2; verticalDetalhe = -.8f; break;
      case 4: alturaDetalhe = -5; inclinacaoDetalhe = 6; assimetriaDetalhe = -2.5f; break;
      case 5: alturaDetalhe = 8; larguraDetalhe = -5; brilhoDetalhe = 1;
              verticalDetalhe = -2; break;
      case 6: alturaDetalhe = -7; larguraDetalhe = -4; ruborDetalhe = 1;
              assimetriaDetalhe = 2.5f; verticalDetalhe = 2; break;
      case 7: alturaDetalhe = -4; assimetriaDetalhe = -5; inclinacaoDetalhe = 2; break;
      case 9: alturaDetalhe = 3; larguraDetalhe = -2; verticalDetalhe = -1; break;
      case 10: alturaDetalhe = 2; assimetriaDetalhe = 4;
               verticalDetalhe = -1.5f; break;
      default: alturaDetalhe = 1.5f * pulso; verticalDetalhe = -pulso; break;
    }
  }
  olharVertical = aproximar(olharVertical, verticalDetalhe * detalhe + olharVerticalManuseio(), dt, pesoOlharManuseio()>.5f?.12f:.22f);
  enfaseOlhos = aproximar(enfaseOlhos, pulso * .8f, dt, .18f);
  if (int32_t(agora - proximoOlhar) >= 0) {
    olharAlvo = random(-4, 5);
    proximoOlhar = agora + random(1800, 4200);
  }
  float alvoOlhar = dormindo ? 0 : emocao == 6 ? -2.5f : olharAlvo;
  if (!expressaoAtiva && irritacaoLocal) {
    const float olharBusca = olharEsperaFrontal(agora);
    if (olharBusca != 0) alvoOlhar = olharBusca;
  }
  if (expressaoAtiva && !dormindo) alvoOlhar = faseExpressao == 3 ? 0
      : ladoExpressao * (estiloExpressao == 6 ? 3.5f : 5.5f);
  // Observacao movel: o rosto acompanha a direcao efetiva da rota.
  // Nunca sobrepoe medo, protecao, sono ou manuseio.
  if (!dormindo && motorAtivo && (versaoMotor == 4 || versaoMotor == 5) && !reflexoProtecaoAtivo() &&
      !irritacaoLocal && pesoOlharManuseio() < .1f) {
    const int diferencial = tracaAtual.e - tracaAtual.d;
    alvoOlhar = diferencial > 4 ? 5.0f : diferencial < -4 ? -5.0f : olharAlvo * .7f;
  }
  if (!dormindo) alvoOlhar = misturar(alvoOlhar,olharManuseio(),pesoOlharManuseio());
  olhar = aproximar(olhar, alvoOlhar, dt, pesoOlharManuseio()>.5f?.12f:.24f);
  if (!dormindo && ativo > .98f && int32_t(agora - proximaPiscada) >= 0 && inicioPiscada == 0) {
    inicioPiscada = agora;
    proximaPiscada = agora + random(2600, 5400);
  }
  float abertura = 1;
  if (inicioPiscada) {
    uint32_t idade = agora - inicioPiscada;
    float fase = idade < 75 ? 1 - idade / 75.0f : min(1.0f, (idade - 75) / 145.0f);
    abertura = fase * fase * (3 - 2 * fase);
    if (idade >= 220) inicioPiscada = 0;
  }

  // Constantes em segundos: mesma velocidade com variação de FPS.
  // Sessão/emoção são invalidadas ao desconectar, mas a geometria visual
  // permanece até fechar: evita abrir olhos neutros no meio do adormecer.
  if (!dormindo) {
  float alturaAlvo = emocao == 5 ? 30 : emocao == 2 ? 19 : emocao == 6 ? 18 : emocao == 7 ? 19 : 26;
  if (reacaoManuseio) {
    alturaAlvo=reacaoManuseio==3?20:reacaoManuseio==4?23:35;
    larguraDetalhe=reacaoManuseio==3?1:reacaoManuseio==4?0:-7;
    if(reacaoManuseio==3) {inclinacaoDetalhe=4;assimetriaDetalhe=-4;ruborDetalhe=.45f;}
    if(reacaoManuseio==4) {inclinacaoDetalhe=2;assimetriaDetalhe=-2;}
    if(reacaoManuseio==5) {alturaAlvo=28;larguraDetalhe=-2;assimetriaDetalhe=3;}
    if(reacaoManuseio==6) {alturaAlvo=26;larguraDetalhe=0;assimetriaDetalhe=8;inclinacaoDetalhe=7;}
    if(reacaoManuseio==7) {alturaAlvo=33;larguraDetalhe=-8;assimetriaDetalhe=-2;}
    if(reacaoManuseio==8) {alturaAlvo=37;larguraDetalhe=-10;tristezaDetalhe=.9f;assimetriaDetalhe=-5;}
    if(reacaoManuseio==9) {alturaAlvo=17;larguraDetalhe=3;inclinacaoDetalhe=9;assimetriaDetalhe=-5;}
    // Blend measured posture with the emotion at the start of handling.
    const int emoM=emocaoManuseioVisual();
    const auto p=perfilManuseio(emoM);
    const bool protesto=reacaoManuseio==3||reacaoManuseio==9;
    const float pesoM=(reacaoManuseio==1||reacaoManuseio==8)?0.f:
      reacaoManuseio==4?1.f-recuperacaoManuseioVisual(agora):protesto?.8f:.65f;
    alturaAlvo=misturar(alturaAlvo,p.altura,pesoM);
    inclinacaoDetalhe=misturar(inclinacaoDetalhe,p.inclinacao,pesoM);
    assimetriaDetalhe=misturar(assimetriaDetalhe,p.assimetria,pesoM);
    if(protesto && (emoM==3||emoM==4)){
      alturaAlvo-=2.f;inclinacaoDetalhe+=2.f;
      verticalDetalhe+=1.5f*sinf(agora*.025f);
    }
    if(emoM==1 && !protesto)alegriaDetalhe=.9f;
    if(emoM==2)tristezaDetalhe=1.f;
    if(emoM==6)ruborDetalhe=1.f;
    detalhe=1;brilhoDetalhe=.8f;
  }
  if (medoLocal) { alturaAlvo = 32; larguraDetalhe = -6; detalhe = 1; tristezaDetalhe = .7f; }
  if (pavorLocal) { alturaAlvo=34; larguraDetalhe=-8; detalhe=1; tristezaDetalhe=1; }
  if (frontal == ReacaoFrontal::Surpresa) { alturaAlvo=37; larguraDetalhe=-7; brilhoDetalhe=1; detalhe=1; }
  if (frontal == ReacaoFrontal::Curiosa) { alturaAlvo=29; larguraDetalhe=-2; assimetriaDetalhe=4; brilhoDetalhe=.55f; detalhe=1; }
  if (irritacaoLocal) { alturaAlvo=frustracaoLocal?15:19; larguraDetalhe=frustracaoLocal?5:2; detalhe=1; }
  if (frontal == ReacaoFrontal::Aliviada) { alturaAlvo=24; alegriaDetalhe=.8f; detalhe=1; }
  if (alertaLocal && !reacaoManuseio) { alturaAlvo=29; larguraDetalhe=-2; assimetriaDetalhe=2; brilhoDetalhe=.5f; detalhe=1; }
  alturaAlvo += detalhe * (faseExpressao == 0 ? -3 : faseExpressao == 3 ? 2 : faseExpressao == 2 ? -1.5f : 0);
  alturaAlvo += alturaDetalhe * detalhe;
  alturaOlho = aproximar(alturaOlho, alturaAlvo, dt, 0.24f);
  larguraOlho = aproximar(larguraOlho, (emocao == 5 ? 28 : emocao == 6 ? 27 : 32) + larguraDetalhe * detalhe, dt, 0.24f);
  float inclinacaoBase = emocao == 3 ? 7 + nivel * 1.5f : emocao == 4 ? 4 + nivel : emocao == 2 ? -5 : 0;
  if (medoLocal) inclinacaoBase=-4;
  if (irritacaoLocal) inclinacaoBase=8;
  float palpebraAlvo = medoLocal ? -4 : irritacaoLocal ? 8 : misturar(inclinacaoBase,
      inclinacaoDetalhe, detalhe * ((faseExpressao == 1 || faseExpressao == 3)
      && estiloExpressao >= 2 && estiloExpressao <= 7));
  if(reacaoManuseio) palpebraAlvo=inclinacaoDetalhe;
  inclinacaoPalpebra = aproximar(inclinacaoPalpebra,palpebraAlvo,dt,0.24f);
  float alegriaAlvo = medoLocal || irritacaoLocal ? 0 : max(emocao == 1 ? 1.0f : 0.0f, alegriaDetalhe * detalhe);
  olhosAlegres = aproximar(olhosAlegres, alegriaAlvo, dt, 0.24f);
  assimetriaOlhos = aproximar(assimetriaOlhos, misturar(emocao == 7 ? -5 : 0, assimetriaDetalhe, detalhe), dt, 0.24f);
  sobrancelhasTristes = aproximar(sobrancelhasTristes, max(emocao == 2 ? 1.0f : 0.0f, tristezaDetalhe * detalhe), dt, 0.24f);
  rubor = aproximar(rubor, max(emocao == 6 ? 1.0f : emocao == 1 ? 0.7f : 0.0f, ruborDetalhe * detalhe), dt, 0.28f);
  brilhoOlhos = aproximar(brilhoOlhos, max((emocao == 1 || emocao == 5) ? 1.0f : 0.0f, brilhoDetalhe * detalhe), dt, 0.3f);
  lagrima = aproximar(lagrima, emocao == 2 ? 1 : 0, dt, 0.32f);
  }
  velocidadeBalanco = aproximar(velocidadeBalanco, dormindo ? velocidadeSono : emocao == 1 ? 3.3f : 1.65f, dt, dormindo ? 1.6f : .35f);
  amplitudeBalanco = aproximar(amplitudeBalanco, dormindo ? amplitudeSono : emocao == 1 ? 2.6f : 1.1f + nivel * 0.18f, dt, dormindo ? 1.6f : .35f);
  amplitudeTremor = aproximar(amplitudeTremor, pavorLocal ? 1.5f : medoLocal ? .65f : irritacaoLocal ? .25f : reacaoManuseio==9 && (emocaoManuseioVisual()==3||emocaoManuseioVisual()==4)?1.2f : !dormindo && (emocao == 3 || emocao == 4) ? (nivel - 1) * 0.35f : 0, dt, 0.3f);
  faseBalanco = fmodf(faseBalanco + dt * velocidadeBalanco, 6.283185f);
  faseTremor = fmodf(faseTremor + dt * 18, 6.283185f);
  faseLagrima = fmodf(faseLagrima + dt * 0.45f, 1.0f);
  float balanco = sinf(faseBalanco) * amplitudeBalanco;
  float tremor = sinf(faseTremor) * amplitudeTremor;
  float cy = 27 + balanco + 6 * repouso + olharVertical * ativo;
  tela.clearDisplay();
  float sonho = pesoSonho * repouso;
  for (int lado = 0; lado < 2; ++lado) {
    float cx = (lado ? 90 : 38) + olhar * ativo + tremor;
    float olhoY = cy + (lado ? assimetriaOlhos * ativo : 0) + (lado ? -enfaseOlhos : enfaseOlhos) * ativo;
    if (estiloSonho == 2) cx += sonho * derivaSonho * sinf(faseSonho * 9.424778f) * 2;
    if (estiloSonho == 1) olhoY += (lado ? 1 : -1) * sonho * 1.5f;
    float meioW = misturar(larguraOlho / 2, 13, repouso) + sonho * (estiloSonho == 0 ? 2 : -1);
    float h = alturaOlho, raio = min(meioW, h / 2); // Contorno macio, quase oval.
    for (int dx = -int(meioW); dx <= int(meioW); ++dx) {
      float r = misturar(dx / meioW, (lroundf(cx) + dx - cx) / meioW, repouso);
      float borda = max(0.0f, fabsf(float(dx)) - (meioW - raio));
      float canto = raio - sqrtf(max(0.0f, raio * raio - borda * borda));
      float topo = -h / 2 + canto, fundo = h / 2 - canto;
      float interno = lado ? (1 - r) / 2 : (1 + r) / 2;
      float corte = fabsf(inclinacaoPalpebra) * (inclinacaoPalpebra >= 0 ? interno : 1 - interno);
      topo = min(fundo - 2, topo + corte);
      // Morph contínuo: olho arredondado -> arco alegre -> pálpebra de sono.
      float arcoAlegre = -4 + 7 * r * r;
      topo = misturar(topo, arcoAlegre, olhosAlegres);
      fundo = misturar(fundo, arcoAlegre + 4, olhosAlegres);
      topo *= abertura; fundo = misturar(2, fundo, abertura);
      float arcoSono = 4 - 4 * r * r;
      if (estiloSonho == 0) arcoSono = misturar(arcoSono, -3 + 5 * r * r, sonho);
      if (estiloSonho == 1) arcoSono += (lado ? -1 : 1) * r * sonho * 2;
      if (estiloSonho == 2) arcoSono += sinf(faseSonho * 12.566371f + lado * 1.4f) * sonho * (1 - r * r);
      topo = misturar(topo, arcoSono, repouso);
      fundo = misturar(fundo, arcoSono + 2, repouso);
      int y0 = lroundf(olhoY + topo), y1 = lroundf(olhoY + fundo);
      if (repouso > .65f)
        desenharPalpebraSono(lroundf(cx + dx), olhoY + topo, olhoY + fundo,
                            (repouso - .65f) / .35f);
      else tela.drawFastVLine(lroundf(cx + dx), y0, max(2, y1 - y0 + 1), SSD1306_WHITE);
    }
    float sobrancelha = sobrancelhasTristes * ativo;
    if (sobrancelha > 0.08f) {
      int largura = lroundf(11 * sobrancelha);
      int topo = lroundf(olhoY - h / 2 - 4);
      int subida = lroundf(3 * sobrancelha);
      tela.drawLine(lroundf(cx) - largura, topo + (lado ? -subida : subida),
                    lroundf(cx) + largura, topo + (lado ? subida : -subida), SSD1306_WHITE);
    }
    float intensidadeRubor = max(rubor * ativo, estiloSonho == 0 ? sonho * .65f : 0.f);
    // Duas bochechinhas compactas: o rosto permanece somente com olhos.
    int raioRubor = lroundf(2 * intensidadeRubor);
    if (raioRubor > 0) {
      int y = lroundf(43 + balanco);
      tela.fillCircle(lroundf(cx - 4), y, raioRubor, SSD1306_WHITE);
      tela.fillCircle(lroundf(cx + 4), y, raioRubor, SSD1306_WHITE);
    }
  }

  float cintilar = (0.72f + 0.28f * sinf(faseBalanco * 1.5f)) * brilhoOlhos * ativo;
  desenharBrilhoOlhos(10, lroundf(14 - balanco * 0.25f), cintilar);
  desenharBrilhoOlhos(117, lroundf(10 + balanco * 0.25f), cintilar);

  // Rosto somente com olhos: nenhuma boca ou movimento ligado à voz.
  float gota = lagrima * ativo;
  if (gota > 0.4f) {
    int raio = lroundf(2 * gota);
    int y = lroundf(40 + faseLagrima * 17);
    tela.fillCircle(lroundf(104 + olhar * ativo), y, raio, SSD1306_WHITE);
  }
  if (repouso > 0.65f) desenharSonoVivo(agora, balanco);
  if (conectado) tela.drawPixel(125, 61, SSD1306_WHITE);
  if (demonstracao) {
    tela.setTextSize(1); tela.setTextColor(SSD1306_WHITE);
    tela.setCursor(0, 56); tela.print("D");
  }
  if (!glitchAlvo) desenharTerminal(agora);
  if (glitchAlvo) desenharGlitch(demonstrandoGlitch ? idadeDemo % 3600 - 900 : agora - inicioGlitch,
                               demonstrandoGlitch ? 900 : ttlGlitch);
  enviarFrameComProtecao();
  publicarAckExpressao(); // Receipt depois do frame, distinto de observação humana.
}

bool sessaoValida(const char *s) {
  if (strlen(s) != 8) return false;
  for (int i = 0; i < 8; ++i) if (!isxdigit(s[i])) return false;
  return true;
}

#include "som_expressivo.h"
#include "sensores_distancia.h"
#include "protecao_corporal.h"
// Brief original sounds reuse the existing single-owner sound channel.
// No note queues, no motor permission, no vocalization over safety reflex.
void vocalizarRotaEmocional(uint32_t agora) {
  if(!motorAtivo || versaoMotor!=5 || !ackMotorEmitido || !conectado ||
     reflexoProtecaoAtivo() || falando || somExpressivoAtivo || bipInicioAtivo ||
     uint32_t(agora-inicioMotor)<900 || uint32_t(agora-ultimoPacote)>=ttl ||
     prazoMotorVencido(agora) || !rotaVivaFrenteVigente(agora) ||
     (resmungouRota && uint32_t(agora-ultimoResmungoRota)<8000) ||
     (somJaTocou && uint32_t(agora-ultimoInicioSom)<1500)) return;
  int tipo=-1;
  switch(rotaEmocaoAtiva) {
    case 1: tipo=3;break;
    case 2: tipo=4;break;
    case 3: tipo=11;break;
    case 4: tipo=5;break;
    case 5: tipo=7;break;
    case 6: tipo=6;break;
    case 7: tipo=12;break;
    case 8: tipo=0;break;
  }
  if(tipo<0)return;
  tipoSomExpressivo=tipo; indiceNotaSom=0; ++ocorrenciaSomAlerta;
  ultimoInicioSom=inicioNotaSom=ultimoResmungoRota=agora;
  somExpressivoAtivo=somJaTocou=resmungouRota=true;
  aplicarNotaSom();
}
#include "imu_corporal.h"
bool lerYawBusca(uint32_t agora,float &yaw) {
#if LAYLAY_IMU
  if (!imu.recente(agora) || !imu.calibrada || fabsf(imu.gz)>480.f || !isfinite(imu.yaw))return false;
  yaw=imu.yaw; return true;
#else
  (void)agora;(void)yaw;return false;
#endif
}
#include "giro_medido.h"
#include "recuperacao_perifericos.h"
#include "transporte_ble.h"
bool rotaVivaDisponivel() {
  return LAYLAY_PROTECAO_CORPORAL && LAYLAY_IMU && motoresProntos &&
         LAYLAY_LIMITE_MOTOR_TESTE_MS >= ROTA_VIVA_MAX_MS &&
         LAYLAY_PWM_MINIMO_MOTOR <= 200 && LAYLAY_PWM_MAXIMO_MOTOR >= 200;
}
bool rotaFrenteMedida(uint32_t agora) {
#if LAYLAY_PROTECAO_CORPORAL
  return !strcmp(estadoDistancia(distancias[0], agora), "VALIDA") &&
         distancias[0].mm > LIMITE_OBSTACULO_MM &&
         uint32_t(agora - distancias[0].medidaEm) <= 150;
#else
  (void)agora; return false;
#endif
}
int rotaDistanciaFrontal(uint32_t agora) {
#if LAYLAY_PROTECAO_CORPORAL
  return rotaFrenteMedida(agora) ? int(distancias[0].mm) : -1;
#else
  (void)agora; return -1;
#endif
}
bool rotaVivaFrenteVigente(uint32_t agora) {
#if LAYLAY_PROTECAO_CORPORAL
  const char *f = estadoDistancia(distancias[0], agora);
  if (strcmp(riscoProtecao(agora), "NENHUM") ||
      uint32_t(agora - distancias[0].medidaEm) > 150) return false;
  return !strcmp(f, "VALIDA") ||
         (!strcmp(f, "INVALIDA") &&
          (distancias[0].status == 2 || distancias[0].status == 4));
#else
  (void)agora; return false;
#endif
}

void processarLinha(const char *entrada, OrigemControle origem) {
  EscopoOrigem escopo(origem);
  if (origem == OrigemControle::TCP && (!tcpAutenticado || !tcpClientePresente)) return;
  if (processarConfiguracaoWifi(entrada, origem)) return;
  if (origem == OrigemControle::USB && !strcmp(entrada, "BLE_STATUS 1")) {
    responderStatusBleCorporal(); return;
  }
  bool hello = !strncmp(entrada, "HELLO ", 6);
  bool demo = !strcmp(entrada, "DEMO") || !strcmp(entrada, "DEMO_HACK")
           || !strcmp(entrada, "DEMO_GLITCH") || !strcmp(entrada, "DEMO_FALA");
  if (demo && origem != OrigemControle::USB) { responderLinha("ERROR 1 DEMO_SOMENTE_USB"); return; }
  if (!hello && !demo && strncmp(entrada, "STOP", 4) && donoControle != OrigemControle::NENHUMA && donoControle != origem) {
    responderLinha("ERROR 1 OUTRO_CONTROLADOR"); return;
  }
  if (!strncmp(entrada, "STOP", 4)) { processarParada(entrada); return; }
  if (!strncmp(entrada, "HEALTH ", 7)) { processarSaudeCorporal(entrada); return; }
  if (!strncmp(entrada, "DIST ", 5) || !strncmp(entrada, "DPROBE ", 7)) {
    processarConsultaDistancia(entrada); return;
  }
  if (!strncmp(entrada, "IMU ", 4)) { processarConsultaImu(entrada); return; }
  if (!strncmp(entrada, "IPROBE ", 7)) { processarSondaImu(entrada); return; }
  if (!strncmp(entrada, "TURN ", 5)) { processarGiroMedido(entrada); return; }
  if (!strncmp(entrada, "ICAPS ", 6)) {
    processarCapacidade(entrada,"ICAPS",LAYLAY_IMU ? "IMU1" : "IMU0");return;
  }
  if (!strcmp(entrada, "PERF")) {
    responder("PERF 1 LOOP_US %lu SENSOR_US %lu RENDER_US %lu BORDA_INTERVALO_MS %lu\n",
      (unsigned long)maxLoopProtecaoUs, (unsigned long)maxSensorProtecaoUs,
      (unsigned long)maxRenderProtecaoUs, (unsigned long)maxIntervaloBordaMs);
    maxLoopProtecaoUs = maxSensorProtecaoUs = maxRenderProtecaoUs = maxIntervaloBordaMs = 0;
    return;
  }
  if (!strncmp(entrada, "GUARD ", 6)) { processarConsultaProtecao(entrada); return; }
  if (!strncmp(entrada, "SENTRY ", 7)) { processarVigiaProtecao(entrada); return; }
  if (!strncmp(entrada, "PCAPS ", 6)) {
    processarCapacidade(entrada,"PCAPS",LAYLAY_PROTECAO_CORPORAL ? "VIGIA1" : "VIGIA0"); return;
  }
  if (!strncmp(entrada, "DCAPS ", 6)) {
    processarCapacidade(entrada, "DCAPS", LAYLAY_PROTECAO_CORPORAL ? "SENSORES2" : "SENSORES0"); return;
  }
  if (!strncmp(entrada, "GOODNIGHT", 9)) { processarBoaNoite(entrada); return; }
  if (!strncmp(entrada, "EXPR", 4)) { processarExpressao(entrada); return; }
  if (!strncmp(entrada, "ECAPS", 5)) {
    processarCapacidade(entrada, "ECAPS", "OLHOS2"); return;
  }
  if (!strncmp(entrada, "RCCAPS", 6)) {
    processarCapacidade(entrada, "RCCAPS", rotaVivaDisponivel() ? "CONTINUA1" : "CONTINUA0"); return;
  }
  if (!strncmp(entrada, "RKEEP ", 6)) { processarRenovacaoRota(entrada); return; }
  if (!strncmp(entrada, "RVCAPS", 6)) {
    processarCapacidade(entrada, "RVCAPS", rotaVivaDisponivel() ? "CURIOSA1" : "CURIOSA0"); return;
  }
  if (!strncmp(entrada, "RLCAPS", 6)) {
    processarCapacidade(entrada, "RLCAPS", rotaVivaDisponivel() ? "LONGAROTA1" : "LONGAROTA0"); return;
  }
  if (!strncmp(entrada, "ROCAPS", 6)) {
    processarCapacidade(entrada, "ROCAPS", rotaVivaDisponivel() ? "ROTA1" : "ROTA0"); return;
  }
  if (!strncmp(entrada, "RCAPS", 5)) {
    processarCapacidade(entrada, "RCAPS", motoresProntos ? "RAMPA1" : "RAMPA0"); return;
  }
  if (!strncmp(entrada, "SOUND", 5)) { processarSomExpressivo(entrada); return; }
  if (!strncmp(entrada, "SCAPS", 5)) {
    processarCapacidade(entrada, "SCAPS", "SOM1"); return;
  }
  if (!strncmp(entrada, "SENCAPS", 7)) {
    processarCapacidade(entrada, "SENCAPS", "ENVIO1"); return;
  }
  if (!strncmp(entrada, "MTRACE ", 7)) {
    char pacote[64],*c[3];
    if (!separarCampos(entrada,pacote,sizeof(pacote),c,3) || strcmp(c[1],"1")
        || !conectado || !sessaoValida(c[2]) || strcmp(c[2],sessao)
        || origemEmProcessamento!=donoControle) {
      responderLinha("ERROR 1 MTRACE_INVALIDA"); return;
    }
    for (int i=0;i<2;++i) {
      const auto &t=tracasUltimas[i];
      responder("MTRACE 1 %s %s %lu %lu %lu %lu %lu %d %d %s\n",sessao,
        i?"REFLEXO":"VOLUNTARIO",(unsigned long)t.seq,(unsigned long)t.totalUs,
        (unsigned long)t.esqUs,(unsigned long)t.dirUs,(unsigned long)t.escritas,t.e,t.d,t.motivo);
    }
    return;
  }
  if (!strncmp(entrada, "MOTOR", 5)) { processarMotor(entrada); return; }
  if (!strncmp(entrada, "ACTIVITY", 8)) { processarAtividade(entrada); return; }
  if (!strncmp(entrada, "GLITCH", 6)) { processarGlitch(entrada); return; }
  if (!strncmp(entrada, "GCAPS", 5)) {
    processarCapacidade(entrada, "GCAPS", "GLITCH1"); return;
  }
  if (!strncmp(entrada, "MCAPS", 5)) {
    processarCapacidade(entrada, "MCAPS", motoresProntos ? "MOTOR1" : "MOTOR0"); return;
  }
  if (!strncmp(entrada, "LCAPS", 5)) {
    processarCapacidade(entrada, "LCAPS", motoresProntos && LAYLAY_LIMITE_MOTOR_TESTE_MS == 5000 ? "LONGO1" : "LONGO0"); return;
  }
  if (!strncmp(entrada, "CAPS", 4)) {
    char pacote[128]; char *campos[3];
    if (!separarCampos(entrada, pacote, sizeof(pacote), campos, 3)
        || strcmp(campos[0], "CAPS") || strcmp(campos[1], "1")
        || !sessaoValida(campos[2]) || !sessao[0] || strcmp(campos[2], sessao)
        || !telaInicializada || !telaPresente()) {
      responderLinha("ERROR 1 CAPS_INVALIDAS"); return;
    }
    responder("CAPS 1 %s HACK1\n", sessao); return;
  }
  char token[9], extra;
  if (sscanf(entrada, "HELLO 1 %8s %c", token, &extra) == 1 && sessaoValida(token)) {
    cancelarProtecaoCorporal(); // Nunca continuar reflexo da sessão anterior.
    limparExpressao();
    pararSomExpressivo();
    pararMotor();
    limparAtividade(); painelHack = 0;
    limparGlitch();
    if (!telaInicializada || !telaPresente()) { responderLinha("ERROR 1 OLED_AUSENTE"); return; }
    donoControle = origem;
    if (origem == OrigemControle::TCP) tcpTinhaSessao = true;
    if (strcmp(token, sessaoSequenciaMotor)) {
      strcpy(sessaoSequenciaMotor, token); sequenciaMotor = 0;
    }
    if (strcmp(token, sessaoSequenciaGlitch)) {
      strcpy(sessaoSequenciaGlitch, token); sequenciaGlitch = 0;
    }
    if (strcmp(token, sessaoSequenciaParada)) {
      strcpy(sessaoSequenciaParada, token); sequenciaParada = 0;
    }
    strcpy(sessao, token); sequencia = 0; ackPendente = false;
    demonstracao = false; conectado = false; emocao = 0; nivel = 1; falando = false;
    responder("READY 1 %s SSD1306 128 64\n", sessao);
    return;
  }
  if (!strcmp(entrada, "DEMO") || !strcmp(entrada, "DEMO_HACK")
      || !strcmp(entrada, "DEMO_GLITCH") || !strcmp(entrada, "DEMO_FALA")) {
    limparExpressao();
    pararMotor();
    limparAtividade(); painelHack = 0;
    limparGlitch();
    demoHack = !strcmp(entrada, "DEMO_HACK"); inicioDemoHack = millis();
    demoGlitch = !strcmp(entrada, "DEMO_GLITCH"); demoFala = !strcmp(entrada, "DEMO_FALA");
    inicioDemoVisual = millis();
    demonstracao = true; conectado = false; ackPendente = false; sessao[0] = 0;
    donoControle = OrigemControle::USB;
    responder("%s 1 ATIVA\n", entrada); return;
  }
  unsigned long seq, tempo;
  int emo, intensidade, fala;
  if (sscanf(entrada, "FACE 1 %8s %lu %d %d %d %lu %c", token, &seq, &emo, &intensidade, &fala, &tempo, &extra) != 6
      || !sessao[0] || strcmp(token, sessao) || seq <= sequencia
      || emo < 0 || emo > 8 || intensidade < 1 || intensidade > 3
      || fala < 0 || fala > 1 || tempo < 500 || tempo > 5000) {
    responderLinha("ERROR 1 PACOTE_INVALIDO"); return;
  }
  sequencia = seq; emocao = emo; nivel = intensidade; falando = fala;
  ttl = tempo; ultimoPacote = millis(); conectado = true; demonstracao = false;
  ackPendente = true;
}

void finalizarBipTeste() {
  // Retirar a inversão antes de zerar duties: zero invertido seria HIGH.
#if LAYLAY_SOM_PONTE
  if (pinosSomProntos[1]) {
    ledcOutputInvert(PINO_SOM_INV, false);
    ledcWrite(PINO_SOM_INV, 0);
    ledcDetach(PINO_SOM_INV);
  }
  digitalWrite(PINO_SOM_INV, LOW); pinMode(PINO_SOM_INV, OUTPUT);
#endif
  if (pinosSomProntos[0]) {
    ledcWrite(PINO_SOM, 0);
    ledcDetach(PINO_SOM);
  }
  digitalWrite(PINO_SOM, LOW); pinMode(PINO_SOM, OUTPUT);
  pinosSomProntos[0] = pinosSomProntos[1] = false;
  bipInicioAtivo = false;
}

void iniciarBipTeste() {
  if (bipInicioTentado) return;
  bipInicioTentado = true;
  digitalWrite(PINO_SOM, LOW); pinMode(PINO_SOM, OUTPUT);
#if LAYLAY_SOM_PONTE
  digitalWrite(PINO_SOM_INV, LOW); pinMode(PINO_SOM_INV, OUTPUT);
#endif
  // Motores já ocupam canais0..3. Frequência diferente reserva outro timer.
  // Não usar tone/ledcWriteTone: nenhuma mudança de frequência durante o teste.
  pinosSomProntos[0] = ledcAttachChannel(PINO_SOM, FREQUENCIA_BIP_HZ, 8, 4);
  bool somPronto = pinosSomProntos[0] && ledcWrite(PINO_SOM, 128);
#if LAYLAY_SOM_PONTE
  if (somPronto) {
    // Mesmo timer/frequência/hpoint, canais distintos e saída5 invertida.
    pinosSomProntos[1] = ledcAttachChannel(PINO_SOM_INV, FREQUENCIA_BIP_HZ, 8, 5);
    somPronto = pinosSomProntos[1] && ledcWrite(PINO_SOM_INV, 128)
                && ledcOutputInvert(PINO_SOM_INV, true);
  }
#endif
  if (!somPronto) {
    finalizarBipTeste(); responderLinha("BEEP_TEST 1 FALHA_PWM"); return;
  }
  inicioBip = millis(); bipInicioAtivo = true;
  responder("BEEP_TEST 1 MODE %s GPIO %d %d\n",
    LAYLAY_SOM_PONTE ? "PONTE" : "SIMPLES", PINO_SOM,
    LAYLAY_SOM_PONTE ? PINO_SOM_INV : -1);
  responder("BEEP_TEST 1 START %lu %lu MOTOR_HZ %lu %lu %lu %lu\n",
    (unsigned long)FREQUENCIA_BIP_HZ, (unsigned long)DURACAO_BIP_MS,
    (unsigned long)ledcReadFreq(1), (unsigned long)ledcReadFreq(2),
    (unsigned long)ledcReadFreq(3), (unsigned long)ledcReadFreq(4));
}

void atualizarBipInicio(uint32_t agora) {
  if (bipInicioAtivo && uint32_t(agora - inicioBip) >= DURACAO_BIP_MS) {
    finalizarBipTeste(); responderLinha("BEEP_TEST 1 STOP");
  }
}

void setup() {
  limparAtividade(); painelHack = 0;
  limparGlitch();
  digitalWrite(PINO_NSLEEP, LOW); pinMode(PINO_NSLEEP, OUTPUT);
  motoresProntos = LAYLAY_HABILITAR_MOTORES_BANCADA == 1;
  for (int i = 0; i < 4; ++i) {
    digitalWrite(PINOS_MOTOR[i], LOW); pinMode(PINOS_MOTOR[i], OUTPUT);
    pinosMotorProntos[i] = LAYLAY_HABILITAR_MOTORES_BANCADA == 1
                          && ledcAttach(PINOS_MOTOR[i], FREQUENCIA_MOTOR_HZ, 8);
    if (!pinosMotorProntos[i]) motoresProntos = false;
  }
  pararMotor();
  Serial.begin(115200);
  iniciarSaudeCorporal();
#if defined(LAYLAY_BIP_TESTE_INICIO) && LAYLAY_BIP_TESTE_INICIO
  iniciarBipTeste(); // Perfil histórico de diagnóstico, excluído da versão diária.
#else
  digitalWrite(PINO_SOM, LOW); pinMode(PINO_SOM, OUTPUT);
#endif
  iniciarWifi();
  iniciarBleCorporal();
  Wire.begin(PINO_SDA, PINO_SCL);
  Wire.setClock(400000);
  Wire.setTimeOut(5); // Uma falha do barramento não segura a tração por 30ms.
  iniciarSensoresDistancia();
#if LAYLAY_TESTE_SOMENTE_IMU
  static_assert(LAYLAY_HABILITAR_MOTORES_BANCADA==0 && LAYLAY_SENSORES_DISTANCIA==0
      && LAYLAY_PROTECAO_CORPORAL==0,"Teste IMU isolado exige tracao desarmada");
  for(int p : {0,10}) {digitalWrite(p,LOW);pinMode(p,OUTPUT);} // XSHUT dos VL53L0X.
#endif
  iniciarImuCorporal();
  for (uint8_t candidato : {uint8_t(0x3C), uint8_t(0x3D)}) {
    Wire.beginTransmission(candidato);
    if (Wire.endTransmission() == 0) { endereco = candidato; break; }
  }
  if (endereco) telaInicializada = tela.begin(SSD1306_SWITCHCAPVCC, endereco, true, false);
  if (!telaInicializada) { responderLinha("ERROR 1 OLED_AUSENTE"); return; }
  tela.setTextColor(SSD1306_WHITE);
  renderizar(millis());
  responderLinha("BOOT 1 LAYLAY_ROSTO");
}

void loop() {
  uint32_t inicioLoopUs = micros();
  if (ultimoLoopProtecaoUs) maxLoopProtecaoUs = max(maxLoopProtecaoUs, uint32_t(inicioLoopUs - ultimoLoopProtecaoUs));
  ultimoLoopProtecaoUs = inicioLoopUs;
  atualizarSomExpressivo(millis());
  atualizarBipInicio(millis());
  // Corte antes de ler uma avalanche de comandos ou iniciar I2C/render.
  atualizarMotor(millis());
  atualizarWifi();
  atualizarBleCorporal();
  atualizarMotor(millis());
  // Limite por iteração: entrada serial não paralisa a animação.
  for (int bytes = 0; bytes < 256 && Serial.available(); ++bytes) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      atualizarMotor(millis());
      if (!descartandoLinha) { linha[tamanhoLinha] = 0; processarLinha(linha); }
      tamanhoLinha = 0; descartandoLinha = false;
    } else if (!descartandoLinha) {
      if (tamanhoLinha < sizeof(linha) - 1) linha[tamanhoLinha++] = c;
      else { descartandoLinha = true; tamanhoLinha = 0; }
    }
  }
  // Ler depois dos handlers: ultimoPacote pode ter sido atualizado neste loop.
  uint32_t agora = millis();
  atualizarRecuperacaoPerifericos(agora);
  agora=millis(); // A revalidação I2C pode ter consumido tempo.
  atualizarMotor(agora);
  vocalizarRotaEmocional(millis());
  atualizarImuCorporal(millis());
  atualizarReacaoManuseio(millis());
  atualizarSensoresDistancia(millis());
  atualizarMotor(millis()); // Amostra nova corta tração antes do próximo frame.
  if (conectado && agora - ultimoPacote >= ttl) {
    invalidarSessaoPor("TTL");
  }
  atualizarAtividade(millis());
  atualizarGlitch(millis());
  if (demonstracao) {
    emocao = (agora / 3500) % 9; nivel = 2; falando = (agora / 900) % 2;
    if (demoGlitch) { emocao = 0; falando = false; }
    if (demoFala) { emocao = ((agora - inicioDemoVisual) / 3600) % 9; falando = (agora - inicioDemoVisual) % 3600 >= 600; }
  }
  // Repouso recebe mais amostras; a cadência diurna existente permanece em 33 ms.
  uint32_t intervaloFrame = !conectado && !demonstracao ? 20 : 33;
  if (telaInicializada && agora - ultimoFrame >= intervaloFrame) {
    ultimoFrame = agora;
    if (!telaPresente()) {
      if (ackPendente || ackGlitchPendente) responderLinha("ERROR 1 OLED_AUSENTE");
      invalidarSessaoPor(motivoFalhaTela());
    } else {
      atualizarMotor(millis());
      atualizarAtividade(millis());
      atualizarGlitch(millis());
      uint32_t inicioRenderUs = micros();
      renderizar(millis());
      maxRenderProtecaoUs = max(maxRenderProtecaoUs, uint32_t(micros() - inicioRenderUs));
      atualizarMotor(millis());
      if (ackPendente || ackAtividadePendente || ackGlitchPendente) {
        bool oledPresente = telaPresente(); uint32_t instante = millis();
        atualizarAtividade(instante); atualizarGlitch(instante);
        // Um único dono confirma o frame. I2C/display podem consumir a vigência.
        if (!oledPresente || !conectado || instante - ultimoPacote >= ttl) {
          if (!oledPresente) responderLinha("ERROR 1 OLED_AUSENTE");
          invalidarSessaoPor(!oledPresente ? motivoFalhaTela() : "TTL");
        } else {
          if (ackPendente) {
            responder("ACK 1 %s %lu %d %d %d\n", sessao, (unsigned long)sequencia, emocao, nivel, falando);
          }
          if (ackAtividadePendente && instante - ultimoPacoteAtividade < ttlAtividade) {
          responder("AACK 1 %s %lu %d\n", sessao,
                        (unsigned long)sequenciaAtividade, atividade ? 1 : 0);
          }
          if (ackGlitchPendente && instante - inicioGlitch < ttlGlitch) {
            responder("GACK 1 %s %lu %lu\n", sessao,
                          (unsigned long)sequenciaGlitch, (unsigned long)ttlGlitch);
          }
        }
        ackPendente = ackAtividadePendente = ackGlitchPendente = false;
      }
    }
  }
  delay(1); // Cede CPU; nenhuma espera de cena bloqueia leitura serial.
}
