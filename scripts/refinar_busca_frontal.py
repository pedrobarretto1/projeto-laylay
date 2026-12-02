from pathlib import Path
import datetime,shutil
root=Path(__file__).resolve().parents[1]
files={'guard':root/'firmware/rosto_laylay/protecao_corporal.h','fw':root/'firmware/rosto_laylay/rosto_laylay.ino','plan':root/'mente_laylay/autonomia/companhia_corporal.py'}
s={k:p.read_text(encoding='utf-8') for k,p in files.items()}
def rep(k,a,b):
 assert s[k].count(a)==1,(k,a[:100],s[k].count(a))
 s[k]=s[k].replace(a,b,1)
rep('guard','constexpr uint16_t ESPACO_SAIDA_DECIDIDA_MM = 220;','''constexpr uint16_t ESPACO_SAIDA_DECIDIDA_MM = 220;
// Varredura em movimento. Uma rodada continua tem prazo finito e
// nao repete marcha a re sem sensor traseiro.
constexpr uint16_t BUSCA_VARREDURA_MS=1950, BUSCA_PRIMEIRAS_AMOSTRAS_MS=260;
constexpr uint16_t BUSCA_REAVALIAR_MS=700;
static_assert(250+100+BUSCA_VARREDURA_MS+400<3000,"Rodada dentro do limite do reflexo");''')
rep('guard','''  vigiaProtecao = false;
  if (reflexoProtecaoAtivo() || travaProtecao || !strcmp(faseProtecao,"ESPERA_BUSCA")) terminarProtecao("CANCELADA", millis());''','''  vigiaProtecao = false;
  // STOP continua cortando tudo. Apenas outro SENTRY autorizado e
  // correlacionado pode conceder nova busca apos esta interrupcao.
  novaConcessaoVigiaPendente=true;
  if (reflexoProtecaoAtivo() || travaProtecao || !strcmp(faseProtecao,"ESPERA_BUSCA")) terminarProtecao("CANCELADA", millis());''')
rep('guard','''float olharEsperaFrontal(uint32_t agora) {
  if (!vigiaProtecao || strcmp(faseProtecao,"ESPERA_BUSCA")
      || reacaoFrontal!=ReacaoFrontal::Impaciente) return 0;
  const uint32_t espera = agora - inicioFaseProtecao;
  // Fica de olho no obstáculo, depois olha para onde faria a nova tentativa.
  return espera<2400 ? 0.0f : -ladoBuscaFrontal*5.0f;
}''','''float olharEsperaFrontal(uint32_t agora) {
  if (!strcmp(causaProtecao,"OBSTACULO") && !strcmp(faseProtecao,"BUSCANDO"))
    return sentidoGiroFrontal*5.0f;
  if (!vigiaProtecao || strcmp(faseProtecao,"ESPERA_BUSCA")
      || reacaoFrontal!=ReacaoFrontal::Impaciente) return 0;
  return uint32_t(agora-inicioFaseProtecao)<350 ? 0.0f : -ladoBuscaFrontal*5.0f;
}''')
rep('guard','''  atualizarReacaoFrontal(agora,classe==3 || frenteEmEspera,classe==0 || classe==3);''','''  const bool procurandoParede = !strcmp(causaProtecao,"OBSTACULO")
      && (!strcmp(faseProtecao,"BUSCANDO") || !strcmp(faseProtecao,"CONFERINDO"));
  atualizarReacaoFrontal(agora,classe==3 || frenteEmEspera || procurandoParede,classe==0 || classe==3);
  // Irritacao visual cresce durante a busca, mesmo com ecos intermitentes.
  if (procurandoParede && (buscaFrontalRepetida || uint32_t(agora-inicioProtecao)>=1250))
    reacaoFrontal=ReacaoFrontal::Impaciente;''')
rep('guard','''    bool repetirBusca=!strcmp(faseProtecao,"ESPERA_BUSCA")
        && uint32_t(agora-inicioFaseProtecao)>=4000;''','''    bool repetirBusca=!strcmp(faseProtecao,"ESPERA_BUSCA")
        && uint32_t(agora-inicioFaseProtecao)>=BUSCA_REAVALIAR_MS;''')
rep('guard','''      if (++amostrasTrocaRiscoProtecao>=3) { iniciarProtecao("OBSTACULO",0,agora); return true; }''','''      if (++amostrasTrocaRiscoProtecao>=3) {
        if (repetirBusca && !strcmp(causaProtecao,"OBSTACULO")) {
          // Mesma parede: muda a direcao da varredura sem repetir o recuo.
          iniciarProtecao("OBSTACULO",0,agora);
          sentidoGiroFrontal=ladoBuscaFrontal; tentativasBuscaProtecao=2;
          frenteAntesGiro=distancias[0].mm;
          ultimaFrenteProtecao=ultimaAmostraProtecao=distancias[0].medidaEm;
          faseNovaProtecao("BUSCANDO",agora);
        } else iniciarProtecao("OBSTACULO",0,agora);
        return true;
      }''')
a=s['guard'].index('    const uint16_t passagem[] = {160,240,400,320};')
b=s['guard'].index('  } else if (!strcmp(faseProtecao,"CONFERINDO")) {',a)
s['guard']=s['guard'][:a]+'''    // A leitura frontal roda junto da varredura, sem cortar nSLEEP
    // entre amostras. Tres amostras novas e validas liberam a saida.
    if (idade>=BUSCA_PRIMEIRAS_AMOSTRAS_MS &&
        distancias[0].medidaEm!=ultimaFrenteProtecao) {
      ultimaFrenteProtecao=distancias[0].medidaEm;
      if (!strcmp(f,"VALIDA")) contarSeguraProtecao(agora,true);
      else amostrasSegurasProtecao=0;
    }
    if (amostrasSegurasProtecao>=3) {
      // Inversao de uma roda: corte e wake obrigatorios antes de seguir.
      faseNovaProtecao("SEGUINDO",agora);
    } else if (idade>=BUSCA_VARREDURA_MS) {
      terminarProtecao("ESPERA_BUSCA",agora);
    } else {
      aplicarReflexoProtecao(170*sentidoGiroFrontal,-170*sentidoGiroFrontal,agora);
    }
'''+s['guard'][b:]
rep('guard','''    if (parede && frenteEstreitaParaBusca(agora)) terminarProtecao("ESPERA_BUSCA",agora);''','''    if (parede && frenteEstreitaParaBusca(agora)) terminarProtecao("ESPERA_BUSCA",agora);''')
# Limit following after a sweep so max episode duration remains 3s.
rep('guard','''      const uint16_t duracao = saidaDecidida ? 650 : 400;''','''      const uint16_t duracao = saidaDecidida ? 400 : 400;''')
# Recovery after handling / STOP: only a new, validated SENTRY, not a timer alone.
rep('guard','''    pararMotor(); faseProtecao="PRONTA"; travaProtecao=false;
    amostrasSegurasProtecao=amostrasTrocaRiscoProtecao=0;
    tentativasBuscaProtecao=recuosMedrososProtecao=0;
    novaConcessaoVigiaPendente=false;''','''    if (!manuseioBloqueiaMotor(millis()) && !motorEmUso() && !reflexoProtecaoAtivo()) {
      pararMotor();
      const bool mesmaParede = travaProtecao && !strcmp(causaProtecao,"OBSTACULO")
          && (!strcmp(riscoProtecao(millis()),"OBSTACULO") || frenteEstreitaParaBusca(millis()));
      faseProtecao=mesmaParede?"ESPERA_BUSCA":"PRONTA";
      travaProtecao=mesmaParede;
      inicioFaseProtecao=millis();
      amostrasSegurasProtecao=amostrasTrocaRiscoProtecao=0;
      tentativasBuscaProtecao=recuosMedrososProtecao=0;
      novaConcessaoVigiaPendente=false;
    }''')
# When physically handled, finish the active protection round rather than
# leaving a stale phase with a running time limit; fresh SENTRY required.
rep('fw','''  if (manuseioBloqueiaMotor(agora)) { interromperMotorPorManuseio(); return; }''','''  if (manuseioBloqueiaMotor(agora)) {
    interromperMotorPorManuseio();
    if (reflexoProtecaoAtivo()) cancelarProtecaoCorporal();
    return;
  }''')
# Keep authorization alive in narrow 100-120mm band and when a correlated
# wall sweep is active with fresh no-return; this authorizes local search,
# not forward motion and not stale/fault data.
rep('plan','''                and p.get("risco") == "OBSTACULO" and f.get("estado") == "VALIDA"
                and type(f.get("mm")) is int and 0 < f["mm"] <= 100
                and type(f.get("idade_ms")) is int and 0 <= f["idade_ms"] <= 300''','''                and (p.get("risco") == "OBSTACULO" or
                     p.get("risco") == "NENHUM" and p.get("fase") in
                       {"RECUANDO","PAUSA","BUSCANDO","CONFERINDO","SEGUINDO","ESPERA_BUSCA","CANCELADA"})
                and ((f.get("estado") == "VALIDA" and type(f.get("mm")) is int
                      and 0 < f["mm"] <= 120)
                     or (p.get("reflexo_ativo") is True and f.get("estado") == "INVALIDA"
                         and f.get("status") in {2,4}))
                and type(f.get("idade_ms")) is int and 0 <= f["idade_ms"] <= 300''')
# Treat expected handling as an interruption, not transport failure/backoff.
rep('plan','''                                              "rota_fim:ROTA_SENSOR", "rota_fim:ROTA_GUARDA"}):''','''                                              "rota_fim:ROTA_SENSOR", "rota_fim:ROTA_GUARDA",
                                              "rota_fim:MANUSEIO"}):''')
backup=root/'artifacts/rosto_oled'/('antes_busca_frontal_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
backup.mkdir(parents=True)
for p in files.values():shutil.copy2(p,backup/p.name)
build=root/'artifacts/rosto_oled/rota_viva_v3/build'
for n in ('rosto_laylay.ino.bin','rosto_laylay.ino.partitions.bin','rosto_laylay.ino.bootloader.bin','build.options.json'):shutil.copy2(build/n,backup/n)
for k,p in files.items():p.write_text(s[k],encoding='utf-8')
print('BACKUP:',backup)
