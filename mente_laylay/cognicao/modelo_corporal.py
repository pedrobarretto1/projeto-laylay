"""Corpo no plano da mente: retrato factual, proposta finita e resultado correlacionado.

A emissão principal sugere uma intenção; a concessão permanece no owner USB.
Nenhum texto do modelo concede PWM, sessão, permissão ou prova de deslocamento.
"""
from __future__ import annotations

import json
import math
import secrets
import time
from typing import Any, Mapping

from mente_laylay.cognicao.contratos_turno import ContratoPropostaPrincipal
from mente_laylay.integracao.contrato_saida_estruturada import ContratoSaidaEstruturada

INTENCOES_CORPORAIS = frozenset({"atenta", "interagir", "expressar", "comemorar", "reagir_falha", "explorar", "descansar"})
PERFIL_EXPLORACAO_CHAO = "exploracao_chao"
PERFIS_CORPORAIS = frozenset({"bancada", "rodas_suspensas", PERFIL_EXPLORACAO_CHAO})
TRACAO_CICLO_EXPLORACAO_MS = 15000
REPOUSO_CICLO_EXPLORACAO_S = 5
ORCAMENTO_EXPLORACAO_60S_MS = 3 * TRACAO_CICLO_EXPLORACAO_MS
PRAZO_TRECHO_EXPLORACAO_S = 7
VALIDADE_OBJETIVO_CORPORAL_S = 120
MAX_TURNOS_OBJETIVO_CORPORAL = 8


def continuacao_objetivo_valida(retrato: Mapping[str, Any], objetivo_id: str, *, agora: float) -> bool:
    """Referência semântica da autoria atual a um objetivo observado pelo owner."""
    i = retrato.get("objetivo_para_continuar") or retrato.get("intencao_em_curso") or {}
    if not isinstance(i, Mapping) or type(agora) not in (int, float) or not math.isfinite(agora):
        return False
    try:
        return bool(retrato.get("origem") == "owner_corpo_usb"
            and retrato.get("companhia_ativa") is True
            and i.get("origem") == "owner_companhia_corporal"
            and i.get("sessao_vigente") is True and i.get("continuidade_disponivel") is True
            and i.get("objetivo_id") == objetivo_id and i.get("objetivo_turno_origem")
            and math.isfinite(float(i["objetivo_ate_monotonic"]))
            and agora <= float(i["objetivo_ate_monotonic"])
            and type(i.get("turnos_objetivo")) is int
            and 1 <= i["turnos_objetivo"] < MAX_TURNOS_OBJETIVO_CORPORAL)
    except (TypeError, ValueError, KeyError, OverflowError):
        return False


def _validar_proposta(dados: dict[str, Any]) -> None:
    intencao = dados.get("intencao_corporal")
    if not isinstance(intencao, dict) or "nome" not in intencao or set(intencao) - {"nome", "objetivo_id"}:
        raise ValueError("intenção corporal exige nome e referência opcional ao objetivo")
    if not isinstance(intencao["nome"], str) or intencao["nome"] not in INTENCOES_CORPORAIS:
        raise ValueError("intenção corporal não registrada")
    if "objetivo_id" in intencao:
        ref = intencao["objetivo_id"]
        if not isinstance(ref, str) or len(ref) != 12 or any(c not in "0123456789abcdef" for c in ref):
            raise ValueError("referência de objetivo inválida")


_CODEC = ContratoSaidaEstruturada(nome="intencao_corporal_principal", marcador="CORPO", esquema={"type": "object"}, validar=_validar_proposta)


def vincular_intencao_corporal(plano: Mapping[str, Any], proposta: Any, *, agora: float | None = None) -> dict[str, Any]:
    """Chamado dentro da transação canônica, após validar turno/plano/retrato."""
    retrato = plano.get("retrato_corporal") or {}
    if (not isinstance(proposta, ContratoPropostaPrincipal) or not proposta.proveniencia_conhecida
            or str(plano.get("id", "")) != proposta.turno_id
            or retrato.get("turno_id") != proposta.turno_id or not retrato.get("sessao")
            or not retrato.get("concessao_id") or plano.get("intencao_corporal")):
        return {}
    try:
        dados = json.loads(_CODEC.canonizar_json(proposta.resposta_bruta)[len("CORPO "):])
    except (ValueError, TypeError):
        return {}
    agora = time.monotonic() if agora is None else agora
    referencia = dados["intencao_corporal"].get("objetivo_id")
    if referencia and not continuacao_objetivo_valida(retrato, referencia, agora=agora):
        return {}
    fonte_objetivo = retrato.get("objetivo_para_continuar") or retrato.get("intencao_em_curso") or {}
    continuidade = ({"objetivo_id": referencia,
                     "objetivo_ate_monotonic": fonte_objetivo["objetivo_ate_monotonic"]}
                    if referencia else {})
    return {"id": secrets.token_hex(8), "turno_id": proposta.turno_id, "plano_id": str(plano["id"]),
        "nome": dados["intencao_corporal"]["nome"], "estado": "proposta", "origem": "llm_principal",
        "sessao": retrato["sessao"], "concessao_id": retrato["concessao_id"],
        "desde_monotonic": agora, "ate_monotonic": agora + 30, "autoriza_execucao": False, **continuidade}


def proposta_corporal_vigente(plano: Mapping[str, Any], concessao: Mapping[str, Any], *, agora: float) -> dict[str, Any]:
    p = plano.get("intencao_corporal") or {}
    try:
        desde, ate = float(p["desde_monotonic"]), float(p["ate_monotonic"])
        valida = (p.get("origem") == "llm_principal" and p.get("autoriza_execucao") is False
            and p.get("estado") in {"proposta", "executando"} and p.get("nome") in INTENCOES_CORPORAIS
            and p.get("id") and p.get("turno_id") == str(plano.get("id")) == p.get("plano_id")
            and p.get("sessao") == concessao.get("sessao") and p.get("concessao_id") == concessao.get("id")
            and math.isfinite(desde) and math.isfinite(ate) and desde <= agora <= ate and 0 < ate - desde <= 30)
        if p.get("objetivo_id"):
            valida = valida and continuacao_objetivo_valida(plano.get("retrato_corporal") or {}, p["objetivo_id"], agora=agora)
    except (KeyError, TypeError, ValueError, OverflowError):
        valida = False
    return dict(p) if valida else {}


def resultado_operacional_do_plano(plano: Mapping[str, Any], *, sucesso: bool) -> bool:
    """Nunca empresta o sucesso de outro turno ou de um subconjunto do composto."""
    comandos = list(plano.get("comandos") or [])
    if sucesso:
        return bool(comandos and not plano.get("erros") and all(
            isinstance(c, Mapping) and c.get("origem") == "executor" and c.get("id_solicitacao")
            and c.get("executou") is True and c.get("confirmado") is True
            and c.get("evidencia_confirmacao") not in (None, "", "envio_comando", "indisponivel")
            for c in comandos))
    return bool(plano.get("fase") == "falha_execucao" and plano.get("erros") and any(
        isinstance(c, Mapping) and c.get("origem") == "executor" and c.get("id_solicitacao")
        and c.get("confirmado") is False for c in comandos))


def formatar_realidade_corporal(modelo: Mapping[str, Any] | None, *, limite_historico: int = 3) -> str:
    """Fatos e limites para qualquer autoria, sem outra proposta ou permissão."""
    if not modelo or modelo.get("origem") != "owner_corpo_usb":
        return ""
    fatos = {k: modelo.get(k) for k in ("turno_id", "conectada", "companhia_ativa", "passeio_ativo", "perfil", "olhos", "emocao_causal", "motor_em_andamento", "atencao_pc", "condicao", "percepcao_fisica", "intencao_em_curso", "objetivo_para_continuar", "experiencia", "ultima_experiencia") if modelo.get(k) is not None}
    if modelo.get("transporte_simulado") is True:
        fatos["ambiente_corporal"] = "bancada_virtual; sensores, tração e efeitos são da simulação"
    # A mente recebe o fato necessário; metadados elétricos completos ficam no
    # owner e no DEV. Projeção não altera o retrato canônico nem concede controle.
    percepcao = fatos.get("percepcao_fisica") or {}
    sensores = percepcao.get("distancias") or {}
    if sensores:
        p = sensores.get("protecao") or {}
        fatos["percepcao_fisica"] = {"deslocamento": "nao_medido", "contato": "nao_medido",
            "sensores_disponiveis": sensores.get("suportado") is True,
            "recente": sensores.get("recente") is True,
            "leituras": {n: {k:s.get(k) for k in ("estado", "mm", "idade_ms")}
                         for n,s in (sensores.get("leituras") or {}).items()},
            "cobertura": "frente_e_borda_dianteira"}
    else:
        fatos["percepcao_fisica"] = {"deslocamento":"nao_medido", "contato":"nao_medido", "obstaculos":"nao_medido"}
    inercial = percepcao.get("inercial") or {}
    if inercial.get("suportado"):
        fatos["percepcao_fisica"]["inercial"] = {k: inercial.get(k) for k in (
            "estado", "recente", "calibrada", "manuseio", "bloqueio_manuseio",
            "fase_manuseio", "repeticoes_manuseio")}
        if inercial.get("recente"):
            fatos["percepcao_fisica"]["inercial"].update({k: inercial.get(k) for k in (
                "roll_graus", "pitch_graus", "yaw_relativo_graus")})
    condicao = dict(fatos.get("condicao") or {})
    if (condicao.get("saude_executor") or {}).get("suportado") is not True:
        condicao.pop("saude_executor",None)
    p = condicao.get("protecao") or {}
    if p:
        condicao["protecao"] = {k:p.get(k) for k in ("risco", "fase", "incidente_id", "recente", "tentativa_busca", "vigia_ativa") if k in p}
    else:
        condicao.pop("protecao",None)
        condicao.pop("reacao_expressiva",None)
    fatos["condicao"] = condicao
    # A mente recebe evidência necessária, sem duplicar a partitura técnica.
    ultima = fatos.get("ultima_experiencia")
    if isinstance(ultima, Mapping):
        campos = ("id", "objetivo_id", "nome", "tipo", "turno_id", "resultado", "confirmado", "parada_confirmada", "prova_deslocamento", "prova_rotacao", "rotacao_medida_graus", "pertence_ao_turno_atual", "observacao_confirmada", "fase", "risco", "decisao_origem")
        if ultima.get("tipo")=="episodio_sensorial":
            campos = ("id","tipo","resultado","confirmado","observacao_confirmada","prova_deslocamento") + (("recuperada_da_memoria",) if ultima.get("recuperada_da_memoria") else ())
        fatos["ultima_experiencia"] = {k: ultima[k] for k in campos if k in ultima}
        fonte = ultima.get("decisao_origem")
        if isinstance(fonte, Mapping):
            # Correlação de turno/sessão fica na ocorrência; o prompt precisa
            # da regra e sua fonte, sem repetir todos os metadados do owner.
            fatos["ultima_experiencia"]["decisao_origem"] = {k: fonte[k]
                for k in ("id", "owner", "nome", "motivo", "evidencias", "criterios")
                if k in fonte and fonte[k] != {}}
    experiencia = fatos.get("experiencia")
    if isinstance(experiencia, Mapping):
        campos = ("id", "nome", "turno_id", "resultado", "confirmado", "prova_deslocamento", "recuperada_da_memoria", "decisao_origem")
        historico = list(experiencia.get("historico_recente", []))[-3:]
        incluidos = historico[-limite_historico:] if limite_historico else []
        fatos["experiencia"] = {"historico_recente": [
            {k: e[k] for k in campos if k in e} for e in incluidos],
            "historico_omitido": len(historico) - len(incluidos),
            "aprendizado_conectado": experiencia.get("aprendizado_conectado", False),
            "aprendizado": {k: v for k, v in (experiencia.get("aprendizado") or {}).items()
                            if k in {"origem", "estado_hipotese", "confianca"}},
            "feedback": {k: v for k, v in (experiencia.get("feedback") or {}).items()
                         if k in {"tipo", "aceito", "experiencia_id", "turno_id"}}}
        if experiencia.get("sensorial"):
            fatos["experiencia"]["sensorial"] = {k:v for k,v in experiencia["sensorial"].items()
                if k in {"vigente", "buscas_em_espera", "percepcao_combinada"}}
    objetivo = fatos.get("objetivo_para_continuar")
    if isinstance(objetivo, Mapping):
        campos = ("objetivo_id", "nome", "motivo", "continuidade_disponivel", "objetivo_turno_origem", "turnos_objetivo", "objetivo_contexto")
        fatos["objetivo_para_continuar"] = {k: objetivo[k] for k in campos if k in objetivo}
    intencao = fatos.get("intencao_em_curso")
    if isinstance(intencao, Mapping):
        campos = ("id", "objetivo_id", "nome", "motivo", "pontuacoes", "objetivo_curto", "estado", "fase", "turno_id", "resultado", "pertence_ao_turno_atual", "sessao_vigente")
        fatos["intencao_em_curso"] = {k: intencao[k] for k in campos if k in intencao}
        if isinstance(intencao.get("objetivo_curto"), Mapping):
            fatos["intencao_em_curso"]["objetivo_curto"] = {
                k:intencao["objetivo_curto"][k] for k in ("proposito","criterio_conclusao","estado")
                if k in intencao["objetivo_curto"]}
    vivencia = modelo.get("vivencia_incorporada")
    if isinstance(vivencia, Mapping) and vivencia.get("autoriza_execucao") is False and vivencia.get("experiencias_recentes"):
        fatos["vivencia_incorporada"] = vivencia
    # A correlação muda a cada turno; mantê-la ao fim preserva o prefixo dos
    # fatos inalterados para o cache do provedor, sem reutilizar estado antigo.
    motivacao=modelo.get("estado_incorporado")
    if isinstance(motivacao,Mapping) and motivacao.get("origem")=="motivacao_corporal_observada" and motivacao.get("observado") is True:
        fatos["estado_incorporado"]={k:motivacao[k] for k in ("paciencia","curiosidade","disposicao","frustracao","ultimo_marco")}
    if "turno_id" in fatos:
        fatos["turno_id"] = fatos.pop("turno_id")
    retrato = (
        "--- MEU CORPO AGORA (estado efêmero observado pelo host) ---\n"
        + json.dumps(fatos, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        + ("\nSou a Laylay, no PC e neste corpo robótico conectado (OLED/motores). " if modelo.get("conectada") is True
           else "\nCorpo desconectado: não alegue acesso atual a tela/motores. ")
    )
    if fatos.get("estado_incorporado"):
        retrato+=("Motivacao corporal interna, nao leitura fisica: conversa e vivencias influenciam minha iniciativa. "
            "Mantenha a personalidade e expresse apenas o estado causal vigente, sem inventar emocoes ou atribuir culpa. "
            "Nao exponha porcentagens internas nem force comentarios corporais, salvo se perguntado. ")
    if fatos.get("vivencia_incorporada"):
        retrato += ("Use minhas vivências recentes como experiências da própria Laylay, não de outro aparelho. "
            "Se pertinentes à conversa, conecte-as naturalmente à personalidade e emoção; "
            "não mencione a toda hora, não atribua intenção ou culpa ao usuário sem evidência. "
            "O passado não descreve necessariamente o presente. ")
    if _corpo_desconectado_sem_observacoes(fatos):
        return retrato + (
            "Emoção é expressiva. Sem observação física, não afirme movimento, "
            "parada, posição, contato ou risco observado. Proposta e ausência de "
            "leitura não comprovam resultado; só o executor pode confirmá-lo."
        )
    return retrato + (
        "Emoção é expressiva; toque, temperatura, esforço e posição não são medidos. "
        "Só afirme borda/obstáculo com leitura recente (frente/inferior; sem traseira/laterais). "
        "Frontal inválido é desconhecido; medo reage ao risco. Giro por tempo não mede ângulo. "
        "Proximidade em manuseio descreve algo perto da frente do corpo naquela postura; não localiza obstáculo no trajeto. "
        "IMU recente mede inclinação/rotação relativa, nunca posição; possível levantamento é hipótese, não certeza de colo. "
        "ACK confirma PWM/parada elétrica. prova_deslocamento=false significa NÃO MEDIDO, nunca ausência de movimento. "
        "GUARD confirma observação, não sucesso de comando. Histórico contém observações de sessões anteriores, não permissão atual. "
        "Resultado permanece no turno original. Proposta não significa ação executada; novo turno exige proposta atual, sem replay nem herdar receipt. "
        "decisao_origem é a regra anterior ao efeito; sem fonte, causa desconhecida. intencao_da_mente não explica o raciocínio da LLM. "
    )


def _corpo_desconectado_sem_observacoes(fatos: Mapping[str, Any]) -> bool:
    """Economiza a interpretação de evidências ausentes. O retrato fica intacto."""
    condicao = fatos["condicao"]
    percepcao = fatos["percepcao_fisica"]
    experiencia = fatos.get("experiencia") or {}
    registros = (
        condicao.get("protecao"), fatos.get("intencao_em_curso"),
        fatos.get("objetivo_para_continuar"),
    )
    return (
        fatos.get("conectada") is False
        and fatos.get("companhia_ativa") is False
        and condicao.get("estado") == "desconectada"
        and isinstance(experiencia, Mapping)
        and not any(any(registro.values()) if isinstance(registro, Mapping) else registro
                    for registro in registros)
        and not any((
            fatos.get("olhos"), fatos.get("motor_em_andamento"), fatos.get("passeio_ativo"),
            condicao.get("recuperacao_pendente"), condicao.get("reacao_expressiva"),
            percepcao.get("sensores_disponiveis"), percepcao.get("recente"),
            percepcao.get("leituras"), percepcao.get("inercial"),
            fatos.get("ultima_experiencia"), experiencia.get("historico_recente"),
            experiencia.get("historico_omitido"), experiencia.get("feedback"),
        ))
    )


_PROTOCOLO_CORPORAL_INATIVO = (
    "\nFORMATO ESTRUTURAL OBRIGATÓRIO DO JSON. Retorne só JSON, "
    "preservando os campos do contrato principal. "
    "Não copie o retrato para a saída. Redija a resposta com naturalidade, sem nomes técnicos. "
    "Com companhia_ativa=false, omita intencao_corporal. "
    "Pedidos manuais continuam sob autorização e validação do executor; "
    "não anuncie movimento como feito antes do retorno."
)
_EXEMPLO_CORPORAL_INATIVO_LEGADO = (
    ' Estrutura de saída: {"fala":"resposta breve ao usuário","emocao":"calma","nivel_emocao":1,"comandos":[]}'
)


def projetar_protocolo_corporal_para_schema_negociado(prompt: str) -> str:
    """Preserva o estado e as restrições do corpo sem impor outro envelope."""
    return prompt.replace(_PROTOCOLO_CORPORAL_INATIVO + _EXEMPLO_CORPORAL_INATIVO_LEGADO,
                          _PROTOCOLO_CORPORAL_INATIVO)


def formatar_modelo_corporal(modelo: Mapping[str, Any] | None) -> str:
    realidade = formatar_realidade_corporal(modelo)
    if not realidade:
        return ""
    if modelo.get("companhia_ativa") is False:
        # Estado observado permanece inteiro. Uma saída desabilitada não recebe
        # exemplos de proposta; isto não restringe comandos manuais autorizados.
        return realidade + _PROTOCOLO_CORPORAL_INATIVO + _EXEMPLO_CORPORAL_INATIVO_LEGADO
    referencia = modelo.get("objetivo_para_continuar") or {}
    ref = referencia.get("objetivo_id") if isinstance(referencia, Mapping) else None
    exemplo = {"intencao_corporal": {"nome": "interagir"}}
    if ref and continuacao_objetivo_valida(modelo, ref, agora=time.monotonic()):
        exemplo["intencao_corporal"]["objetivo_id"] = ref
    exemplo_novo = {"intencao_corporal": {"nome": "atenta"}}
    contrato = (
        "\n"
        "FORMATO ESTRUTURAL OBRIGATÓRIO DO JSON. Preserve o contrato principal. "
        "Não copie o retrato. Redija a resposta com naturalidade, sem termos técnicos. "
        "Com companhia_ativa=false, omita intencao_corporal. Quando ativa, use esse campo fora de fala "
        "e apenas se o schema permitir. "
        "Estados internos curiosa, observar e recompor são decisões do corpo, não nomes de proposta. "
        "Escolha nome: atenta (foco), interagir (conversa), expressar (emoção causal), comemorar (sucesso confirmado do pedido), "
        "reagir_falha (falha do pedido), explorar (passeio), descansar (sossego). "
        "Se o pedido continua o assunto de objetivo_contexto e objetivo_para_continuar.continuidade_disponivel=true, "
        "copie seu objetivo_id. Assunto novo omite objetivo_id. "
        "Nunca invente identificadores ou repita automaticamente o gesto anterior. "
        "Estrutura para continuidade do complemento corporal: "
        + json.dumps(exemplo, ensure_ascii=False, separators=(",", ":"))
        + ". Novo assunto SEM objetivo_id: "
        + json.dumps(exemplo_novo, ensure_ascii=False, separators=(",", ":"))
        + ". Intenção não concede permissão/PWM. Executor revalida sessão/momento; só anuncie efeito após retorno."
    )
    # Só o histórico opcional cede espaço. Estado corrente, referência, fonte e
    # regras de saída permanecem inteiros no limite do transporte local atual.
    for limite in (3, 2, 1, 0):
        texto = formatar_realidade_corporal(modelo, limite_historico=limite) + contrato
        if len(texto) <= 3800:
            return texto
    return texto
