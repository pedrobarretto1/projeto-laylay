#pragma once
// Reflexo finito do executor. Medir não concede uma sessão nem inicia passeio.
#ifndef LAYLAY_PROTECAO_CORPORAL
#define LAYLAY_PROTECAO_CORPORAL 0
#endif
#if LAYLAY_PROTECAO_CORPORAL && !LAYLAY_SENSORES_DISTANCIA
#error "Protecao exige os dois sensores"
#endif
#if LAYLAY_PROTECAO_CORPORAL
constexpr uint16_t LIMITE_BORDA_MM = 130, LIMITE_OBSTACULO_MM = 100;
constexpr uint16_t LIMITE_LIBERACAO_FRONTAL_MM = 120, GANHO_BUSCA_FRONTAL_MM = 15;
constexpr uint16_t ESPACO_SAIDA_DECIDIDA_MM = 220;
// Varredura em movimento. Uma rodada continua tem prazo finito e
// nao repete marcha a re sem sensor traseiro.
constexpr uint16_t BUSCA_VARREDURA_MS=1950, BUSCA_PRIMEIRAS_AMOSTRAS_MS=260;
constexpr uint16_t BUSCA_REAVALIAR_MS=700;
#include "busca_adaptativa.h"
#include "busca_emocional.h"
bool lerYawBusca(uint32_t agora,float &yaw);
uint8_t setoresBloqueadosBusca[12]={};
uint32_t memoriaBuscaEm=0;
unsigned rodadasBusca=0;
uint16_t setoresVistosRodada=0;
float yawInicioBusca=0;
EstrategiaBusca estrategiaBusca{42,650,1};
bool yawBuscaValido=false;
PerfilBuscaEmocional perfilParede=perfilBuscaEmocional(0);
int emocaoParede=0,nivelParede=1;
unsigned limiteRodadasBusca(){return perfilParede.rodadas;}
bool buscaEsgotada=false;
uint32_t ultimaAmostraDescanso=0, descansoDesde=0;
unsigned amostrasSaidaDescanso=0;
uint32_t semEcoDescansoDesde=0;
unsigned amostrasSemEcoDescanso=0;
int sinalYawMotorBusca=0;
int sinalYawRodada=0;
float ultimoProgressoBusca=0;
void reiniciarMemoriaBusca() {
  for(auto &v:setoresBloqueadosBusca)v=0;
  rodadasBusca=0; memoriaBuscaEm=0; setoresVistosRodada=0; yawBuscaValido=false;
  sinalYawRodada=0; ultimoProgressoBusca=0;
}
void registrarSetorBusca(float yaw,uint32_t agora) {
  const int setor=setorBusca(int(remainderf(yaw,360.f)));
  const uint16_t bit=uint16_t(1u<<setor);
  if (!(setoresVistosRodada&bit)) {
    setoresVistosRodada|=bit;
    if(setoresBloqueadosBusca[setor]<4)++setoresBloqueadosBusca[setor];
  }
  memoriaBuscaEm=agora;
}
void iniciarEstrategiaBusca(uint32_t agora,int ladoAnterior) {
  // Expirar a memoria angular nao restaura a paciencia do episodio.
  if(!memoriaBuscaEm || uint32_t(agora-memoriaBuscaEm)>12000) {
    for(auto &v:setoresBloqueadosBusca)v=0;
    setoresVistosRodada=0;
  }
  float yaw=0;
  yawBuscaValido=lerYawBusca(agora,yaw);
  if(!yawBuscaValido) {reiniciarMemoriaBusca();return;}
  yawInicioBusca=yaw;
  setoresVistosRodada=0;
  sinalYawRodada=0; ultimoProgressoBusca=0;
  estrategiaBusca=escolherBusca(rodadasBusca,int(remainderf(yaw,360.f)),ladoAnterior,
      setoresBloqueadosBusca,sinalYawMotorBusca?sinalYawMotorBusca:-1);
  ++rodadasBusca; memoriaBuscaEm=agora;
}
static_assert(250+100+BUSCA_VARREDURA_MS+400<3000,"Rodada dentro do limite do reflexo");
uint32_t incidenteProtecao = 0, motorOrigemProtecao = 0, inicioProtecao = 0;
uint32_t inicioFaseProtecao = 0, medoAteProtecao = 0, ultimaAmostraProtecao = 0;
uint8_t amostrasSegurasProtecao = 0;
bool travaProtecao = false;
bool vigiaProtecao = false, origemVigiaProtecao = false;
bool novaConcessaoVigiaPendente = true;
bool buscaInterrompidaPorBorda = false;
uint32_t sequenciaVigiaProtecao = 0, ultimoVigiaProtecao = 0, ttlVigiaProtecao = 1200;
char sessaoVigiaProtecao[9] = "";
uint32_t inicioAlertaProtecao = 0, ultimoSomAlertaProtecao = 0, ultimaFrenteProtecao = 0;
int classeAlertaProtecao = 0, reacaoAlertaProtecao = 0;
uint8_t tentativasBuscaProtecao = 0;
int ladoBuscaFrontal = -1;
bool buscaFrontalRepetida = false;
int sentidoGiroFrontal = 0;
uint16_t frenteAntesGiro = 0;
uint8_t amostrasMelhoraFrontal = 0;
uint8_t recuosMedrososProtecao = 0;
uint8_t amostrasTrocaRiscoProtecao = 0;
uint32_t ultimaTrocaRiscoProtecao = 0;
const char *causaProtecao = "NENHUM", *faseProtecao = "PRONTA";
bool reflexoProtecaoAtivo() {
  return !strcmp(faseProtecao, "RECUANDO") || !strcmp(faseProtecao, "PAUSA")
      || !strcmp(faseProtecao, "GIRANDO") || !strcmp(faseProtecao, "VERIFICANDO")
      || !strcmp(faseProtecao, "BUSCANDO") || !strcmp(faseProtecao, "CONFERINDO")
      || !strcmp(faseProtecao, "RECUO_MEDROSO") || !strcmp(faseProtecao, "ESPERA_MEDROSA")
      || !strcmp(faseProtecao, "SEGUINDO");
}
const char *riscoProtecao(uint32_t agora) {
  if (LAYLAY_SENSOR_BORDA) {
  const char *b = estadoDistancia(distancias[1], agora);
  if (distancias[1].amostra && uint32_t(agora - distancias[1].medidaEm) > 75) return "FALHA_BORDA";
  if (!strcmp(b, "INVALIDA")) return "BORDA_SEM_RETORNO";
  if (strcmp(b, "VALIDA")) return "FALHA_BORDA";
  if (distancias[1].mm > LIMITE_BORDA_MM) return "BORDA";
  }
  const char *f = estadoDistancia(distancias[0], agora);
  if (distancias[0].amostra && uint32_t(agora - distancias[0].medidaEm) > 150) return "FALHA_FRENTE";
  // RangeStatus inválido recente é desconhecido, não uma parede fictícia.
  // Sensor ausente, barramento com erro e dados expirados são falhas distintas.
  if (strcmp(f, "VALIDA") && strcmp(f, "INVALIDA")) return "FALHA_FRENTE";
  if (!strcmp(f, "VALIDA") && distancias[0].mm <= LIMITE_OBSTACULO_MM) return "OBSTACULO";
  return "NENHUM";
}
bool frenteEstreitaParaBusca(uint32_t agora) {
  return !strcmp(estadoDistancia(distancias[0],agora),"VALIDA")
      && distancias[0].mm<=LIMITE_LIBERACAO_FRONTAL_MM;
}
void faseNovaProtecao(const char *fase, uint32_t agora) {
  pararMotorMotivo(fase); faseProtecao = fase; inicioFaseProtecao = agora;
}
void terminarProtecao(const char *fase, uint32_t agora) {
  faseNovaProtecao(fase, agora); medoAteProtecao = agora + 2200;
}
void entrarDescansoBusca(uint32_t agora) {
  buscaEsgotada=true;
  descansoDesde=agora;
  ultimaAmostraDescanso=distancias[0].medidaEm;
  amostrasSaidaDescanso=amostrasSemEcoDescanso=0;
  semEcoDescansoDesde=0;
  travaProtecao=true;
  terminarProtecao("FRUSTRADA",agora);
}
void cancelarProtecaoCorporal() {
  vigiaProtecao = false;
  // STOP continua cortando tudo. Apenas outro SENTRY autorizado e
  // correlacionado pode conceder nova busca apos esta interrupcao.
  novaConcessaoVigiaPendente=true;
  if (reflexoProtecaoAtivo() || travaProtecao || !strcmp(faseProtecao,"ESPERA_BUSCA")) terminarProtecao("CANCELADA", millis());
}
void suspenderVigiaProtecao(uint32_t agora) {
  if (!origemVigiaProtecao) return;
  // SENTRY0/lease vencida retiram iniciativa temporariamente. Não são STOP.
  // Só a busca da parede pode esperar nova concessão; borda continua finita.
  if (!strcmp(causaProtecao,"OBSTACULO")) {
    if (reflexoProtecaoAtivo()) terminarProtecao("ESPERA_BUSCA",agora);
  } else if (reflexoProtecaoAtivo()) terminarProtecao("CANCELADA",agora);
}
int expressaoProtecaoCorporal(uint32_t agora) {
  if (!conectado || uint32_t(agora - ultimoPacote) >= ttl) return 0;
  return reacaoAlertaProtecao;
}
bool medoProtecaoCorporal(uint32_t agora) {
  int e = expressaoProtecaoCorporal(agora);
  return e == 1 || e == 2;
}
void sinalAlertaProtecao(uint32_t agora, int tipo) {
  if (somExpressivoAtivo || (somJaTocou && uint32_t(agora-ultimoInicioSom)<1500)) return;
  tipoSomExpressivo = tipo; indiceNotaSom = 0;
  ++ocorrenciaSomAlerta;
  ultimoInicioSom = inicioNotaSom = ultimoSomAlertaProtecao = agora;
  somExpressivoAtivo = somJaTocou = true; aplicarNotaSom();
}
ReacaoFrontal reacaoFrontal = ReacaoFrontal::Neutra;
ReacaoFrontal expressaoFrontal() { return reacaoFrontal; }
float olharEsperaFrontal(uint32_t agora) {
  if (buscaEsgotada && !strcmp(faseProtecao,"FRUSTRADA"))
    return uint32_t(agora-descansoDesde)%2400<1200 ? -7.f : 7.f;
  if (!strcmp(causaProtecao,"OBSTACULO") && !strcmp(faseProtecao,"BUSCANDO"))
    return sentidoGiroFrontal*5.0f;
  if (!vigiaProtecao || strcmp(faseProtecao,"ESPERA_BUSCA")
      || reacaoFrontal!=ReacaoFrontal::Impaciente) return 0;
  return uint32_t(agora-inicioFaseProtecao)<350 ? 0.0f : -ladoBuscaFrontal*5.0f;
}
uint32_t frenteDesde = 0, frenteAte = 0, frenteMedidaAnterior = 0;
uint16_t frenteDistanciaAnterior = 0;
bool frenteObservada = false, frentePresente = false;

void atualizarReacaoFrontal(uint32_t agora, bool obstaculo, bool leituraUtil) {
  const auto &frente = distancias[0];
  const uint32_t janela = frente.medidaEm - frenteMedidaAnterior;
  const bool aproximou = frenteObservada && janela > 0 && janela <= 180
      && frenteDistanciaAnterior >= frente.mm + 30;
  if (obstaculo) {
    if (!frentePresente) {
      frenteDesde = agora;
      reacaoFrontal = aproximou || frente.mm <= 45 ? ReacaoFrontal::Surpresa : ReacaoFrontal::Curiosa;
    } else if (uint32_t(agora - frenteDesde) >= 1250) {
      reacaoFrontal = ReacaoFrontal::Impaciente;
    } else if (uint32_t(agora - frenteDesde) >= 450) {
      reacaoFrontal = ReacaoFrontal::Curiosa;
    }
    frentePresente = true;
  } else if (!leituraUtil) {
    frentePresente = false;
    reacaoFrontal = ReacaoFrontal::Neutra;
  } else if (frentePresente) {
    frentePresente = false;
    frenteAte = agora + 650;
    reacaoFrontal = ReacaoFrontal::Aliviada;
  } else if (reacaoFrontal != ReacaoFrontal::Aliviada || int32_t(agora - frenteAte) >= 0) {
    reacaoFrontal = ReacaoFrontal::Neutra;
  }
  frenteObservada = leituraUtil && frente.status == 0;
  frenteMedidaAnterior = frente.medidaEm;
  frenteDistanciaAnterior = frente.mm;
}

void atualizarAlertaProtecao(uint32_t agora) {
  if (!conectado || uint32_t(agora - ultimoPacote) >= ttl) {
    classeAlertaProtecao = reacaoAlertaProtecao = 0;
    frentePresente = frenteObservada = false;
    reacaoFrontal = ReacaoFrontal::Neutra;
    return;
  }
  const char *risco = riscoProtecao(agora);
  // A falta de retorno continua vetando a tração, mas só borda medida
  // sustenta a expressão de medo e sua escalada para pavor.
  int classe = !strcmp(risco,"BORDA") ? 1 : !strcmp(risco,"OBSTACULO") ? 3
      : (!strcmp(risco,"BORDA_SEM_RETORNO") || !strncmp(risco,"FALHA",5)) ? 4 : 0;
  bool nova = classe != classeAlertaProtecao;
  const bool frenteEmEspera = classe==0 && !strcmp(faseProtecao,"ESPERA_BUSCA")
      && frenteEstreitaParaBusca(agora);
  const bool procurandoParede = !strcmp(causaProtecao,"OBSTACULO")
      && (!strcmp(faseProtecao,"BUSCANDO") || !strcmp(faseProtecao,"CONFERINDO"));
  atualizarReacaoFrontal(agora,classe==3 || frenteEmEspera || procurandoParede,classe==0 || classe==3);
  // Irritacao visual cresce durante a busca, mesmo com ecos intermitentes.
  if (procurandoParede && (rodadasBusca>=3 || buscaFrontalRepetida || uint32_t(agora-inicioProtecao)>=1250))
    reacaoFrontal=ReacaoFrontal::Impaciente;
  if ((classe==3 || frenteEmEspera || procurandoParede)
      && !buscaEsgotada && reacaoFrontal!=ReacaoFrontal::Surpresa) {
    const int e=(!strcmp(causaProtecao,"OBSTACULO") && (reflexoProtecaoAtivo() || frenteEmEspera))?emocaoParede:emocao;
    if(e==3 || e==4) reacaoFrontal=ReacaoFrontal::Impaciente;
    else if(e==1 || e==2 || e==6 || e==7 || e==8) {
      if(!procurandoParede || rodadasBusca<2) reacaoFrontal=ReacaoFrontal::Neutra;
    }
  }
  if (buscaEsgotada && !strcmp(faseProtecao,"FRUSTRADA") && (classe==0 || classe==3))
    reacaoFrontal=ReacaoFrontal::Frustrada;
  if (nova) { classeAlertaProtecao = classe; inicioAlertaProtecao = agora; }
  reacaoAlertaProtecao = classe == 1 && (uint32_t(agora-inicioAlertaProtecao)>=900
      || !strcmp(faseProtecao,"BLOQUEADA")) ? 2 : classe;
  if (!classe && reflexoProtecaoAtivo()) reacaoAlertaProtecao = !strcmp(causaProtecao,"OBSTACULO") ? 3 : 1;
  if ((frenteEmEspera && reacaoFrontal==ReacaoFrontal::Impaciente) ||
      reacaoFrontal==ReacaoFrontal::Frustrada) reacaoAlertaProtecao=3;
  // Expressão não concede tração. Um bip inicial e depois respiros de8s.
  if (!motorEmUso() && !reflexoProtecaoAtivo() && classe
      && (!buscaEsgotada && (nova || uint32_t(agora-ultimoSomAlertaProtecao)>=8000)))
    sinalAlertaProtecao(agora,classe==3 ? perfilBuscaEmocional(emocao).somInicial : reacaoAlertaProtecao==2 ? 10 : 9);
}
bool aplicarReflexoProtecao(int e, int d, uint32_t agora) {
  e = ajustarPwmMotor(e); d = ajustarPwmMotor(d);
  if (!motorPendente && !motorAtivo) {
    // Cada troca de sentido passa por ponte cortada e wake de pelo menos 1ms.
    pararMotor(); iniciarTracao(true);
  }
  if (!aplicarTracaoMotor(e,d)) {
    motoresProntos = false; terminarProtecao("FALHA_PWM", agora); return false;
  }
  if (motorAtivo) { pwmEsquerdo=e; pwmDireito=d; }
  return true;
}
void iniciarProtecao(const char *causa, uint32_t seq, uint32_t agora) {
  pararMotorMotivo(causa); sequenciaMotor = seq; motorOrigemProtecao = seq;
  if (!strcmp(causa,"OBSTACULO")) {
    buscaFrontalRepetida = !strcmp(causaProtecao,"OBSTACULO")
        && (!strcmp(faseProtecao,"ESPERA_BUSCA") || !strcmp(faseProtecao,"CANCELADA") ||
            !strcmp(faseProtecao,"BLOQUEADA"));
    if(!buscaFrontalRepetida || !rodadasBusca) {
      reiniciarMemoriaBusca();
      emocaoParede=emocao; nivelParede=nivel;
      perfilParede=perfilBuscaEmocional(emocaoParede);
    }
    ladoBuscaFrontal = -ladoBuscaFrontal;
  }
  ++incidenteProtecao; causaProtecao = causa; inicioProtecao = agora;
  tentativasBuscaProtecao = 0;
  buscaInterrompidaPorBorda = false;
  recuosMedrososProtecao = 0;
  amostrasTrocaRiscoProtecao = 0;
  origemVigiaProtecao = seq == 0;
  travaProtecao = true; amostrasSegurasProtecao = 0;
  medoAteProtecao = agora + 3500;
  // Uma falha elétrica não é autorização para uma manobra cega.
  faseNovaProtecao(!strncmp(causa, "FALHA", 5) ? "BLOQUEADA" : "RECUANDO", agora);
  responder("HAZARD 1 %s %lu %lu %s\n", sessao, (unsigned long)seq,
      (unsigned long)incidenteProtecao, causa);
  // Alarme após o corte; borda assusta, parede irrita.
  atualizarAlertaProtecao(agora);
  sinalAlertaProtecao(agora,!strcmp(causa,"OBSTACULO") ? perfilParede.somInicial : 9);
}
const LeitorDistancia &referenciaProtecao() { return distancias[LAYLAY_SENSOR_BORDA ? 1 : 0]; }
bool superficieProtecaoConfirmada() { return !LAYLAY_SENSOR_BORDA || distancias[1].mm<=120; }
bool contarSeguraProtecao(uint32_t agora, bool histerese) {
  const char *risco = riscoProtecao(agora);
  bool segura = !strcmp(risco, "NENHUM")
      && (!histerese || superficieProtecaoConfirmada())
      && (strcmp(estadoDistancia(distancias[0], agora), "VALIDA")
          || distancias[0].mm > (histerese ? LIMITE_LIBERACAO_FRONTAL_MM : LIMITE_OBSTACULO_MM));
  if (!segura) { amostrasSegurasProtecao = 0; return false; }
  if (ultimaAmostraProtecao != referenciaProtecao().medidaEm) {
    ultimaAmostraProtecao = referenciaProtecao().medidaEm;
    if (amostrasSegurasProtecao < 3) ++amostrasSegurasProtecao;
  }
  return amostrasSegurasProtecao >= 3;
}
bool admitirMovimentoProtegido(uint32_t seq) {
  const char *risco = riscoProtecao(millis());
  bool reflexoAtivo = reflexoProtecaoAtivo();
  if (!buscaEsgotada && !reflexoAtivo && !strcmp(risco, "NENHUM") && !travaProtecao) return true;
  if (!reflexoAtivo && !travaProtecao) iniciarProtecao(risco, seq, millis());
  else {
    // A proteção já possui os PWM. Recusa correlacionada distingue essa
    // disputa normal de um MOTOR perdido; não reinicia o episódio local.
    sequenciaMotor = seq;
    responder("HAZARD 1 %s %lu %lu %s\n", sessao, (unsigned long)seq,
      (unsigned long)incidenteProtecao, strcmp(risco, "NENHUM") ? risco : "AGUARDANDO_ESTABILIDADE");
  }
  return false;
}
bool atualizarProtecaoCorporal(uint32_t agora) {
  atualizarAlertaProtecao(agora);
  if (vigiaProtecao && uint32_t(agora-ultimoVigiaProtecao)>=ttlVigiaProtecao) vigiaProtecao=false;
  if (buscaEsgotada) {
    // Sem retorno consistente pode indicar objeto removido, nao distancia
    // livre. So libera a espera; a marcha cautelosa normal exige novo MOTOR
    // autorizado, IMU estavel, vigia e protecao frontal ativa.
    if (motorEmUso()) pararMotorMotivo("DESCANSO_BUSCA");
    travaProtecao=true;
    if (!conectado || !vigiaProtecao || uint32_t(agora-ultimoPacote)>=ttl
        || !motoresProntos || !telaInicializada) {
      amostrasSaidaDescanso=amostrasSemEcoDescanso=0;
      semEcoDescansoDesde=0; return true;
    }
    if (strcmp(faseProtecao,"FRUSTRADA")) {
      faseNovaProtecao("FRUSTRADA",agora);
      ultimaAmostraDescanso=distancias[0].medidaEm;
      amostrasSaidaDescanso=amostrasSemEcoDescanso=0;
      semEcoDescansoDesde=0;
    }
    const bool passagemMedida=!strcmp(riscoProtecao(agora),"NENHUM")
        && !strcmp(estadoDistancia(distancias[0],agora),"VALIDA")
        && uint32_t(agora-distancias[0].medidaEm)<=150
        && distancias[0].mm>ESPACO_SAIDA_DECIDIDA_MM && superficieProtecaoConfirmada();
    const bool semEcoRecente=!strcmp(riscoProtecao(agora),"NENHUM")
        && !strcmp(estadoDistancia(distancias[0],agora),"INVALIDA")
        && (distancias[0].status==2 || distancias[0].status==4)
        && uint32_t(agora-distancias[0].medidaEm)<=150 && superficieProtecaoConfirmada();
    if (!passagemMedida) amostrasSaidaDescanso=0;
    if (!semEcoRecente) {amostrasSemEcoDescanso=0; semEcoDescansoDesde=0;}
    if (ultimaAmostraDescanso!=distancias[0].medidaEm) {
      ultimaAmostraDescanso=distancias[0].medidaEm;
      if(passagemMedida && amostrasSaidaDescanso<3)++amostrasSaidaDescanso;
      if(semEcoRecente) {
        if(!amostrasSemEcoDescanso)semEcoDescansoDesde=agora;
        if(amostrasSemEcoDescanso<12)++amostrasSemEcoDescanso;
      }
    }
    const bool ecoAusenteEstavel=amostrasSemEcoDescanso>=12 &&
        uint32_t(agora-semEcoDescansoDesde)>=1500;
    if((amostrasSaidaDescanso>=3 || ecoAusenteEstavel) && uint32_t(agora-descansoDesde)>=1200) {
      buscaEsgotada=false;
      reiniciarMemoriaBusca();
      travaProtecao=false;
      faseNovaProtecao("CONCLUIDA",agora);
      reacaoFrontal=passagemMedida?ReacaoFrontal::Aliviada:ReacaoFrontal::Neutra;
      frentePresente=false; frenteAte=agora+1200;
      amostrasSaidaDescanso=amostrasSemEcoDescanso=0;
      semEcoDescansoDesde=0;
    }
    return true;
  }
  if (!reflexoProtecaoAtivo()) {
    // A trava pertence ao episódio: não exigir frente livre para reconhecer
    // uma parede nova após a borda desaparecer. Isto não libera avanço.
    bool trocarParaParede=travaProtecao && !strcmp(faseProtecao,"BLOQUEADA")
        && (strcmp(causaProtecao,"OBSTACULO") || buscaInterrompidaPorBorda);
    bool repetirBusca=(!strcmp(faseProtecao,"ESPERA_BUSCA") ||
        (!strcmp(faseProtecao,"BLOQUEADA") && !strcmp(causaProtecao,"OBSTACULO")))
        && uint32_t(agora-inicioFaseProtecao)>=perfilParede.pausaRepeticao;
    const char *risco = riscoProtecao(agora);
    // Uma busca já iniciada usa o mesmo limiar para sair da espera e para
    // liberar a trava. Entre os dois limiares só cabe reavaliar, sem avançar.
    bool frenteAindaEstreita = repetirBusca && !strcmp(risco,"NENHUM") && frenteEstreitaParaBusca(agora);
    bool admitirBusca=(trocarParaParede || repetirBusca) && vigiaProtecao && conectado
        && uint32_t(agora-ultimoPacote)<ttl && motoresProntos && telaInicializada
        && (!strcmp(risco,"OBSTACULO") || frenteAindaEstreita) && superficieProtecaoConfirmada();
    if (!admitirBusca) {
      amostrasTrocaRiscoProtecao=0;
      ultimaTrocaRiscoProtecao=referenciaProtecao().medidaEm;
    }
    else if (ultimaTrocaRiscoProtecao!=referenciaProtecao().medidaEm) {
      ultimaTrocaRiscoProtecao=referenciaProtecao().medidaEm;
      if (++amostrasTrocaRiscoProtecao>=3) {
        if (repetirBusca && !strcmp(causaProtecao,"OBSTACULO")) {
          // Mesma parede: muda a direcao da varredura sem repetir o recuo.
          if(rodadasBusca>=limiteRodadasBusca()) {
            entrarDescansoBusca(agora); return true;
          }
          iniciarProtecao("OBSTACULO",0,agora);
          iniciarEstrategiaBusca(agora,sentidoGiroFrontal);
          sentidoGiroFrontal=estrategiaBusca.lado;
          tentativasBuscaProtecao=uint8_t(min(6u,rodadasBusca));
          frenteAntesGiro=distancias[0].mm;
          ultimaFrenteProtecao=ultimaAmostraProtecao=distancias[0].medidaEm;
          faseNovaProtecao("BUSCANDO",agora);
        } else iniciarProtecao("OBSTACULO",0,agora);
        return true;
      }
    }
    if (travaProtecao && contarSeguraProtecao(agora, true)) {
      travaProtecao = false; faseProtecao = "PRONTA";
    }
    // Busca esgotada/suspensa só recomeça pela admissão acima: concessão,
    // descanso e três leituras inferiores novas. STOP/falha não são apagados.
    if (motorEmUso() && conectado && uint32_t(agora - ultimoPacote) < ttl
        && !prazoMotorVencido(agora)) {
      const char *risco = riscoProtecao(agora);
      if (strcmp(risco, "NENHUM")) { iniciarProtecao(risco, sequenciaMotor, agora); return true; }
    }
    if (!motorEmUso() && !travaProtecao && vigiaProtecao && conectado
        && uint32_t(agora-ultimoPacote)<ttl && motoresProntos && telaInicializada
        && (!strcmp(riscoProtecao(agora),"OBSTACULO") || !strncmp(riscoProtecao(agora),"BORDA",5))) {
      iniciarProtecao(riscoProtecao(agora),0,agora); return true;
    }
    return false;
  }
  if (!conectado || !sessao[0] || uint32_t(agora - ultimoPacote) >= ttl
      || uint32_t(agora - inicioProtecao) >= 3000 || !motoresProntos || !telaInicializada || !telaPresente()) {
    terminarProtecao("CANCELADA", millis()); return true;
  }
  if (origemVigiaProtecao && !vigiaProtecao) {
    suspenderVigiaProtecao(agora); return true;
  }
  agora = millis();
  if (uint32_t(agora - ultimoPacote) >= ttl || uint32_t(agora - inicioProtecao) >= 3000) {
    terminarProtecao("CANCELADA", agora); return true;
  }
  // Falha do barramento durante uma manobra também corta a ponte.
  const char *f = estadoDistancia(distancias[0], agora), *b = estadoDistancia(distancias[1], agora);
  if ((strcmp(f,"VALIDA") && strcmp(f,"INVALIDA"))
      || (!strcmp(f,"INVALIDA") && distancias[0].status!=2 && distancias[0].status!=4)
      || (LAYLAY_SENSOR_BORDA && ((strcmp(b,"VALIDA") && strcmp(b,"INVALIDA"))
          || uint32_t(agora - distancias[1].medidaEm) > 75))
      || uint32_t(agora - distancias[0].medidaEm) > 150) {
    terminarProtecao("BLOQUEADA", agora); return true;
  }
  uint32_t idade = agora - inicioFaseProtecao;
  bool parede = !strcmp(causaProtecao,"OBSTACULO");
  if (parede && (!strcmp(riscoProtecao(agora),"BORDA")
      || !strcmp(riscoProtecao(agora),"BORDA_SEM_RETORNO"))) {
    buscaInterrompidaPorBorda=true;
    terminarProtecao("BLOQUEADA",agora); atualizarAlertaProtecao(agora); return true;
  }
  if (!strcmp(faseProtecao,"RECUANDO")) {
    if (idade >= 250) {
      if (!parede && strcmp(riscoProtecao(agora),"NENHUM")) faseNovaProtecao("ESPERA_MEDROSA",agora);
      else faseNovaProtecao("PAUSA", agora);
    }
    else aplicarReflexoProtecao(parede ? -160 : -120,parede ? -160 : -120,agora);
  } else if (!strcmp(faseProtecao,"ESPERA_MEDROSA")) {
    // Sem sensor traseiro: no máximo três passinhos adicionais de120ms,
    // separados por320ms parada. O pavor visual continua durante as pausas.
    if (!strcmp(riscoProtecao(agora),"NENHUM")) faseNovaProtecao("PAUSA",agora);
    else if (idade>=320) {
      if (recuosMedrososProtecao>=3) terminarProtecao("BLOQUEADA",agora);
      else { ++recuosMedrososProtecao; faseNovaProtecao("RECUO_MEDROSO",agora); sinalAlertaProtecao(agora,10); }
    }
  } else if (!strcmp(faseProtecao,"RECUO_MEDROSO")) {
    if (idade>=120) faseNovaProtecao("ESPERA_MEDROSA",agora);
    else aplicarReflexoProtecao(-110,-110,agora);
  } else if (!strcmp(faseProtecao,"PAUSA")) {
    if (idade >= (parede ? perfilParede.pausaInicial : 100)) {
      faseNovaProtecao(parede ? "BUSCANDO" : "GIRANDO", agora);
      tentativasBuscaProtecao = parede ? 1 : 0;
      if (parede) {
        iniciarEstrategiaBusca(agora,sentidoGiroFrontal ? sentidoGiroFrontal : -ladoBuscaFrontal);
        sentidoGiroFrontal=estrategiaBusca.lado;
        tentativasBuscaProtecao=uint8_t(min(6u,rodadasBusca));
        frenteAntesGiro = !strcmp(f,"VALIDA") ? distancias[0].mm : 0;
        sinalAlertaProtecao(agora,perfilParede.somBusca);
      }
      amostrasSegurasProtecao=0; ultimaFrenteProtecao=distancias[0].medidaEm;
      ultimaAmostraProtecao=referenciaProtecao().medidaEm;
    }
  } else if (!strcmp(faseProtecao,"BUSCANDO")) {
    // A leitura frontal roda junto da varredura, sem cortar nSLEEP
    // entre amostras. Tres amostras novas e validas liberam a saida.
    float yaw=0;
    if (!yawBuscaValido || !lerYawBusca(agora,yaw)) {
      reiniciarMemoriaBusca(); terminarProtecao("BLOQUEADA",agora); return true;
    }
    const float delta=yaw-yawInicioBusca;
    // Descobre o sinal real da montagem a partir de deslocamento observado.
    // A IMU mede amplitude relativa, nunca prova translacao ou espaco livre.
    if(!sinalYawRodada && fabsf(delta)>=12.f) {
      sinalYawRodada=delta>0?1:-1;
      sinalYawMotorBusca=sinalYawRodada*sentidoGiroFrontal;
    }
    const float progresso=sinalYawRodada?delta*sinalYawRodada:fabsf(delta);
    if(progresso>ultimoProgressoBusca)ultimoProgressoBusca=progresso;
    // Imobilidade ou retorno inesperado: nao insiste contra uma pessoa.
    if ((sinalYawRodada && ultimoProgressoBusca-progresso>18.f)
        || (idade>=850 && progresso<3.f)) {
      if(rodadasBusca>=limiteRodadasBusca()) entrarDescansoBusca(agora);
      else terminarProtecao("ESPERA_BUSCA",agora);
      return true;
    }
    if (distancias[0].medidaEm!=ultimaFrenteProtecao &&
        !strcmp(f,"VALIDA") && distancias[0].mm<=LIMITE_LIBERACAO_FRONTAL_MM)
      registrarSetorBusca(yaw,agora);
    if (idade>=BUSCA_PRIMEIRAS_AMOSTRAS_MS && progresso>=22.f &&
        distancias[0].medidaEm!=ultimaFrenteProtecao) {
      ultimaFrenteProtecao=distancias[0].medidaEm;
      if (!strcmp(f,"VALIDA")) contarSeguraProtecao(agora,true);
      else amostrasSegurasProtecao=0;
    }
    if (amostrasSegurasProtecao>=3) {
      // Inversao de uma roda: corte e wake obrigatorios antes de seguir.
      faseNovaProtecao("SEGUINDO",agora);
    } else if (progresso>=estrategiaBusca.graus-3.f || idade>=estrategiaBusca.prazo) {
      if(rodadasBusca>=limiteRodadasBusca()) {
        entrarDescansoBusca(agora);
        sinalAlertaProtecao(agora,11);
      } else terminarProtecao("ESPERA_BUSCA",agora);
    } else {
      const int pwm=pwmBuscaEmocional(perfilParede,nivelParede,rodadasBusca);
      aplicarReflexoProtecao(pwm*sentidoGiroFrontal,-pwm*sentidoGiroFrontal,agora);
    }
  } else if (!strcmp(faseProtecao,"CONFERINDO")) {
    // Não reutilizar leituras da orientação anterior nem avançar pelo relógio.
    bool novaFrente=distancias[0].medidaEm!=ultimaFrenteProtecao;
    if (novaFrente && referenciaProtecao().medidaEm!=ultimaAmostraProtecao) {
      ultimaFrenteProtecao=distancias[0].medidaEm;
      if (frenteAntesGiro && !strcmp(f,"VALIDA")
          && distancias[0].mm>=frenteAntesGiro+GANHO_BUSCA_FRONTAL_MM) {
        if (amostrasMelhoraFrontal<2) ++amostrasMelhoraFrontal;
      } else amostrasMelhoraFrontal=0;
      if (!strcmp(f,"VALIDA")) contarSeguraProtecao(agora,true);
      else amostrasSegurasProtecao=0;
    }
    if (amostrasSegurasProtecao>=3) faseNovaProtecao("SEGUINDO",agora);
    else if (idade>=160) {
      if (tentativasBuscaProtecao>=limiteRodadasBusca()) entrarDescansoBusca(agora);
      else {
        // Só insiste no primeiro sentido se houver ganho nas novas leituras.
        if (tentativasBuscaProtecao!=1 || amostrasMelhoraFrontal<2)
          sentidoGiroFrontal = -ladoBuscaFrontal;
        ++tentativasBuscaProtecao; faseNovaProtecao("BUSCANDO",agora);
        sinalAlertaProtecao(agora,perfilParede.somBusca);
        amostrasSegurasProtecao=0;
      }
    }
  } else if (!strcmp(faseProtecao,"GIRANDO")) {
    // Estimativa por tempo; não afirma 180 graus nem posição conhecida.
    if (idade >= 900) {
      faseNovaProtecao("VERIFICANDO", agora); amostrasSegurasProtecao = 0;
      ultimaAmostraProtecao = referenciaProtecao().medidaEm;
    } else aplicarReflexoProtecao(140,-140,agora);
  } else if (!strcmp(faseProtecao,"VERIFICANDO")) {
    if (contarSeguraProtecao(agora, false)) faseNovaProtecao("SEGUINDO", agora);
    else if (idade >= 500) terminarProtecao("BLOQUEADA", agora);
  } else if (!strcmp(faseProtecao,"SEGUINDO")) {
    const char *risco = riscoProtecao(agora);
    if (parede && frenteEstreitaParaBusca(agora)) terminarProtecao("ESPERA_BUSCA",agora);
    else if (strcmp(risco,"NENHUM") || (parede && strcmp(f,"VALIDA")))
      terminarProtecao("BLOQUEADA",agora);
    else {
      // Na segunda tentativa ou depois dela, só alonga a saída enquanto
      // houver espaço frontal medido. O piso de partida continua no driver.
      const bool saidaDecidida = parede && tentativasBuscaProtecao > 1
          && distancias[0].mm >= ESPACO_SAIDA_DECIDIDA_MM;
      const uint16_t duracao = 400;
      // A frente deve continuar medida e livre; o perfil nao muda limiares.
      const int tetoSaida=emocaoParede==2||emocaoParede==6?175:
          emocaoParede==3?205:emocaoParede==1||emocaoParede==4?200:190;
      const int pwm = saidaDecidida ? 170 + int(min(idade,uint32_t(240)))*(tetoSaida-170)/240 : 120;
      if (idade >= duracao) {
        terminarProtecao("CONCLUIDA",agora);
        if(parede) {
          reiniciarMemoriaBusca();
          reacaoFrontal=ReacaoFrontal::Aliviada; frenteAte=agora+900; frentePresente=false;
          sinalAlertaProtecao(agora,0);
        }
      }
      else aplicarReflexoProtecao(pwm,pwm,agora);
    }
  }
  return true;
}
#else
void reiniciarMemoriaBusca() {}
bool reflexoProtecaoAtivo() { return false; }
bool atualizarProtecaoCorporal(uint32_t) { return false; }
bool admitirMovimentoProtegido(uint32_t) { return true; }
void cancelarProtecaoCorporal() {}
bool medoProtecaoCorporal(uint32_t) { return false; }
int expressaoProtecaoCorporal(uint32_t) { return 0; }
ReacaoFrontal expressaoFrontal() { return ReacaoFrontal::Neutra; }
float olharEsperaFrontal(uint32_t) { return 0; }
#endif
void processarVigiaProtecao(const char *entrada) {
  uint32_t seq,ativo,tempo; char pacote[128],*campos[6];
  if (!separarCampos(entrada,pacote,sizeof(pacote),campos,6)
      || strcmp(campos[1],"1") || strcmp(campos[2],sessao) || !sessao[0]
      || !decimalSemSinal(campos[3],seq) || !seq
      || !decimalSemSinal(campos[4],ativo) || ativo>1
      || !decimalSemSinal(campos[5],tempo) || tempo<500 || tempo>1500
      || !conectado || uint32_t(millis()-ultimoPacote)>=ttl) {
    responderLinha("ERROR 1 VIGIA_INVALIDA"); return;
  }
#if LAYLAY_PROTECAO_CORPORAL
  if (strcmp(sessaoVigiaProtecao,sessao)) {
    strcpy(sessaoVigiaProtecao,sessao); sequenciaVigiaProtecao=0;
    reiniciarMemoriaBusca();
    novaConcessaoVigiaPendente=true;
  }
  if (seq<=sequenciaVigiaProtecao) { responderLinha("ERROR 1 VIGIA_REPLAY"); return; }
  sequenciaVigiaProtecao=seq; ultimoVigiaProtecao=millis(); ttlVigiaProtecao=tempo;
  vigiaProtecao=ativo==1;
  if (vigiaProtecao && novaConcessaoVigiaPendente) {
    // A manobra da sessão antiga terminou; somente esta concessão NOVA pode
    // admitir outro episódio. Heartbeats da mesma sessão não repetem recuos.
    if (!manuseioBloqueiaMotor(millis()) && !motorEmUso() && !reflexoProtecaoAtivo()) {
      pararMotor();
      const bool mesmaParede = travaProtecao && !strcmp(causaProtecao,"OBSTACULO")
          && (!strcmp(riscoProtecao(millis()),"OBSTACULO") || frenteEstreitaParaBusca(millis()));
      faseProtecao=buscaEsgotada?"FRUSTRADA":mesmaParede?"ESPERA_BUSCA":"PRONTA";
      travaProtecao=buscaEsgotada||mesmaParede;
      inicioFaseProtecao=millis();
      amostrasSegurasProtecao=amostrasTrocaRiscoProtecao=0;
      tentativasBuscaProtecao=recuosMedrososProtecao=0;
      novaConcessaoVigiaPendente=false;
    }
  }
  if (!vigiaProtecao) suspenderVigiaProtecao(millis());
  responder("SENTRYACK 1 %s %lu %lu\n",sessao,(unsigned long)seq,(unsigned long)ativo);
#else
  responderLinha("ERROR 1 VIGIA_DESABILITADA");
#endif
}
void processarConsultaProtecao(const char *entrada) {
  uint32_t seq; char pacote[80], *campos[3];
  if (!separarCampos(entrada,pacote,sizeof(pacote),campos,3)
      || strcmp(campos[1],"1") || !decimalSemSinal(campos[2],seq) || !seq) {
    responderLinha("ERROR 1 GUARD_INVALIDA"); return;
  }
#if LAYLAY_PROTECAO_CORPORAL
  const char *expressoes[] = {"NENHUMA","MEDO","PAVOR","IRRITADA","ALERTA"};
  responder("GUARD 1 %lu %s %lu %lu %s %s 130 100 %s %u %u\n", (unsigned long)seq,
    sessao[0] ? sessao : "SEMSESS", (unsigned long)incidenteProtecao, (unsigned long)motorOrigemProtecao,
    riscoProtecao(millis()), faseProtecao, expressoes[expressaoProtecaoCorporal(millis())],
    unsigned(tentativasBuscaProtecao),vigiaProtecao ? 1u : 0u);
#else
  responderLinha("ERROR 1 GUARD_DESABILITADA");
#endif
}
