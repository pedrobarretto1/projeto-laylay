#pragma once
// Reflexo finito do executor. Medir não concede uma sessão nem inicia passeio.
#ifndef LAYLAY_PROTECAO_CORPORAL
#define LAYLAY_PROTECAO_CORPORAL 0
#endif
#ifndef LAYLAY_EXPLORACAO_VIRTUAL
#define LAYLAY_EXPLORACAO_VIRTUAL 0
#endif
#if LAYLAY_PROTECAO_CORPORAL && !LAYLAY_SENSORES_DISTANCIA
#error "Protecao exige os dois sensores"
#endif
#if LAYLAY_PROTECAO_CORPORAL
#if LAYLAY_EXPLORACAO_VIRTUAL && LAYLAY_IMU
bool orientacaoParaMeiaVolta(uint32_t agora, float &yaw);
#endif
constexpr uint16_t LIMITE_BORDA_MM = 130, LIMITE_OBSTACULO_MM = 100;
constexpr uint16_t LIMITE_LIBERACAO_FRONTAL_MM = 120, GANHO_BUSCA_FRONTAL_MM = 15;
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
uint16_t duracaoRecuoFrontalMs = 250;
int ladoBuscaFrontal = -1;
bool buscaFrontalRepetida = false;
bool meiaVoltaFrontal = false;
float yawAntesDaBusca = 0;
bool yawAntesDaBuscaValido = false;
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
  pararMotor(); faseProtecao = fase; inicioFaseProtecao = agora;
}
void terminarProtecao(const char *fase, uint32_t agora) {
  faseNovaProtecao(fase, agora); medoAteProtecao = agora + 2200;
}
void cancelarProtecaoCorporal() {
  vigiaProtecao = false;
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
#if LAYLAY_EXPLORACAO_VIRTUAL
  if (!strcmp(causaProtecao,"OBSTACULO")) {
    if (!strcmp(faseProtecao,"PAUSA")) return 4.0f * ladoBuscaFrontal;
    if (!strcmp(faseProtecao,"BUSCANDO") || (meiaVoltaFrontal && !strcmp(faseProtecao,"GIRANDO")))
      return 5.0f * sentidoGiroFrontal;
  }
#endif
  if (!vigiaProtecao || strcmp(faseProtecao,"ESPERA_BUSCA")
      || reacaoFrontal!=ReacaoFrontal::Impaciente) return 0;
  const uint32_t espera = agora - inicioFaseProtecao;
#if LAYLAY_EXPLORACAO_VIRTUAL
  if (espera >= 350 && espera < 1250) return ladoBuscaFrontal * 3.5f;
#endif
  // Fica de olho no obstáculo, depois olha para onde faria a nova tentativa.
  return espera<2400 ? 0.0f : -ladoBuscaFrontal*5.0f;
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
  atualizarReacaoFrontal(agora,classe==3 || frenteEmEspera,classe==0 || classe==3);
  if (nova) { classeAlertaProtecao = classe; inicioAlertaProtecao = agora; }
  reacaoAlertaProtecao = classe == 1 && (uint32_t(agora-inicioAlertaProtecao)>=900
      || !strcmp(faseProtecao,"BLOQUEADA")) ? 2 : classe;
  if (!classe && reflexoProtecaoAtivo()) reacaoAlertaProtecao = !strcmp(causaProtecao,"OBSTACULO") ? 3 : 1;
  if (frenteEmEspera && reacaoFrontal==ReacaoFrontal::Impaciente) reacaoAlertaProtecao=3;
  // Expressão não concede tração. Um bip inicial e depois respiros de8s.
  if (!motorEmUso() && !reflexoProtecaoAtivo() && classe
      && (nova || uint32_t(agora-ultimoSomAlertaProtecao)>=8000))
    sinalAlertaProtecao(agora,classe==3 ? 11 : reacaoAlertaProtecao==2 ? 10 : 9);
}
bool aplicarReflexoProtecao(int e, int d, uint32_t agora) {
  e = ajustarPwmMotor(e); d = ajustarPwmMotor(d);
  if (!motorPendente && !motorAtivo) {
    // Cada troca de sentido passa por ponte cortada e wake de pelo menos 1ms.
    pararMotor(); digitalWrite(PINO_NSLEEP, HIGH);
    inicioWakeMicros = micros(); motorPendente = true;
  }
  if (uint32_t(micros() - inicioWakeMicros) < 1000) return true;
  if (!escreverPwmMotores(e, d)) {
    motoresProntos = false; terminarProtecao("FALHA_PWM", agora); return false;
  }
  pwmEsquerdo = e; pwmDireito = d; motorPendente = false; motorAtivo = true;
  return true;
}
void iniciarProtecao(const char *causa, uint32_t seq, uint32_t agora) {
  pararMotor(); sequenciaMotor = seq; motorOrigemProtecao = seq;
  if (!strcmp(causa,"OBSTACULO")) {
    buscaFrontalRepetida = !strcmp(faseProtecao,"ESPERA_BUSCA") && !strcmp(causaProtecao,"OBSTACULO");
    ladoBuscaFrontal = -ladoBuscaFrontal;
    duracaoRecuoFrontalMs = !buscaFrontalRepetida &&
        !strcmp(estadoDistancia(distancias[0], agora),"VALIDA") && distancias[0].mm > 65 ? 170 : 250;
  }
  ++incidenteProtecao; causaProtecao = causa; inicioProtecao = agora;
  meiaVoltaFrontal = false;
  yawAntesDaBuscaValido = false;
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
  sinalAlertaProtecao(agora,!strcmp(causa,"OBSTACULO") ? 11 : 9);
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
  if (!reflexoAtivo && !strcmp(risco, "NENHUM") && !travaProtecao) return true;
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
  if (!reflexoProtecaoAtivo()) {
    // A trava pertence ao episódio: não exigir frente livre para reconhecer
    // uma parede nova após a borda desaparecer. Isto não libera avanço.
    bool trocarParaParede=travaProtecao && !strcmp(faseProtecao,"BLOQUEADA")
        && (strcmp(causaProtecao,"OBSTACULO") || buscaInterrompidaPorBorda);
    bool repetirBusca=!strcmp(faseProtecao,"ESPERA_BUSCA")
        && uint32_t(agora-inicioFaseProtecao)>=4000;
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
      if (++amostrasTrocaRiscoProtecao>=3) { iniciarProtecao("OBSTACULO",0,agora); return true; }
    }
    if (travaProtecao && contarSeguraProtecao(agora, true)) {
      travaProtecao = false; faseProtecao = "PRONTA";
    }
    // Busca esgotada/suspensa só recomeça pela admissão acima: concessão,
    // descanso e três leituras inferiores novas. STOP/falha não são apagados.
    if (motorEmUso() && conectado && uint32_t(agora - ultimoPacote) < ttl
        && uint32_t(agora - inicioMotor) < duracaoMotor) {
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
      || !motoresProntos || !telaInicializada || !telaPresente()) {
    terminarProtecao("CANCELADA", millis()); return true;
  }
  if (meiaVoltaFrontal && !vigiaProtecao) {
    terminarProtecao("ESPERA_BUSCA", agora); return true;
  }
  if (origemVigiaProtecao && !vigiaProtecao) {
    suspenderVigiaProtecao(agora); return true;
  }
  agora = millis();
  if (uint32_t(agora - ultimoPacote) >= ttl) {
    terminarProtecao("CANCELADA", agora); return true;
  }
  if (uint32_t(agora - inicioProtecao) >= 3000) {
    // Esgotar a manobra de um obstáculo corta os motores, mas a vigia
    // ainda pode reavaliar o espaço depois do repouso e de leituras novas.
    bool reavaliar = LAYLAY_EXPLORACAO_VIRTUAL && vigiaProtecao && !strcmp(causaProtecao,"OBSTACULO");
    terminarProtecao(reavaliar ? "ESPERA_BUSCA" : "CANCELADA", agora); return true;
  }
  // Falha do barramento durante uma manobra também corta a ponte.
  const char *f = estadoDistancia(distancias[0], agora), *b = estadoDistancia(distancias[1], agora);
  if ((strcmp(f,"VALIDA") && strcmp(f,"INVALIDA"))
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
    if (idade >= (LAYLAY_EXPLORACAO_VIRTUAL && parede ? duracaoRecuoFrontalMs : 250)) {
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
    if (LAYLAY_EXPLORACAO_VIRTUAL && parede && !strcmp(f,"VALIDA")
        && contarSeguraProtecao(agora,true)) {
      // Um obstáculo passageiro precisa só de recuo e conferência.
      terminarProtecao("CONCLUIDA",agora);
    } else if (idade >= (LAYLAY_EXPLORACAO_VIRTUAL && parede ? 140u : 100u)) {
      faseNovaProtecao(parede ? "BUSCANDO" : "GIRANDO", agora);
      tentativasBuscaProtecao = parede ? 1 : 0;
      if (parede) {
        sentidoGiroFrontal = ladoBuscaFrontal;
        frenteAntesGiro = !strcmp(f,"VALIDA") ? distancias[0].mm : 0;
#if LAYLAY_EXPLORACAO_VIRTUAL && LAYLAY_IMU
        yawAntesDaBuscaValido = orientacaoParaMeiaVolta(agora,yawAntesDaBusca);
#endif
        sinalAlertaProtecao(agora,12);
      }
      amostrasSegurasProtecao=0; ultimaFrenteProtecao=distancias[0].medidaEm;
      ultimaAmostraProtecao=referenciaProtecao().medidaEm;
    }
  } else if (!strcmp(faseProtecao,"BUSCANDO")) {
    const uint16_t passagem[] = {160,240,400,320};
    const uint16_t novaPassagem[] = {240,220,460,320};
    const auto *tempos = buscaFrontalRepetida ? novaPassagem : passagem;
    const uint16_t tempo = tempos[tentativasBuscaProtecao-1];
    if (idade >= (LAYLAY_EXPLORACAO_VIRTUAL ? max(tempo,uint16_t(300)) : tempo)) {
      faseNovaProtecao("CONFERINDO",agora); amostrasSegurasProtecao=0;
      amostrasMelhoraFrontal=0;
      ultimaFrenteProtecao=distancias[0].medidaEm; ultimaAmostraProtecao=referenciaProtecao().medidaEm;
    } else {
      aplicarReflexoProtecao(170*sentidoGiroFrontal,-170*sentidoGiroFrontal,agora);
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
      if (!LAYLAY_EXPLORACAO_VIRTUAL || !strcmp(f,"VALIDA")) contarSeguraProtecao(agora,true);
      else amostrasSegurasProtecao=0;
    }
    if (amostrasSegurasProtecao>=3) faseNovaProtecao("SEGUINDO",agora);
    else if (idade>=160) {
#if LAYLAY_EXPLORACAO_VIRTUAL && LAYLAY_IMU
      float yawAtual;
      if (vigiaProtecao && yawAntesDaBuscaValido
          && frenteEstreitaParaBusca(agora) && amostrasMelhoraFrontal<2
          && orientacaoParaMeiaVolta(agora,yawAtual)) {
        // Reaproveita o progresso do giro e fecha a meia-volta na IMU.
        meiaVoltaFrontal = true;
        faseNovaProtecao("GIRANDO",agora);
        return true;
      }
#endif
      if (tentativasBuscaProtecao>=4) terminarProtecao("ESPERA_BUSCA",agora);
      else {
        // Só insiste no primeiro sentido se houver ganho nas novas leituras.
        if (tentativasBuscaProtecao!=1 || amostrasMelhoraFrontal<2)
          sentidoGiroFrontal = -ladoBuscaFrontal;
#if LAYLAY_EXPLORACAO_VIRTUAL && LAYLAY_IMU
        yawAntesDaBuscaValido = orientacaoParaMeiaVolta(agora,yawAntesDaBusca);
#endif
        ++tentativasBuscaProtecao; faseNovaProtecao("BUSCANDO",agora);
        sinalAlertaProtecao(agora,12);
        amostrasSegurasProtecao=0;
      }
    }
  } else if (!strcmp(faseProtecao,"GIRANDO")) {
#if LAYLAY_EXPLORACAO_VIRTUAL && LAYLAY_IMU
    if (meiaVoltaFrontal) {
      float yawAtual = yawAntesDaBusca;
      const bool orientacaoValida = orientacaoParaMeiaVolta(agora,yawAtual);
      const float progresso = (yawAtual - yawAntesDaBusca) * -sentidoGiroFrontal;
      if (!orientacaoValida
          || progresso < -12 || (idade>=750 && progresso<25)) {
        terminarProtecao("ESPERA_BUSCA",agora);
      } else if (progresso >= 177) {
        faseNovaProtecao("VERIFICANDO",agora);
        amostrasSegurasProtecao=0;
        ultimaAmostraProtecao=referenciaProtecao().medidaEm;
      } else {
        aplicarReflexoProtecao(255*sentidoGiroFrontal,-255*sentidoGiroFrontal,agora);
      }
      return true;
    }
#endif
    // Estimativa por tempo; não afirma 180 graus nem posição conhecida.
    if (idade >= 900) {
      faseNovaProtecao("VERIFICANDO", agora); amostrasSegurasProtecao = 0;
      ultimaAmostraProtecao = referenciaProtecao().medidaEm;
    } else aplicarReflexoProtecao(140,-140,agora);
  } else if (!strcmp(faseProtecao,"VERIFICANDO")) {
    if (meiaVoltaFrontal && strcmp(f,"VALIDA")) amostrasSegurasProtecao=0;
    else if (contarSeguraProtecao(agora, meiaVoltaFrontal)) faseNovaProtecao("SEGUINDO", agora);
    if (!strcmp(faseProtecao,"VERIFICANDO") && idade >= 500)
      terminarProtecao(meiaVoltaFrontal ? "ESPERA_BUSCA" : "BLOQUEADA", agora);
  } else if (!strcmp(faseProtecao,"SEGUINDO")) {
    const char *risco = riscoProtecao(agora);
    if (parede && !strcmp(risco,"OBSTACULO")) terminarProtecao("ESPERA_BUSCA",agora);
    else if (strcmp(risco,"NENHUM") || (meiaVoltaFrontal && strcmp(f,"VALIDA")))
      terminarProtecao("BLOQUEADA",agora);
    else if (idade >= 400) terminarProtecao("CONCLUIDA",agora);
    else aplicarReflexoProtecao(120,120,agora);
  }
  return true;
}
#else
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
    novaConcessaoVigiaPendente=true;
  }
  if (seq<=sequenciaVigiaProtecao) { responderLinha("ERROR 1 VIGIA_REPLAY"); return; }
  sequenciaVigiaProtecao=seq; ultimoVigiaProtecao=millis(); ttlVigiaProtecao=tempo;
  vigiaProtecao=ativo==1;
  if (vigiaProtecao && novaConcessaoVigiaPendente) {
    // A manobra da sessão antiga terminou; somente esta concessão NOVA pode
    // admitir outro episódio. Heartbeats da mesma sessão não repetem recuos.
    pararMotor(); faseProtecao="PRONTA"; travaProtecao=false;
    amostrasSegurasProtecao=amostrasTrocaRiscoProtecao=0;
    tentativasBuscaProtecao=recuosMedrososProtecao=0;
    novaConcessaoVigiaPendente=false;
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
