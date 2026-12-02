from pathlib import Path
import shutil,datetime
root=Path(__file__).resolve().parents[1]
files={'guard':root/'firmware/rosto_laylay/protecao_corporal.h','adapt':root/'firmware/rosto_laylay/busca_adaptativa.h'}
s={k:p.read_text(encoding='utf-8') for k,p in files.items()}
def rep(k,a,b):
 assert s[k].count(a)==1,(k,a[:100],s[k].count(a))
 s[k]=s[k].replace(a,b,1)
rep('adapt','constexpr uint16_t PRAZOS_BUSCA[]={650,1050,1600,850,1350,1950};','constexpr uint16_t PRAZOS_BUSCA[]={1000,1400,1800,1200,1600,1950};')
rep('adapt','''constexpr int custoBusca(const uint8_t *bloqueios,int yaw,int lado,int graus) {''','''constexpr int custoBusca(const uint8_t *bloqueios,int yaw,int lado,int graus,int sinal=-1) {''')
rep('adapt','''return 2*bloqueios[setorBusca(yaw-lado*graus)] +
      bloqueios[setorBusca(yaw-lado*graus/2)];''','''return 2*bloqueios[setorBusca(yaw+sinal*lado*graus)] +
      bloqueios[setorBusca(yaw+sinal*lado*graus/2)];''')
rep('adapt','''constexpr EstrategiaBusca escolherBusca(unsigned rodada,int yaw,int anterior,const uint8_t *bloqueios) {''','''constexpr EstrategiaBusca escolherBusca(unsigned rodada,int yaw,int anterior,const uint8_t *bloqueios,int sinal=-1) {''')
rep('adapt','''int e=custoBusca(bloqueios,yaw,1,a), d=custoBusca(bloqueios,yaw,-1,a);''','''int e=custoBusca(bloqueios,yaw,1,a,sinal), d=custoBusca(bloqueios,yaw,-1,a,sinal);''')
rep('guard','''unsigned amostrasSaidaDescanso=0;''','''unsigned amostrasSaidaDescanso=0;
uint32_t semEcoDescansoDesde=0;
unsigned amostrasSemEcoDescanso=0;
int sinalYawMotorBusca=0;
int sinalYawRodada=0;
float ultimoProgressoBusca=0;''')
rep('guard','''rodadasBusca=0; memoriaBuscaEm=0; setoresVistosRodada=0; yawBuscaValido=false;''','''rodadasBusca=0; memoriaBuscaEm=0; setoresVistosRodada=0; yawBuscaValido=false;
  sinalYawRodada=0; ultimoProgressoBusca=0;''')
rep('guard','''estrategiaBusca=escolherBusca(rodadasBusca,int(remainderf(yaw,360.f)),ladoAnterior,setoresBloqueadosBusca);''','''sinalYawRodada=0; ultimoProgressoBusca=0;
  estrategiaBusca=escolherBusca(rodadasBusca,int(remainderf(yaw,360.f)),ladoAnterior,
      setoresBloqueadosBusca,sinalYawMotorBusca?sinalYawMotorBusca:-1);''')
rep('guard','''  amostrasSaidaDescanso=0;
  travaProtecao=true;''','''  amostrasSaidaDescanso=amostrasSemEcoDescanso=0;
  semEcoDescansoDesde=0;
  travaProtecao=true;''')
rep('guard','''    // Permanecer parada mesmo com eco ausente, sem autorizar nova busca
    // por tempo decorrido. So uma mudanca medida de ambiente libera.''','''    // Sem retorno consistente pode indicar objeto removido, nao distancia
    // livre. So libera a espera; a marcha cautelosa normal exige novo MOTOR
    // autorizado, IMU estavel, vigia e protecao frontal ativa.''')
rep('guard','''      amostrasSaidaDescanso=0; return true;''','''      amostrasSaidaDescanso=amostrasSemEcoDescanso=0;
      semEcoDescansoDesde=0; return true;''')
rep('guard','''      amostrasSaidaDescanso=0;
    }
    const bool passagemMedida''','''      amostrasSaidaDescanso=amostrasSemEcoDescanso=0;
      semEcoDescansoDesde=0;
    }
    const bool passagemMedida''')
rep('guard','''    if (!passagemMedida) amostrasSaidaDescanso=0;
    else if (ultimaAmostraDescanso!=distancias[0].medidaEm) {
      ultimaAmostraDescanso=distancias[0].medidaEm;
      if(amostrasSaidaDescanso<3)++amostrasSaidaDescanso;
    }
    if(amostrasSaidaDescanso>=3 && uint32_t(agora-descansoDesde)>=1200) {''','''    const bool semEcoRecente=!strcmp(riscoProtecao(agora),"NENHUM")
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
    if((amostrasSaidaDescanso>=3 || ecoAusenteEstavel) && uint32_t(agora-descansoDesde)>=1200) {''')
rep('guard','''      reacaoFrontal=ReacaoFrontal::Aliviada;
      frentePresente=false; frenteAte=agora+1200;
      amostrasSaidaDescanso=0;''','''      reacaoFrontal=passagemMedida?ReacaoFrontal::Aliviada:ReacaoFrontal::Neutra;
      frentePresente=false; frenteAte=agora+1200;
      amostrasSaidaDescanso=amostrasSemEcoDescanso=0;
      semEcoDescansoDesde=0;''')
rep('guard','''    const float progresso=(yaw-yawInicioBusca)*-sentidoGiroFrontal;
    // Imobilidade ou sentido inesperado: nao insiste contra uma pessoa.
    if (progresso < -12.f || (idade>=600 && progresso<3.f)) {''','''    const float delta=yaw-yawInicioBusca;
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
        || (idade>=850 && progresso<3.f)) {''')
rep('guard','''    if (idade>=BUSCA_PRIMEIRAS_AMOSTRAS_MS &&
        distancias[0].medidaEm!=ultimaFrenteProtecao) {''','''    if (idade>=BUSCA_PRIMEIRAS_AMOSTRAS_MS && progresso>=22.f &&
        distancias[0].medidaEm!=ultimaFrenteProtecao) {''')
# Do not continue counting old clearance samples after rotation starts.
rep('guard','''    if (amostrasSegurasProtecao>=3) {
      // Inversao de uma roda: corte e wake obrigatorios antes de seguir.''','''    if (amostrasSegurasProtecao>=3) {
      // Inversao de uma roda: corte e wake obrigatorios antes de seguir.''')
backup=root/'artifacts/rosto_oled'/('antes_correcao_descanso_giro_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
backup.mkdir(parents=True)
for p in files.values():shutil.copy2(p,backup/p.name)
build=root/'artifacts/rosto_oled/rota_viva_v3/build'
for n in ('rosto_laylay.ino.bin','rosto_laylay.ino.partitions.bin','rosto_laylay.ino.bootloader.bin','build.options.json'):shutil.copy2(build/n,backup/n)
for k,p in files.items():p.write_text(s[k],encoding='utf-8')
print('BACKUP:',backup)
