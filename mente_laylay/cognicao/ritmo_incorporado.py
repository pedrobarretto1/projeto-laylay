"""Ritmo de iniciativa no chao, sem autoridade motora ou estimativa de fadiga."""
from __future__ import annotations

from typing import Mapping, Any
import math
from mente_laylay.emocoes.estado_incorporado import precisa_quietude, ORIGEM

MAX_PASSEIO_S=20
MIN_PASSEIO_S=8
QUIETUDES={"curiosa","observar","descansar","recompor","expressar","comemorar","reagir_falha","interagir"}

def duracao_passeio(ritmo: Mapping[str,Any], emocao:int, nivel:int)->int:
    """Janela de sessao comandada, nao tempo de deslocamento fisico."""
    carga=max(0,ritmo.get("motor_ms_60s",0))
    repeticoes=max(0,ritmo.get("exploracoes_180s",0))
    livre=max(0,ritmo.get("tempo_sem_gesto_s",0))
    segundos=15+min(3,int(livre//10))-min(6,carga//6000)-min(3,repeticoes)
    if emocao==1 and nivel>=2: segundos+=3
    if emocao in {2,3,4,8}: segundos-=3
    # Variacao limitada por experiencias recentes, nunca por rolagem por frame.
    segundos+= (0,2,-1,1)[ritmo.get("passeios_sessao",0)%4]
    estado=ritmo.get("estado_incorporado") or {}
    if estado.get("origem")==ORIGEM and estado.get("observado") is True:
        segundos+=round((estado["disposicao"]-85)/10+(estado["curiosidade"]-80)/15-estado["frustracao"]/20)
    return max(MIN_PASSEIO_S,min(MAX_PASSEIO_S,segundos))

def pausa_apos_passeio(segundos_observados:float, ritmo:Mapping[str,Any], emocao:int)->float:
    carga=ritmo.get("motor_ms_60s",0)
    repeticoes=ritmo.get("exploracoes_180s",0)
    estado=ritmo.get("estado_incorporado") or {}
    ajuste=0
    if estado.get("origem")==ORIGEM and estado.get("observado") is True:
        ajuste=max(0,(85-estado["disposicao"])/12+estado["frustracao"]/25)
    return min(16.0,max(4.0,ajuste+4+segundos_observados*.35+min(3,carga/12000)
                       +min(2,repeticoes*.5)+(2 if emocao in {2,3,4,8} else 0)))

def _motivacao(ritmo):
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

def escolher_ritmo_chao(ritmo:Mapping[str,Any], emocao:int,nivel:int,agora:float)->tuple[str,str,int,dict[str,int]]:
    carga=ritmo.get("motor_ms_60s",0)
    repeticoes=ritmo.get("exploracoes_180s",0)
    livre=ritmo.get("tempo_sem_gesto_s",0)
    pausa=max(0,ritmo.get("pausa_restante_s",0))
    pontos={"curiosa":45+min(25,int(livre))+(20 if ritmo.get("primeira_iniciativa") else 0),
            "observar":50+min(20,repeticoes*4),
            "descansar":35+min(60,carga//700)+(15 if emocao in {2,3,4,8} else 0),
            "explorar":65+min(20,int(livre/2))-min(45,carga//1100)-min(15,repeticoes*3)}
    if emocao==1 and nivel>=2: pontos["explorar"]+=12
    if not ritmo.get("espaco_para_explorar"):
        return "observar",ritmo.get("bloqueio_exploracao") or "percepcao_sem_espaco_confirmado",3,pontos
    # Orçamento conservador de janelas observadas, com margem para o próximo trecho.
    estado=ritmo.get("estado_incorporado") or {}
    if estado.get("origem")==ORIGEM and estado.get("observado") is True:
        pontos["curiosa"]+=round((estado["curiosidade"]-80)/3)
        pontos["explorar"]+=round((estado["disposicao"]-85)/3)
        pontos["descansar"]+=round(estado["frustracao"]/3)
        if deseja_encerrar_passeio(estado,emocao,nivel):
            return "descansar","quietude_por_vivencias_acumuladas",8,pontos
    limite=45000
    estimativa=(duracao_passeio(ritmo,emocao,nivel)*1000 if ritmo.get("exploracao_continua")
                else ritmo.get("duracao_proximo_passeio_ms",0))
    if carga+estimativa>limite or (emocao in {2,8} and carga>=12000):
        return "descansar","equilibrio_de_atividade_recente",5,pontos
    if pausa>0:
        atual=ritmo.get("momento_nome")
        if atual in {"curiosa","observar","descansar"} and ritmo.get("momento_ate",0)>agora:
            escolhido=atual
        else:
            escolhido=max(("curiosa","observar","descansar"),key=pontos.get)
        motivos={"curiosa":"curiosidade_antes_de_nova_iniciativa",
                 "observar":"reavaliar_ambiente_em_quietude",
                 "descansar":"pausa_apos_atividade"}
        return escolhido,motivos[escolhido],max(1,min(6,int(pausa)+1)),pontos
    # Apos a pausa minima, deliberar de verdade. Pontuacoes explicaveis,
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
    return "explorar","iniciativa_apos_avaliacao",duracao_passeio(ritmo,emocao,nivel),pontos


def registrar_deliberacao(concessao: dict, *, motivo: str, duracao: int,
                         agora: float, medida_frontal: int | None) -> bool:
    """Commit a quiet interval once. Called by the concession owner under lock."""
    if motivo not in {"deliberacao_curiosidade","deliberacao_observar","deliberacao_descanso"}:
        return False
    if agora<concessao.get("proximo_passeio",0) or concessao.get("deliberacoes_sem_passeio",0)>=2:
        return False
    ate=agora+max(3,min(9,duracao))
    concessao["proximo_passeio"]=ate
    concessao["pausa_intencional_ate"]=max(concessao.get("pausa_intencional_ate",0),ate)
    concessao["deliberacoes_sem_passeio"]=concessao.get("deliberacoes_sem_passeio",0)+1
    concessao["referencia_frontal"]=medida_frontal
    return True
