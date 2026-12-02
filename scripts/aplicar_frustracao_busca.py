from pathlib import Path
import shutil,datetime
root=Path(__file__).resolve().parents[1]
files={'guard':root/'firmware/rosto_laylay/protecao_corporal.h','fw':root/'firmware/rosto_laylay/rosto_laylay.ino','plan':root/'mente_laylay/autonomia/companhia_corporal.py','parser':root/'mente_laylay/especialistas/percepcao_distancia.py'}
s={k:p.read_text(encoding='utf-8') for k,p in files.items()}
def rep(k,a,b):
 assert s[k].count(a)==1,(k,a[:100],s[k].count(a))
 s[k]=s[k].replace(a,b,1)
rep('guard','bool yawBuscaValido=false;','''bool yawBuscaValido=false;
constexpr unsigned MAX_RODADAS_BUSCA=6;
bool buscaEsgotada=false;
uint32_t ultimaAmostraDescanso=0, descansoDesde=0;
unsigned amostrasSaidaDescanso=0;''')
rep('guard','''void cancelarProtecaoCorporal() {\n  vigiaProtecao = false;''','''void entrarDescansoBusca(uint32_t agora) {
  buscaEsgotada=true;
  descansoDesde=agora;
  ultimaAmostraDescanso=distancias[0].medidaEm;
  amostrasSaidaDescanso=0;
  travaProtecao=true;
  terminarProtecao("FRUSTRADA",agora);
}
void cancelarProtecaoCorporal() {\n  vigiaProtecao = false;''')
rep('guard','''float olharEsperaFrontal(uint32_t agora) {''','''float olharEsperaFrontal(uint32_t agora) {
  if (buscaEsgotada && !strcmp(faseProtecao,"FRUSTRADA"))
    return uint32_t(agora-descansoDesde)%2400<1200 ? -7.f : 7.f;''')
rep('guard','''  if (procurandoParede && (rodadasBusca>=3 || buscaFrontalRepetida || uint32_t(agora-inicioProtecao)>=1250))
    reacaoFrontal=ReacaoFrontal::Impaciente;''','''  if (procurandoParede && (rodadasBusca>=3 || buscaFrontalRepetida || uint32_t(agora-inicioProtecao)>=1250))
    reacaoFrontal=ReacaoFrontal::Impaciente;
  if (buscaEsgotada && !strcmp(faseProtecao,"FRUSTRADA") && (classe==0 || classe==3))
    reacaoFrontal=ReacaoFrontal::Frustrada;''')
rep('guard','''  if (frenteEmEspera && reacaoFrontal==ReacaoFrontal::Impaciente) reacaoAlertaProtecao=3;''','''  if ((frenteEmEspera && reacaoFrontal==ReacaoFrontal::Impaciente) ||
      reacaoFrontal==ReacaoFrontal::Frustrada) reacaoAlertaProtecao=3;''')
rep('guard','''  if (!motorEmUso() && !reflexoProtecaoAtivo() && classe
      && (nova || uint32_t(agora-ultimoSomAlertaProtecao)>=8000))''','''  if (!motorEmUso() && !reflexoProtecaoAtivo() && classe
      && (!buscaEsgotada && (nova || uint32_t(agora-ultimoSomAlertaProtecao)>=8000)))''')
rep('guard','''  if (!reflexoAtivo && !strcmp(risco, "NENHUM") && !travaProtecao) return true;''','''  if (!buscaEsgotada && !reflexoAtivo && !strcmp(risco, "NENHUM") && !travaProtecao) return true;''')
rep('guard','''  if (!reflexoProtecaoAtivo()) {
    // A trava pertence ao episódio''','''  if (buscaEsgotada) {
    // Permanecer parada mesmo com eco ausente, sem autorizar nova busca
    // por tempo decorrido. So uma mudanca medida de ambiente libera.
    if (motorEmUso()) pararMotorMotivo("DESCANSO_BUSCA");
    travaProtecao=true;
    if (!conectado || !vigiaProtecao || uint32_t(agora-ultimoPacote)>=ttl
        || !motoresProntos || !telaInicializada) {
      amostrasSaidaDescanso=0; return true;
    }
    if (strcmp(faseProtecao,"FRUSTRADA")) {
      faseNovaProtecao("FRUSTRADA",agora);
      ultimaAmostraDescanso=distancias[0].medidaEm;
      amostrasSaidaDescanso=0;
    }
    const bool passagemMedida=!strcmp(riscoProtecao(agora),"NENHUM")
        && !strcmp(estadoDistancia(distancias[0],agora),"VALIDA")
        && uint32_t(agora-distancias[0].medidaEm)<=150
        && distancias[0].mm>ESPACO_SAIDA_DECIDIDA_MM && superficieProtecaoConfirmada();
    if (!passagemMedida) amostrasSaidaDescanso=0;
    else if (ultimaAmostraDescanso!=distancias[0].medidaEm) {
      ultimaAmostraDescanso=distancias[0].medidaEm;
      if(amostrasSaidaDescanso<3)++amostrasSaidaDescanso;
    }
    if(amostrasSaidaDescanso>=3 && uint32_t(agora-descansoDesde)>=1200) {
      buscaEsgotada=false;
      reiniciarMemoriaBusca();
      travaProtecao=false;
      faseNovaProtecao("CONCLUIDA",agora);
      reacaoFrontal=ReacaoFrontal::Aliviada;
      frentePresente=false; frenteAte=agora+1200;
      amostrasSaidaDescanso=0;
    }
    return true;
  }
  if (!reflexoProtecaoAtivo()) {
    // A trava pertence ao episódio''')
rep('guard','''    if (progresso < -12.f || (idade>=600 && progresso<3.f)) {
      terminarProtecao("ESPERA_BUSCA",agora); return true;
    }''','''    if (progresso < -12.f || (idade>=600 && progresso<3.f)) {
      if(rodadasBusca>=MAX_RODADAS_BUSCA) entrarDescansoBusca(agora);
      else terminarProtecao("ESPERA_BUSCA",agora);
      return true;
    }''')
rep('guard','''    } else if (progresso>=estrategiaBusca.graus-3.f || idade>=estrategiaBusca.prazo) {
      terminarProtecao("ESPERA_BUSCA",agora);''','''    } else if (progresso>=estrategiaBusca.graus-3.f || idade>=estrategiaBusca.prazo) {
      if(rodadasBusca>=MAX_RODADAS_BUSCA) {
        entrarDescansoBusca(agora);
        sinalAlertaProtecao(agora,11);
      } else terminarProtecao("ESPERA_BUSCA",agora);''')
# Keep exhausted state even across ordinary STOP cleanup and SENTRY renewal.
rep('guard','''      faseProtecao=mesmaParede?"ESPERA_BUSCA":"PRONTA";
      travaProtecao=mesmaParede;''','''      faseProtecao=buscaEsgotada?"FRUSTRADA":mesmaParede?"ESPERA_BUSCA":"PRONTA";
      travaProtecao=buscaEsgotada||mesmaParede;''')
rep('fw','''enum class ReacaoFrontal { Neutra, Curiosa, Surpresa, Impaciente, Aliviada };''','''enum class ReacaoFrontal { Neutra, Curiosa, Surpresa, Impaciente, Aliviada, Frustrada };''')
rep('fw','''  const bool irritacaoLocal = frontal == ReacaoFrontal::Impaciente;''','''  const bool frustracaoLocal = frontal == ReacaoFrontal::Frustrada;
  const bool irritacaoLocal = frontal == ReacaoFrontal::Impaciente || frustracaoLocal;''')
rep('fw','''  if (irritacaoLocal) { alturaAlvo=19; larguraDetalhe=2; detalhe=1; }''','''  if (irritacaoLocal) { alturaAlvo=frustracaoLocal?15:19; larguraDetalhe=frustracaoLocal?5:2; detalhe=1; }''')
rep('parser','''"FALHA_PWM", "ESPERA_BUSCA"}''','''"FALHA_PWM", "ESPERA_BUSCA", "FRUSTRADA"}''')
rep('plan','''"SEGUINDO","ESPERA_BUSCA","CANCELADA"})''','''"SEGUINDO","ESPERA_BUSCA","CANCELADA","FRUSTRADA"})''')
rep('plan','''                     or (p.get("reflexo_ativo") is True and f.get("estado") == "INVALIDA"''','''                     or ((p.get("reflexo_ativo") is True or p.get("fase")=="FRUSTRADA") and f.get("estado") == "INVALIDA"''')
rep('plan','''        if protecao.get("risco") != "NENHUM":
            return "aguardando_superficie_segura"''','''        if protecao.get("risco") != "NENHUM":
            return "aguardando_superficie_segura"
        if protecao.get("fase") == "FRUSTRADA" and para_iniciar:
            return "descanso_por_busca_esgotada"''')
rep('plan','''        vivencia = self.corpo.experiencias.contexto_sensorial(diag,perfil=self.perfil_corporal)
        if sensores.get("suportado")''','''        vivencia = self.corpo.experiencias.contexto_sensorial(diag,perfil=self.perfil_corporal)
        if sensores.get("recente") and protecao.get("fase") == "FRUSTRADA":
            self._registrar_intencao(IntencaoCorporal("atenta", "descanso_por_busca_esgotada", 98, *retrato[:2]))
            self._fase_intencao(self._intencao["id"], "observando_protecao", estado="em_observacao")
            return {"ok": False, "motivo": "descanso_por_busca_esgotada", "em_observacao": True}
        if sensores.get("suportado")''')
backup=root/'artifacts/rosto_oled'/('antes_frustracao_busca_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
backup.mkdir(parents=True)
for p in files.values():shutil.copy2(p,backup/p.name)
build=root/'artifacts/rosto_oled/rota_viva_v3/build'
for n in ('rosto_laylay.ino.bin','rosto_laylay.ino.partitions.bin','rosto_laylay.ino.bootloader.bin','build.options.json'):shutil.copy2(build/n,backup/n)
for k,p in files.items():p.write_text(s[k],encoding='utf-8')
print('BACKUP:',backup)
