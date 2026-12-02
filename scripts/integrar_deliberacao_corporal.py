from pathlib import Path
from datetime import datetime
import shutil
paths={k:Path(v) for k,v in {
"r":"mente_laylay/cognicao/ritmo_incorporado.py",
"c":"mente_laylay/autonomia/companhia_corporal.py",
"d":"mente_laylay/cognicao/decisao_corporal.py"}.items()}
s={k:p.read_text(encoding="utf-8") for k,p in paths.items()}
def rep(k,a,b):
    assert s[k].count(a)==1,(k,a[:100],s[k].count(a))
    s[k]=s[k].replace(a,b,1)
rep("r","from typing import Mapping, Any","from typing import Mapping, Any\nimport math")
rep("r",'''def escolher_ritmo_chao(ritmo:Mapping[str,Any], emocao:int,nivel:int,agora:float)->tuple[str,str,int,dict[str,int]]:''',
'''def _motivacao(ritmo):
    estado=ritmo.get("estado_incorporado") or {}
    valores={"paciencia":90,"curiosidade":80,"disposicao":85,"frustracao":5}
    if estado.get("origem")==ORIGEM and estado.get("observado") is True:
        for k,v in valores.items():
            x=estado.get(k)
            if type(x) in (int,float) and math.isfinite(x):
                valores[k]=max(0,min(100,x))
    return valores

def deseja_encerrar_passeio(estado,emocao,nivel):
    # Somente retira iniciativa voluntaria. A protecao continua independente.
    if precisa_quietude(estado):return True
    m=_motivacao({"estado_incorporado":estado})
    return (emocao==2 and nivel>=2 and (m["disposicao"]<=55 or m["curiosidade"]<=48)
        or emocao in {3,4} and nivel>=2 and m["frustracao"]>=60 and m["paciencia"]<=40)

def escolher_ritmo_chao(ritmo:Mapping[str,Any], emocao:int,nivel:int,agora:float)->tuple[str,str,int,dict[str,int]]:''')
rep("r",'''    # Depois da janela quieta, uma nova iniciativa concorre com repouso por carga.
    # A janela nao e rearmada aqui: o dono da concessao controla a cadencia.
    return "explorar","iniciativa_apos_avaliacao",duracao_passeio(ritmo,emocao,nivel),pontos''',
'''    # Apos a pausa minima, deliberar de verdade. Pontuacoes explicaveis,
    # sem sorteio por frame e sem inventar fatos sobre o ambiente.
    m=_motivacao(ritmo)
    pontos["explorar"]+=round((m["curiosidade"]-65)*.30+(m["disposicao"]-65)*.35
                              -(m["frustracao"]-5)*.35+(m["paciencia"]-70)*.15)
    pontos["descansar"]+=round((85-m["disposicao"])*.65+m["frustracao"]*.30)
    pontos["curiosa"]+=round((m["curiosidade"]-65)*.6)
    if emocao==2:pontos["descansar"]+=12*nivel
    if emocao==5:pontos["observar"]+=8*nivel
    if emocao==6:pontos["curiosa"]+=6*nivel
    if emocao==8:pontos["descansar"]+=8*nivel
    novidade=ritmo.get("novidade_frontal") is True
    if novidade:pontos["curiosa"]+=30
    if ritmo.get("busca_recente") is True:pontos["observar"]+=16
    adiamentos=max(0,int(ritmo.get("deliberacoes_sem_passeio",0)))
    # Reduz a chance de repetir quietude indefinidamente. Apos dois
    # adiamentos voluntarios, so retoma se TODOS os bloqueios acima liberarem.
    pontos["explorar"]+=adiamentos*24
    escolhido=max(pontos,key=pontos.get)
    if escolhido!="explorar" and adiamentos<2:
        duracao={"curiosa":3,"observar":4,"descansar":6}[escolhido]
        if escolhido=="descansar":duracao+=min(3,int(m["frustracao"]//25))
        motivo={"curiosa":"deliberacao_curiosidade",
                "observar":"deliberacao_observar",
                "descansar":"deliberacao_descanso"}[escolhido]
        return escolhido,motivo,duracao,pontos
    return "explorar","iniciativa_apos_avaliacao",duracao_passeio(ritmo,emocao,nivel),pontos''')
rep("c","from mente_laylay.cognicao.ritmo_incorporado import duracao_passeio, pausa_apos_passeio, MAX_PASSEIO_S",
'''from mente_laylay.cognicao.ritmo_incorporado import duracao_passeio, pausa_apos_passeio, MAX_PASSEIO_S, deseja_encerrar_passeio''')
rep("c",'''                         passeios_sessao=self._passeios)''',
'''                         passeios_sessao=self._passeios,
                         deliberacoes_sem_passeio=concessao.get("deliberacoes_sem_passeio",0))
            # Only compare two recent, valid, frontal measurements. Not a map.
            frente=((diagnostico.get("sensores") or {}).get("leituras") or {}).get("frente") or {}
            mm=frente.get("mm")
            referencia=concessao.get("referencia_frontal")
            medida=(frente.get("estado")=="VALIDA" and type(mm) is int and mm>100
                    and type(frente.get("idade_ms")) is int and 0<=frente["idade_ms"]<=300)
            ritmo["novidade_frontal"]=bool(medida and type(referencia) is int
                and abs(mm-referencia)>=100)
            ritmo["medida_frontal_deliberacao"]=mm if medida else None''')
rep("c",'''        decisao = decidir_intencao_corporal(self._conversa(), atividade,
            permitir_passeio=bool(c.get("passeio"))''',
'''        if exploracao_chao:
            espera=vivencia.get("segundos_ultima_espera")
            ritmo["busca_recente"]=bool(vivencia.get("vigente") is True and
                type(espera) in (int,float) and 0<=espera<=20)
        decisao = decidir_intencao_corporal(self._conversa(), atividade,
            permitir_passeio=bool(c.get("passeio"))''')
rep("c",'''                if decisao.nome=="descansar" and decisao.motivo in {"equilibrio_de_atividade_recente","quietude_por_vivencias_acumuladas"}:''',
'''                if decisao.motivo.startswith("deliberacao_"):
                    with self._lock:
                        if self._concessao and self._concessao["id"]==c["id"]:
                            agora=self.monotonic()
                            # Commit once per chosen interval; subsequent ticks
                            # use the existing pause rather than extending it.
                            if agora>=self._concessao.get("proximo_passeio",0):
                                ate=agora+max(3,min(9,decisao.duracao_momento_s))
                                self._concessao["proximo_passeio"]=ate
                                self._concessao["pausa_intencional_ate"]=max(self._concessao.get("pausa_intencional_ate",0),ate)
                                self._concessao["deliberacoes_sem_passeio"]=min(2,self._concessao.get("deliberacoes_sem_passeio",0)+1)
                                self._concessao["referencia_frontal"]=ritmo.get("medida_frontal_deliberacao")
                if decisao.nome=="descansar" and decisao.motivo in {"equilibrio_de_atividade_recente","quietude_por_vivencias_acumuladas"}:''')
rep("c",'''            if exploracao_chao:
                self._concessao["pausa_intencional_ate"]=0''',
'''            if exploracao_chao:
                self._concessao["pausa_intencional_ate"]=0
                self._concessao["deliberacoes_sem_passeio"]=0
                self._concessao["referencia_frontal"]=ritmo.get("medida_frontal_deliberacao")''')
rep("c",'''            quietude=precisa_quietude(retrato_incorporado(mental))
            reflexo=(d.get("sensores") or {}).get("protecao",{}).get("reflexo_ativo") is True''',
'''            emo_atual,nivel_atual,_=self._retrato()
            quietude=deseja_encerrar_passeio(retrato_incorporado(mental),emo_atual,nivel_atual)
            reflexo=(d.get("sensores") or {}).get("protecao",{}).get("reflexo_ativo") is True''')
# When a deliberate voluntary pause is active, keep its intention, unless a
# stronger causal event supersedes it. This avoids oscillating every tick.
rep("r",'''            escolhido=atual
        else:
            escolhido=max(("curiosa","observar","descansar"),key=pontos.get)''',
'''            escolhido=atual
        else:
            escolhido=max(("curiosa","observar","descansar"),key=pontos.get)''')
# Keep recovery phase quiet even after the first recomposition label.
rep("c",'''        if para_iniciar:
            if protecao.get("risco") != "NENHUM"''',
'''        if para_iniciar:
            if protecao.get("risco") != "NENHUM"''')
# Explicit quiet choice for active recovery in the existing ground path.
rep("d",'''        if acomodar_exploracao():
            return resultado("descansar","acomodacao_apos_buscas",60)''',
'''        if acomodar_exploracao():
            return resultado("descansar","acomodacao_apos_buscas",60)''')
for k,p in paths.items():compile(s[k],str(p),"exec")
b=Path("artifacts/rosto_oled")/("antes_deliberacao_corporal_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
b.mkdir(parents=True)
for k,p in paths.items():shutil.copy2(p,b/p.name)
for k,p in paths.items():p.write_text(s[k],encoding="utf-8")
print("BACKUP:",b)
