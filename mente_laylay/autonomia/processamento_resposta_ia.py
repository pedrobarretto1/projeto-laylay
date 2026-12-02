"""Pós-processamento da resposta da IA na Laylay."""

from __future__ import annotations

import ast
import json
import re
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from mente_laylay.memoria_mental.memoria_confiavel import (
    extrair_aprendizados_pessoais_explicitos,
    normalizar_texto as normalizar_texto_memoria,
    preparar_aprendizados_confirmados,
)
from mente_laylay.autonomia.porteiro_acoes import texto_tem_comando_explicito
from mente_laylay.cognicao.modalidade_turno import classificar_modalidade_turno
from mente_laylay.cognicao.estado_tecnico_llm import categoria_estado_tecnico_llm
from mente_laylay.cognicao.leitura_semantica_turno import normalizar_leitura_semantica
from mente_laylay.cognicao.guardiao_alegacoes import fala_adia_resposta_sem_continuacao
from mente_laylay.cognicao.explicacao_fala_historica import avaliar_fala_historica
from mente_laylay.cognicao.guardiao_realidade_pessoal import (
    destacar_alternativa_autoral_conferivel,
    detectar_experiencia_pessoal_inventada,
    remover_trechos_de_realidade_inventada,
)
from mente_laylay.personalidade.higiene_fala import remover_residuos_operacionais
from mente_laylay.personalidade.proporcao_resposta import parece_problema_matematico
from mente_laylay.personalidade.contingencia_natural import fala_contingencia_natural
from mente_laylay.personalidade.autoria_conversacional import criar_fala_autoral
from mente_laylay.cognicao.contratos_turno import ContratoPropostaPrincipal, ContratoRespostaTurno
from mente_laylay.cognicao.modelo_corporal import formatar_realidade_corporal
from mente_laylay.cognicao.quantidade_perguntas import DESCUMPRIDA, pergunta_solicitada_vigente
from mente_laylay.cognicao.qualidade_comunicacao import (
    avaliar_qualidade_comunicacao,
    contingencia_comunicacao,
    montar_pacote_reparo_comunicacao,
    compor_reparo_comunicacao,
    montar_reparo_parcial_local,
    remover_autopercepcao_emocional_sem_evento,
)
from mente_laylay.integracao.registro_conversa_llm import resolver_enviador_modelo
from mente_laylay.autonomia.higiene_resposta_ia import (
    _fala_contingencia_sem_llm,
    _fala_entregavel,
    _fala_representa_falha_tecnica_llm,
    _normalizar_envelope_contrato_escapado,
    _recuperar_fala_no_mesmo_turno,
    _saida_conversacional_recuperavel_localmente,
    corrigir_saida_malformada_da_ia,
    decodificar_resposta_da_ia,
    limpar_resposta_da_ia,
)


_ACOES_QUE_EXIGEM_PEDIDO_ATUAL = {
    "open_url", "open_app", "close_app", "close_tab", "close_specific_tab",
    "youtube_search", "youtube_play", "youtube_control",
    "capturar_tela", "organizar_desktop", "maximize_window",
    "criar_pasta", "criar_arquivo", "deletar_item", "delete_item",
    "ligar", "desligar", "alternar", "agendar_lembrete",
    "ler_emails", "ler_emails_urgentes", "sincronizar_emails",
    "ler_notificacoes", "silenciar_notificacoes", "ativar_notificacoes",
    "fechar_abas_paradas", "lock_pc", "tocar_playlist",
    "adicionar_playlist", "adicionar_a_playlist",
    "listar_agendamentos", "cancelar_agendamento",
}

_EMOCOES_RESPOSTA_IA = {
    "calma": "calma",
    "neutra": "calma",
    "alegre": "alegre",
    "feliz": "alegre",
    "animada": "alegre",
    "debochada": "debochada",
    "envergonhada": "envergonhada",
    "surpresa": "surpresa",
    "triste": "triste",
    "decepcionada": "triste",
    "irritada": "irritada",
    "nervosa": "irritada",
    "brava": "brava",
    "acalmando-se": "acalmando-se",
}


def _entrada_usuario_repetida_no_contexto(
    texto_atual: str,
    mensagens: List[Any],
) -> bool:
    """Confirma repetição somente pela troca recente, não pela fala da IA."""
    atual = normalizar_texto_memoria(texto_atual)
    if not atual:
        return False
    entradas = [
        normalizar_texto_memoria(item.get("content"))
        for item in mensagens
        if isinstance(item, Mapping)
        and str(item.get("role") or "").strip().casefold() == "user"
        and str(item.get("content") or "").strip()
    ]
    if not entradas:
        return False
    # O histórico normalmente já inclui a entrada atual. Adaptadores mais
    # antigos entregam apenas o histórico anterior; os dois formatos são
    # aceitos sem transformar assuntos parecidos em repetição literal.
    if entradas[-1] == atual:
        return len(entradas) >= 2 and entradas[-2] == atual
    return entradas[-1] == atual


def filtrar_comandos_sem_pedido_atual(
    texto_usuario: str,
    comandos: List[dict],
    *,
    tipo_interacao: str = "",
) -> Tuple[List[dict], List[str]]:
    """Impede que conversa seja convertida em ação prática pela saída da IA."""
    lista = [comando for comando in (comandos or []) if isinstance(comando, dict)]
    if not lista:
        return lista, []
    decisao = classificar_modalidade_turno(
        texto_usuario,
        texto_tem_comando_explicito=texto_tem_comando_explicito,
    )
    if bool(decisao.get("autoriza_execucao")):
        return lista, []

    permitidos: List[dict] = []
    bloqueados: List[str] = []
    for comando in lista:
        acao = str(comando.get("acao") or comando.get("action") or "").strip().casefold()
        if acao in _ACOES_QUE_EXIGEM_PEDIDO_ATUAL:
            bloqueados.append(acao)
        else:
            permitidos.append(comando)
    return permitidos, bloqueados


_PROMESSA_ENTREGA_NO_PROXIMO_PASSO = re.compile(
    r"\b(?:vou|vamos)\s+(?:fazer|resolver|calcular|mostrar|explicar|desenvolver|"
    r"come[cç]ar|expandir|simplificar)\b|"
    r"\b(?:vou|vamos)\s+(?:fazer|come[cç]ar)\s+(?:o|a|os|as)\s+"
    r"(?:c[aá]lculo|conta|passos?|resolu[cç][aã]o)\b|"
    r"\bquer\s+que\s+eu\s+(?:mostre|resolva|calcule|continue|explique)\b|"
    r"\bquer\s+(?:ver|os\s+passos?|a\s+resolu[cç][aã]o)\b",
    re.IGNORECASE,
)
_CONCLUSAO_MATEMATICA = re.compile(
    r"\b(?:portanto|logo|conclu[ií]mos|solu[cç][aã]o|resultado(?:\s+final)?|"
    r"sem\s+solu[cç][aã]o|n[aã]o\s+(?:tem|possui)\s+solu[cç][aã]o|"
    r"infinitas?\s+solu[cç][oõ]es)\b|"
    r"\b[xyz]\s*(?:=|[ée]\s+igual\s+a)\s*-?\s*\d",
    re.IGNORECASE,
)


def resposta_precisa_continuacao_autonoma(
    texto_usuario: str,
    fala: str,
    comandos: Optional[List[Dict[str, Any]]] = None,
    *,
    plano: Optional[Dict[str, Any]] = None,
) -> bool:
    """Detecta tarefa prometida, mas ainda não entregue no turno atual.

    A continuação é restrita a respostas conceituais: nunca autoriza comando,
    clique ou outra ação prática. Em matemática, uma introdução sem resultado
    é incompleta mesmo que o modelo não diga literalmente que responderá depois.
    """
    if comandos:
        return False
    pedido = str(texto_usuario or "").strip()
    resposta = re.sub(r"\s+", " ", str(fala or "")).strip()
    if not pedido or not resposta:
        return False
    if fala_adia_resposta_sem_continuacao(resposta):
        return True
    from mente_laylay.cognicao.confirmacao_aritmetica import confirmacao_aritmetica_vigente
    if plano and plano.get('texto_usuario') == pedido and confirmacao_aritmetica_vigente(plano) is not None:
        # A revisão do ato polar verifica a verdade e o formato. Continuar a
        # conta aqui trocaria a confirmação pedida por uma explicação.
        return False
    from mente_laylay.cognicao.redacao_discursiva import redacao_discursiva_vigente
    if (plano and plano.get('texto_usuario') == pedido
        and redacao_discursiva_vigente(plano) is not None):
        # A conclusão exigida é a formulação pedida, não resolver uma equação
        # citada no cenário. A revisão seguinte ainda confere suas afirmações.
        return bool(_PROMESSA_ENTREGA_NO_PROXIMO_PASSO.search(resposta))
    if parece_problema_matematico(pedido):
        return not bool(_CONCLUSAO_MATEMATICA.search(resposta))
    pedido_explicito = bool(re.search(
        r"\b(?:resolv[ae]|calcule|explique|analise|demonstre|mostre\s+os\s+passos)\b",
        pedido,
        flags=re.IGNORECASE,
    ))
    return bool(pedido_explicito and _PROMESSA_ENTREGA_NO_PROXIMO_PASSO.search(resposta))


def extrair_aprendizados_da_ia(resposta_bruta: Any) -> List[Any]:
    original = str(resposta_bruta or "").strip()
    if not original:
        return []

    texto_pre = re.sub(r"^```(?:json)?\s*", "", original, flags=re.IGNORECASE)
    texto_pre = re.sub(r"\s*```$", "", texto_pre, flags=re.IGNORECASE).strip()

    candidatos: Any = []
    try:
        dados = json.loads(texto_pre)
        if isinstance(dados, dict):
            candidatos = dados.get("aprendizados") or dados.get("aprendizado") or []
    except Exception:
        try:
            match = re.search(r'["\']?aprendizados?["\']?\s*:\s*(\[[\s\S]*?\]|["\'][\s\S]*?["\'])', texto_pre, re.IGNORECASE)
            if match:
                raw = match.group(1).strip()
                try:
                    candidatos = json.loads(raw)
                except Exception:
                    candidatos = ast.literal_eval(raw)
        except Exception:
            candidatos = []

    if isinstance(candidatos, str):
        candidatos = [candidatos]
    if not isinstance(candidatos, list):
        return []

    aprendizados: List[Any] = []
    for item in candidatos:
        if isinstance(item, dict):
            if any(str(item.get(k) or "").strip() for k in ("gatilho", "valor", "regra", "texto")):
                aprendizados.append(item)
            continue
        txt = str(item or "").strip()
        if len(txt) >= 8 and txt.lower() not in {"none", "nenhum", "n/a", "null"}:
            aprendizados.append(txt)
    return aprendizados


def salvar_aprendizados_da_ia(
    resposta_bruta: Any,
    memoria_sqlite: Any,
    texto_usuario: str = "",
) -> List[Any]:
    aprendizados_ia = extrair_aprendizados_da_ia(resposta_bruta)
    explicitos = extrair_aprendizados_pessoais_explicitos(texto_usuario)
    # O extrator determinístico preserva literalmente o que a pessoa disse e
    # tem precedência sobre interpretações criativas do modelo. Quando ele já
    # confirmou uma preferência, identidade ou regra, outra versão do mesmo
    # tipo gerada pela LLM não pode transformá-la em instruções inventadas.
    tipos_explicitos = {
        normalizar_texto_memoria(item.get("tipo"))
        for item in explicitos if isinstance(item, dict)
    }
    aprendizados: List[Any] = list(explicitos)
    for item in aprendizados_ia:
        if explicitos and not isinstance(item, dict):
            continue
        tipo = (
            normalizar_texto_memoria(item.get("tipo"))
            if isinstance(item, dict) else ""
        )
        if tipo and tipo in tipos_explicitos:
            continue
        aprendizados.append(item)
    unicos: List[Any] = []
    assinaturas = set()
    for item in aprendizados:
        assinatura = json.dumps(item, ensure_ascii=False, sort_keys=True) if isinstance(item, dict) else str(item)
        if assinatura.casefold() in assinaturas:
            continue
        assinaturas.add(assinatura.casefold())
        unicos.append(item)
    aprendizados = unicos
    if not aprendizados:
        return []
    confirmados = preparar_aprendizados_confirmados(aprendizados, texto_usuario)
    rejeitados = len(aprendizados) - len(confirmados)
    if rejeitados:
        print(
            f"🧠 [MEMÓRIA:FILTRO] {rejeitados} aprendizado(s) sem evidência do usuário foram descartados."
        )
    if not confirmados:
        return []
    try:
        salvos_semanticos = memoria_sqlite.salvar_aprendizados_semanticos(confirmados)
        print(
            f"🧠 [MEMÓRIA] {len(salvos_semanticos)} aprendizado(s) confirmado(s) salvo(s): "
            f"{confirmados[:2]}"
        )
    except Exception as e:
        print(f"⚠️ [MEMÓRIA] Falha ao salvar aprendizados da IA: {e}")
        return []
    return confirmados


def extrair_tipo_interacao_da_ia(resposta_bruta: Any) -> str:
    from mente_laylay.cognicao.contratos_turno import TIPOS_INTERACAO_IA

    original = str(resposta_bruta or "").strip()
    if not original:
        return ""
    texto_pre = re.sub(r"^```(?:json)?\s*", "", original, flags=re.IGNORECASE)
    texto_pre = re.sub(r"\s*```$", "", texto_pre, flags=re.IGNORECASE).strip()
    try:
        dados = json.loads(texto_pre)
        if isinstance(dados, dict):
            tipo = str(dados.get("tipo_interacao") or dados.get("tipo") or "").strip().lower()
            if tipo in TIPOS_INTERACAO_IA:
                return tipo
    except Exception:
        pass
    try:
        match = re.search(r'["\']?tipo_interacao["\']?\s*:\s*["\']([^"\']+)["\']', texto_pre, re.IGNORECASE)
        if match:
            tipo = match.group(1).strip().lower()
            if tipo in TIPOS_INTERACAO_IA:
                return tipo
    except Exception:
        pass
    return ""


def extrair_emocao_da_ia(resposta_bruta: Any) -> Tuple[str, int]:
    """Lê a decisão emocional da LLM sem aceitar estados fora do avatar."""
    if isinstance(resposta_bruta, dict):
        dados = resposta_bruta
    else:
        bruto = str(resposta_bruta or "").strip()
        bruto = re.sub(r"^```(?:json)?\s*", "", bruto, flags=re.IGNORECASE)
        bruto = re.sub(r"\s*```$", "", bruto, flags=re.IGNORECASE).strip()
        bruto = _normalizar_envelope_contrato_escapado(bruto)
        try:
            dados = json.loads(bruto)
        except Exception:
            dados = {}
            emocao_match = re.search(
                r'["\']?(?:emocao|emoção|emotion)["\']?\s*:\s*["\']([^"\']+)["\']',
                bruto,
                flags=re.IGNORECASE,
            )
            nivel_match = re.search(
                r'["\']?(?:nivel_emocao|nível_emoção|emotion_level)["\']?\s*:\s*(\d+)',
                bruto,
                flags=re.IGNORECASE,
            )
            if emocao_match:
                dados["emocao"] = emocao_match.group(1)
            if nivel_match:
                dados["nivel_emocao"] = nivel_match.group(1)
    if not isinstance(dados, dict):
        return "", 0
    bruta = str(dados.get("emocao") or dados.get("emotion") or "").strip().casefold()
    emocao = _EMOCOES_RESPOSTA_IA.get(bruta, "")
    if not emocao:
        return "", 0
    try:
        nivel = int(dados.get("nivel_emocao") or dados.get("emotion_level") or 1)
    except (TypeError, ValueError):
        nivel = 1
    return emocao, max(1, min(3, nivel))


def _extrair_campo_json_independente(bruto: str, campo: str) -> Any:
    """Recupera um valor JSON completo sem exigir o fechamento do documento."""
    padrao = re.compile(
        rf'["\']{re.escape(campo)}["\']\s*:\s*',
        flags=re.IGNORECASE,
    )
    encontrado = padrao.search(str(bruto or ""))
    if not encontrado:
        return None
    try:
        valor, _fim = json.JSONDecoder().raw_decode(
            str(bruto or ""),
            idx=encontrado.end(),
        )
    except Exception:
        return None
    return valor


def extrair_leitura_semantica_da_ia(
    resposta_bruta: Any, texto_usuario: str, *, origem: str = "llm_principal",
) -> Dict[str, Any]:
    """Extrai a compreensão produzida junto da fala, sem interpretar comandos."""
    if isinstance(resposta_bruta, dict):
        dados = resposta_bruta
        bruto = ""
    else:
        bruto = str(resposta_bruta or "").strip()
        bruto = re.sub(r"^```(?:json)?\s*", "", bruto, flags=re.IGNORECASE)
        bruto = re.sub(r"\s*```$", "", bruto, flags=re.IGNORECASE).strip()
        try:
            dados = json.loads(bruto)
        except Exception:
            dados = {}
    if not isinstance(dados, dict):
        return {}
    valor = dados.get("leitura_turno")
    leitura_emocional = dados.get("leitura_emocional")
    if bruto:
        if not isinstance(valor, (list, dict)):
            valor = _extrair_campo_json_independente(
                bruto, "leitura_turno",
            )
        if not isinstance(leitura_emocional, dict):
            leitura_emocional = _extrair_campo_json_independente(
                bruto, "leitura_emocional",
            )
    if isinstance(valor, list):
        atos = [dict(item) if isinstance(item, dict) else
                {"tipo": str(item or "").strip().lower(), "falante": "pedro", "confianca": 0.82}
                for item in valor if isinstance(item, dict) or str(item or "").strip()]
        tipos = [str(ato.get("tipo") or "").strip().lower() for ato in atos]
        if not tipos:
            return {}
        tipos_pergunta = {"pergunta", "pergunta_opiniao", "pergunta_capacidade"}
        if len(tipos) > 1:
            modalidade = "misto"
        elif tipos[0] == "pedido_acao":
            modalidade = "comando"
        elif tipos[0] in tipos_pergunta:
            modalidade = "pergunta"
        elif tipos[0] in {"correcao", "recusa", "confirmacao", "reacao", "deliberacao"}:
            modalidade = tipos[0]
        else:
            modalidade = "conversa"
        valor = {
            "atos": atos,
            "modalidade_geral": modalidade,
            "ato_principal": tipos[-1],
            "operacional": {"pedido_real": "pedido_acao" in tipos},
            "confianca": 0.82,
        }
    if not isinstance(valor, dict):
        if not isinstance(leitura_emocional, dict):
            return {}
        valor = {
            "atos": [],
            "modalidade_geral": "conversa",
            "operacional": {"pedido_real": False},
            "confianca": leitura_emocional.get("confianca"),
        }
    valor = dict(valor)
    if isinstance(leitura_emocional, dict):
        valor["leitura_emocional"] = dict(leitura_emocional)
    return normalizar_leitura_semantica(
        valor,
        texto=texto_usuario,
        origem=origem,
    )


def extrair_leitura_semantica_principal(
    proposta_principal: Any, texto_usuario: str,
) -> Dict[str, Any]:
    """Reextrai a leitura da emissão capturada pelo host, antes dos reparos."""
    if (
        not isinstance(proposta_principal, ContratoPropostaPrincipal)
        or not proposta_principal.proveniencia_conhecida
        or proposta_principal.texto_usuario != str(texto_usuario or "").strip()
    ):
        return {}
    return extrair_leitura_semantica_da_ia(
        proposta_principal.resposta_bruta, proposta_principal.texto_usuario,
    )


def preparar_resposta_para_execucao(
    texto_usuario: str,
    resposta_bruta: Any,
    *,
    enviar_mensagem_cb: Optional[Callable[..., Any]] = None,
    modelo_llm: Any = None,
    limpar_texto_fala_cb: Optional[Callable[[str], str]],
    fallback_fala: str,
    memoria_sqlite: Any,
    registrar_autocorrecao_cb: Optional[Callable[..., Any]] = None,
    registrar_falha_cb: Optional[Callable[..., Any]] = None,
    contexto_contingencia: Mapping[str, Any] | None = None,
    contexto_comunicacao: Mapping[str, Any] | None = None,
    log: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """Prepara a resposta da IA antes do dispatcher executar qualquer acao."""
    enviar_mensagem_cb = resolver_enviador_modelo(
        modelo_llm=modelo_llm,
        enviar_mensagem=enviar_mensagem_cb,
    )
    contexto_com = dict(contexto_comunicacao or {})
    contexto_com["mensagens"] = list(contexto_com.get("mensagens") or [])
    plano_autoria = dict(contexto_com.get("plano_turno") or {})
    if (callable(enviar_mensagem_cb) and plano_autoria.get("id")
        and plano_autoria.get("texto_usuario") == str(texto_usuario or "").strip()):
        from mente_laylay.integracao.preparacao_llm import (
            avaliar_historico_dialogo, formatar_fontes_dialogo,
        )
        historico_fontes = list(contexto_com["mensagens"])
        # O preparador principal seleciona originais[1:]: o prompt permanente
        # é moldura, não uma ocorrência do diálogo. Conservar os mesmos índices.
        if (historico_fontes and isinstance(historico_fontes[0], dict)
            and historico_fontes[0].get("role") == "system"):
            historico_fontes = historico_fontes[1:]
        if not (historico_fontes and historico_fontes[-1].get("role") == "user"
                and historico_fontes[-1].get("content") == texto_usuario):
            historico_fontes.append({"role": "user", "content": texto_usuario})
        selecao_fontes = avaliar_historico_dialogo(
            historico_fontes, limite_chars=2600, limite_mensagens=8)
        fontes_reescrita = formatar_fontes_dialogo(selecao_fontes.fontes_usuario)
        enviar_reescrita_original = enviar_mensagem_cb

        def enviar_preservando_fontes(mensagens: list[Mapping[str, Any]], **kwargs: Any) -> Any:
            if (fontes_reescrita and len(fontes_reescrita) <= 2600
                and not kwargs.get("_contexto_fechado")
                and kwargs.get("_tipo_chamada") in {
                    "reparo_json", "reparo_comunicacao", "reparo_factual"}):
                mensagens = [dict(m) for m in mensagens]
                indice_usuario = next((i for i in range(len(mensagens)-1, -1, -1)
                    if mensagens[i].get("role") == "user"), len(mensagens))
                # A instrução junto à tarefa é atômica na preparação comum.
                # Não recuperamos contexto da saída malformada da própria IA.
                mensagens.insert(indice_usuario, {"role": "system", "content": fontes_reescrita})
            return enviar_reescrita_original(mensagens, **kwargs)

        enviar_mensagem_cb = enviar_preservando_fontes
    if (callable(enviar_mensagem_cb) and plano_autoria.get("id")
        and plano_autoria.get("texto_usuario") == str(texto_usuario or "").strip()):
        from mente_laylay.autonomia.contexto_resposta_ia import negociar_autoria_com_fontes
        from mente_laylay.integracao.registro_conversa_llm import PacotePrompt
        enviar_autoria_original = enviar_mensagem_cb

        def enviar_com_fontes(mensagens: list[Mapping[str, Any]], **kwargs: Any) -> Any:
            pacote = negociar_autoria_com_fontes(PacotePrompt(
                tuple(dict(m) for m in mensagens),
                contexto_fechado=bool(kwargs.get("_contexto_fechado")),
                contrato_saida=kwargs.get("_contrato_saida")),
                dict(plano_autoria.get("fundamentacao_factual") or {}), incluir_evidencia=True, plano_autoria=plano_autoria)
            # Ausência de fontes não elimina os limites autorais do host.
            # A negociação livre também transporta a moldura vigente e seu
            # validator; descartá-la faria o reparo perder o contrato original.
            if pacote.contrato_saida.nome not in {"autoria_referenciada_v3", "autoria_por_ato_v4",
                                                 "autoria_referenciada_v5", "autoria_por_ato_v5",
                                                 "autoria_livre_v5"}:
                return enviar_autoria_original(mensagens, **kwargs)
            kwargs["_contrato_saida"] = pacote.contrato_saida
            kwargs["_reserva_saida_tokens"] = pacote.reserva_saida_tokens
            kwargs["max_tokens"] = max(int(kwargs.get("max_tokens") or 0), pacote.reserva_saida_tokens)
            return enviar_autoria_original(list(pacote.mensagens), **kwargs)

        enviar_mensagem_cb = enviar_com_fontes
    realidade_corporal = formatar_realidade_corporal(contexto_com.get("modelo_corporal"))
    if realidade_corporal and callable(enviar_mensagem_cb):
        enviar_original = enviar_mensagem_cb
        def enviar_com_realidade_corporal(mensagens: list[Mapping[str, Any]], **kwargs: Any) -> Any:
            if kwargs.get("_contexto_fechado"):
                return enviar_original(mensagens, **kwargs)
            # Todas as reescritas consomem a mesma observação do host. Não
            # recuperam a proposta corporal nem escolhem outra intenção.
            mensagens = [dict(m) for m in mensagens]
            sistema = next((m for m in mensagens if m.get("role") == "system"), None)
            if sistema is not None:
                sistema["content"] = str(sistema.get("content") or "") + "\n" + realidade_corporal
            else:
                mensagens.insert(0, {"role": "system", "content": realidade_corporal})
            return enviar_original(mensagens, **kwargs)
        enviar_mensagem_cb = enviar_com_realidade_corporal
    registrar_log = log or print
    texto = str(texto_usuario or "").strip()
    from mente_laylay.cognicao.suporte_autoria import (
        capturar_autoria_revisada, montar_autoria_revisada, preservar_prefixo_autoral,
    )
    captura_turno = (str(plano_autoria.get("id") or "")
                     if plano_autoria.get("texto_usuario") == texto else "")
    suporte_inicial = capturar_autoria_revisada(resposta_bruta, turno_id=captura_turno, texto_usuario=texto)
    autoria_atual = (montar_autoria_revisada(resposta_bruta, suporte_inicial.fala_original, (suporte_inicial,))
                     if suporte_inicial is not None else None)
    ultima_autoria = None
    reescrita_aceita = False
    falhas_resposta_observadas = []
    if captura_turno and callable(enviar_mensagem_cb):
        enviar_capturado = enviar_mensagem_cb

        def enviar_com_captura(mensagens: list[Mapping[str, Any]], **kwargs: Any) -> Any:
            nonlocal ultima_autoria
            ultima_autoria = None
            bruto = enviar_capturado(mensagens, **kwargs)
            if categoria_estado_tecnico_llm(bruto):
                import hashlib
                from mente_laylay.cognicao.estado_tecnico_llm import FalhaRespostaObservada
                falhas_resposta_observadas.append(FalhaRespostaObservada(
                    turno_id=captura_turno, texto_usuario=texto,
                    principal_sha256=hashlib.sha256(str(resposta_bruta).encode("utf8")).hexdigest(),
                    etapa=str(kwargs.get("_tipo_chamada") or ""), estado_tecnico=str(bruto)))
            ultima_autoria = capturar_autoria_revisada(bruto, turno_id=captura_turno, texto_usuario=texto)
            return bruto

        enviar_mensagem_cb = enviar_com_captura

    def selecionar_autoria(fala: str, *, anterior: Any = None) -> None:
        nonlocal autoria_atual, reescrita_aceita
        partes = (ultima_autoria,)
        if anterior is not None:
            partes += anterior.partes
        autoria_atual = montar_autoria_revisada(resposta_bruta, fala, partes)
        reescrita_aceita = True

    bot_raw = resposta_bruta
    decodificacao_original = decodificar_resposta_da_ia(
        bot_raw, limpar_texto_fala_cb=limpar_texto_fala_cb,
        fallback_fala=fallback_fala,
    )
    leitura_semantica_original = extrair_leitura_semantica_da_ia(
        bot_raw,
        texto,
    )
    falha_tecnica_llm = _fala_representa_falha_tecnica_llm(bot_raw)
    categoria_falha = categoria_estado_tecnico_llm(bot_raw)
    if falha_tecnica_llm and not categoria_falha:
        categoria_falha = "falha_tecnica"
    if leitura_semantica_original:
        emocional_original = dict(
            leitura_semantica_original.get("leitura_emocional") or {}
        )
        registrar_log(
            "🧠 [SEMÂNTICA:PRINCIPAL] contrato extraído da resposta original | "
            f"atos={len(leitura_semantica_original.get('atos') or [])} "
            f"emocional_valida={bool(emocional_original.get('valida'))} "
            f"estado={emocional_original.get('estado_usuario') or '-'} "
            f"intensidade={emocional_original.get('intensidade') or 0} "
            f"evidencia_na_fala={bool(emocional_original.get('evidencia_na_fala'))} "
            f"causa_presente={bool(emocional_original.get('causa_expressa'))} "
            f"hipotetica={bool(emocional_original.get('hipotetica'))} "
            f"confianca={float(emocional_original.get('confianca') or 0.0):.2f}"
        )
    elif not falha_tecnica_llm:
        estrutura = "nao_json"
        chaves: list[str] = []
        try:
            bruto_diagnostico = str(bot_raw or "").strip()
            bruto_diagnostico = re.sub(
                r"^```(?:json)?\s*", "", bruto_diagnostico,
                flags=re.IGNORECASE,
            )
            bruto_diagnostico = re.sub(
                r"\s*```$", "", bruto_diagnostico,
                flags=re.IGNORECASE,
            ).strip()
            dados_diagnostico = json.loads(bruto_diagnostico)
            if isinstance(dados_diagnostico, dict):
                estrutura = "json_objeto"
                chaves = sorted(str(chave)[:40] for chave in dados_diagnostico)[:12]
            else:
                estrutura = type(dados_diagnostico).__name__
        except Exception:
            pass
        registrar_log(
            "🧠 [SEMÂNTICA:PRINCIPAL] contrato ausente na resposta original | "
            f"estrutura={estrutura} chaves={chaves}"
        )
    comunicacao_autocorrigida = False

    def registrar_falha_contingencia(codigo: str) -> None:
        if not callable(registrar_falha_cb):
            return
        try:
            registrar_falha_cb(
                "resposta_llm",
                codigo,
                classe="degradacao",
                impacto="turno",
                fallback="contingencia_conversacional",
            )
        except Exception:
            # Telemetria nunca substitui a contingência que está protegendo.
            return

    recuperavel_localmente = (
        categoria_falha != "contrato_saida_invalido"
        and _saida_conversacional_recuperavel_localmente(bot_raw)
    )
    corrigida = None
    # Só a emissão principal entra nesta recuperação de formato. Uma recusa
    # do reparo mantém sua fonte negativa; não inicia reparo sobre reparo.
    if not recuperavel_localmente and (
        not falha_tecnica_llm or categoria_falha == "contrato_saida_invalido"
    ):
        corrigida = corrigir_saida_malformada_da_ia(
            texto,
            bot_raw,
            enviar_mensagem_cb,
        )
    else:
        registrar_log("🧹 [IA] Metadados removidos localmente sem uma segunda chamada ao modelo.")
    if corrigida:
        try:
            if callable(registrar_autocorrecao_cb):
                registrar_autocorrecao_cb(
                    "ia",
                    "saida malformada",
                    "saida reformatada para json valido",
                    "segunda passada de autocorreção da resposta da IA",
                )
        except Exception as erro_registro:
            registrar_log(
                f"⚠️ [AUTOCORREÇÃO] falha ao registrar correção da saída: {erro_registro}"
            )
        bot_raw = corrigida
        falha_tecnica_llm = False
        categoria_falha = ""
        registrar_log("🍪 [AUTOCORREÇÃO] Saída da IA refeita em JSON válido antes de executar.")

    if corrigida:
        fala_limpa, comandos = limpar_resposta_da_ia(
            bot_raw, limpar_texto_fala_cb=limpar_texto_fala_cb,
            fallback_fala=fallback_fala,
        )
        selecionar_autoria(fala_limpa)
    else:
        fala_limpa, comandos = decodificacao_original.como_legado()
    plano_comunicacao = dict(contexto_com.get("plano_turno") or {})
    # Consumir a decisão do dono do turno ANTES de escolher o caminho de
    # comunicação. Uma proposta sem autoridade não pode pular o reparo da fala.
    # Ausência de decisão (ou plano de outra entrada) não equivale a veto.
    if (
        comandos
        and plano_comunicacao.get("autoriza_execucao") is False
        and str(plano_comunicacao.get("texto_usuario") or "").strip() == texto
    ):
        registrar_log(
            "🛡️ [AUTORIZAÇÃO] propostas descartadas antes da validação da fala "
            f"| motivo=plano_atual_sem_autorizacao quantidade={len(comandos)}"
        )
        comandos = []
    if not comandos:
        historica = avaliar_fala_historica(fala_limpa, plano=plano_comunicacao)
        if historica is not None and historica["problemas"]:
            # Uma causa não coberta não vira negação do efeito confirmado.
            # O mesmo owner da guarda final realiza só os fatos do receipt.
            registrar_log("🛡️ [FALA:HISTÓRICA] " + ",".join(historica["problemas"]))
            fala_limpa = historica["fala"]
            bot_raw = json.dumps({"fala": fala_limpa, "comandos": []}, ensure_ascii=False)
            comunicacao_autocorrigida = True
    realidade_bloqueada = False
    problemas_realidade = (
        detectar_experiencia_pessoal_inventada(fala_limpa, plano=plano_comunicacao)
        if not comandos else []
    )
    if problemas_realidade:
        contrato_fala = plano_comunicacao.get("contrato_fala") or {}
        roteiro = contrato_fala.get("roteiro_concreto") or {}
        atos = set(contrato_fala.get("atos") or ())
        if (contrato_fala.get("origem") == "mente_unica"
                and plano_comunicacao.get("autoriza_execucao") is False
                and plano_comunicacao.get("texto_usuario") == texto
                and not plano_comunicacao.get("requer_execucao")
                and roteiro.get("estrategia") == "resposta_direta"
                and atos == {"conversa", "pergunta"}):
            nucleo = destacar_alternativa_autoral_conferivel(fala_limpa, plano=plano_comunicacao)
            autoria_nucleo = preservar_prefixo_autoral(resposta_bruta, nucleo, suporte_inicial) if nucleo else None
            if autoria_nucleo:
                from mente_laylay.cognicao.plano_turno import verificar_fala_turno

                revisao = verificar_fala_turno(nucleo,
                    plano={**plano_comunicacao, "autoria_revisada_proposta": autoria_nucleo}, origem="ia_final")
                if revisao.get("aceita") and revisao.get("fala") == nucleo:
                    autoria_atual = autoria_nucleo
                    reescrita_aceita = True
                    fala_limpa = nucleo
                    bot_raw = json.dumps({"fala": nucleo, "comandos": []}, ensure_ascii=False)
                    problemas_realidade = []
                    comunicacao_autocorrigida = True
    if problemas_realidade and callable(enviar_mensagem_cb):
        registrar_log(
            "🧷 [IA:REALIDADE] pedindo reescrita à LLM | "
            + ",".join(problemas_realidade)
        )
        try:
            reparada_raw = enviar_mensagem_cb(
                [
                    {
                        "role": "system",
                        "content": (
                            "Reescreva a resposta mantendo a personalidade natural da Laylay, mas "
                            "remova experiências físicas, sentidos corporais, promessas de cozinhar "
                            "ou entregar objetos e acontecimentos compartilhados que não foram "
                            "afirmados pelo usuário ou observados pelo host. Emoções podem expressar "
                            "estados funcionais; sensações físicas exigem observação. Não deduza "
                            "presença nem ausência de hardware sem evidência. Imaginação e humor "
                            "podem continuar, mas devem ser apresentados claramente como hipótese ou "
                            "brincadeira atual, nunca como lembrança real. Ao falar de si, use flexões "
                            "femininas, como 'obrigada'. Se o usuário estiver corrigindo um erro, reconheça a "
                            "correção uma vez e abandone a história inventada. Não crie outra "
                            "explicação fictícia. Retorne apenas JSON válido com fala e comandos."
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps(
                            {
                                "mensagem_atual": texto[:800],
                                "resposta_a_corrigir": fala_limpa[:1200],
                                "problemas": problemas_realidade,
                            },
                            ensure_ascii=False,
                        ),
                    },
                ],
                _com_tools=False,
                max_tokens=260,
                modo_rapido=True,
                _prioridade_interativa=True,
                _tipo_chamada="reparo_factual",
                _classe_timeout="rapida",
            )
            fala_reparada, comandos_reparados = limpar_resposta_da_ia(
                reparada_raw,
                limpar_texto_fala_cb=limpar_texto_fala_cb,
                fallback_fala=fallback_fala,
            )
            ainda_invalida = detectar_experiencia_pessoal_inventada(fala_reparada, plano=plano_comunicacao)
            if fala_reparada and not comandos_reparados and not ainda_invalida:
                selecionar_autoria(fala_reparada)
                fala_limpa = fala_reparada
                bot_raw = json.dumps(
                    {"fala": fala_reparada, "comandos": []}, ensure_ascii=False,
                )
                registrar_log("🧷 [IA:REALIDADE] reescrita factual aceita.")
            else:
                fala_segura = remover_trechos_de_realidade_inventada(fala_limpa)
                if fala_segura:
                    fala_limpa = fala_segura
                    bot_raw = json.dumps(
                        {"fala": fala_segura, "comandos": []}, ensure_ascii=False,
                    )
                    registrar_log("🧷 [IA:REALIDADE] trechos inventados removidos localmente.")
                else:
                    realidade_bloqueada = True
        except Exception as erro:
            fala_segura = remover_trechos_de_realidade_inventada(fala_limpa)
            if fala_segura:
                fala_limpa = fala_segura
                bot_raw = json.dumps(
                    {"fala": fala_segura, "comandos": []}, ensure_ascii=False,
                )
            else:
                realidade_bloqueada = True
            registrar_log(
                "⚠️ [IA:REALIDADE] reescrita falhou: "
                f"{type(erro).__name__}"
            )
    elif problemas_realidade:
        realidade_bloqueada = True
    # Prometer que vai pensar, calcular ou mostrar os passos ainda não conclui
    # a tarefa. A mente faz uma continuação interna, no mesmo turno, antes de
    # entregar a fala; nenhuma nova entrada do usuário é necessária.
    precisa_continuar = resposta_precisa_continuacao_autonoma(
        texto,
        fala_limpa,
        comandos,
        plano=plano_comunicacao,
    )
    if precisa_continuar and callable(enviar_mensagem_cb):
        try:
            from mente_laylay.cognicao.redacao_discursiva import redacao_discursiva_vigente
            tarefa_matematica = (parece_problema_matematico(texto)
                and redacao_discursiva_vigente(plano_comunicacao) is None)
            resposta_imediata = enviar_mensagem_cb(
                [
                    {
                        "role": "system",
                        "content": (
                            "Conclua agora a tarefa original do usuário neste mesmo turno. A resposta "
                            "anterior foi apenas uma introdução ou promessa. Não peça permissão para "
                            "continuar, não diga que vai calcular, começar ou mostrar depois. Entregue "
                            + (
                                "o desenvolvimento necessário e o resultado final da matemática. "
                                if tarefa_matematica else
                                "a explicação ou conclusão que foi pedida. "
                            )
                            + "Se houver inconsistência, explique-a e ainda assim conclua. "
                            "Retorne apenas JSON válido no formato "
                            '{"fala":"...","comandos":[]}.'
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps(
                            {"pergunta": texto[:1200], "resposta_incompleta": fala_limpa[:1200]},
                            ensure_ascii=False,
                        ),
                    },
                ],
                _com_tools=False,
                max_tokens=800 if tarefa_matematica else 420,
                modo_rapido=False,
                _prioridade_interativa=True,
                _tipo_chamada="continuacao",
                _classe_timeout="normal",
            )
            fala_corrigida, comandos_corrigidos = limpar_resposta_da_ia(
                resposta_imediata,
                limpar_texto_fala_cb=limpar_texto_fala_cb,
                fallback_fala=fallback_fala,
            )
            ainda_incompleta = resposta_precisa_continuacao_autonoma(
                texto,
                fala_corrigida,
                comandos_corrigidos,
                plano=plano_comunicacao,
            )
            if fala_corrigida and not ainda_incompleta:
                bot_raw = resposta_imediata
                fala_limpa = fala_corrigida
                comandos = comandos_corrigidos
                registrar_log("🧠 [IA] Continuação autônoma concluiu a tarefa no mesmo turno.")
            else:
                registrar_log("⚠️ [IA] Continuação autônoma ainda veio incompleta; mantive a resposta segura.")
        except Exception as erro:
            registrar_log(f"⚠️ [IA] não consegui concluir a resposta autonomamente: {type(erro).__name__}")

    # O verificador estrutural acima protege formato e realidade. Esta etapa
    # observa o significado do turno: se a fala ficou pela metade, não entregou
    # o que prometeu ou abandonou o domínio confirmado, fazemos exatamente uma
    # nova tentativa com contexto curto. O rascunho rejeitado nunca vai para a
    # memória nem para o TTS.
    mensagens_comunicacao = list(contexto_com.get("mensagens") or [])
    entrada_usuario_repetida = _entrada_usuario_repetida_no_contexto(
        texto,
        mensagens_comunicacao,
    )
    ultima_resposta_comunicacao = next(
        (
            str(item.get("content") or "").strip()
            for item in reversed(mensagens_comunicacao)
            if isinstance(item, Mapping)
            and str(item.get("role") or "").strip().casefold() == "assistant"
            and str(item.get("content") or "").strip()
        ),
        "",
    )
    falas_recentes_comunicacao = [
        str(item.get("content") or "").strip()
        for item in mensagens_comunicacao
        if isinstance(item, Mapping)
        and str(item.get("role") or "").strip().casefold() == "assistant"
        and str(item.get("content") or "").strip()
    ][-5:]
    avaliacao_comunicacao = (
        avaliar_qualidade_comunicacao(
            texto,
            fala_limpa,
            plano=plano_comunicacao,
            ultima_resposta=ultima_resposta_comunicacao,
            entrada_usuario_repetida=entrada_usuario_repetida,
        )
        if not comandos and not falha_tecnica_llm and not realidade_bloqueada
        else {"aceita": True, "problemas": [], "foco": {}}
    )
    bloqueios_comunicacao = avaliacao_comunicacao.get("problemas_bloqueantes", ())
    acolhimento_breve = dict(plano_comunicacao.get("contrato_fala") or {}).get("acolhimento_breve") is True
    motivo_realizacao_local = ""
    if "conquista_minimizada_sem_base" in bloqueios_comunicacao:
        motivo_realizacao_local = "conquista_minimizada_sem_base"
    elif acolhimento_breve and bloqueios_comunicacao and not plano_comunicacao.get("requer_execucao"):
        motivo_realizacao_local = "acolhimento_breve"
    if motivo_realizacao_local and not comandos:
        fala_local = contingencia_comunicacao(
            texto,
            falas_evitar=falas_recentes_comunicacao,
            motivo_falha=motivo_realizacao_local,
            somente_realizacao_contextual=True,
        )
        if fala_local:
            avaliacao_local = avaliar_qualidade_comunicacao(
                texto, fala_local, plano=plano_comunicacao,
                ultima_resposta=ultima_resposta_comunicacao,
                entrada_usuario_repetida=entrada_usuario_repetida,
            )
            if fala_local and avaliacao_local.get("aceita"):
                # Só uma realização local válida substitui o reparo.
                enviar_mensagem_cb = None
                fala_limpa = fala_local
                bot_raw = json.dumps(
                    {"fala": fala_local, "comandos": []}, ensure_ascii=False,
                )
                avaliacao_comunicacao = avaliacao_local
                comunicacao_autocorrigida = True
                registrar_log(f"🧷 [COMUNICAÇÃO] realização contextual revisada | motivo={motivo_realizacao_local}")
    if (
        "autopercepcao_emocional_sem_causa"
        in avaliacao_comunicacao.get("problemas_bloqueantes", ())
        and not comandos
    ):
        enviar_mensagem_cb = None
        fala_local = remover_autopercepcao_emocional_sem_evento(fala_limpa)
        if fala_local:
            avaliacao_local = avaliar_qualidade_comunicacao(
                texto, fala_local, plano=plano_comunicacao,
                ultima_resposta=ultima_resposta_comunicacao,
                entrada_usuario_repetida=entrada_usuario_repetida,
            )
            if avaliacao_local.get("aceita"):
                fala_limpa = fala_local
                bot_raw = json.dumps(
                    {"fala": fala_local, "comandos": []}, ensure_ascii=False,
                )
                avaliacao_comunicacao = avaliacao_local
                comunicacao_autocorrigida = True
                registrar_log("🧷 [COMUNICAÇÃO] emoção própria sem evento removida localmente.")
    if (
        dict(plano_comunicacao.get("contrato_fala") or {}).get("funcao") == "alivio"
        and avaliacao_comunicacao.get("problemas_bloqueantes")
        and not plano_comunicacao.get("requer_execucao")
        and not comandos
    ):
        # Uma resposta que perdeu o relato não vai a outra geração: a leitura
        # causal do turno já oferece uma contingência rastreável e mantém o
        # orçamento de uma chamada principal.
        enviar_mensagem_cb = None
        fala_local = fala_contingencia_natural(
            texto, contexto=contexto_contingencia,
            motivo_falha="autoria_usuario_invertida",
        )
        if fala_local:
            avaliacao_local = avaliar_qualidade_comunicacao(
                texto, fala_local, plano=plano_comunicacao,
                ultima_resposta=ultima_resposta_comunicacao,
                entrada_usuario_repetida=entrada_usuario_repetida,
            )
            if avaliacao_local.get("aceita"):
                fala_limpa = fala_local
                bot_raw = json.dumps(
                    {"fala": fala_local, "comandos": []}, ensure_ascii=False,
                )
                avaliacao_comunicacao = avaliacao_local
                comunicacao_autocorrigida = True
                registrar_log("🧷 [COMUNICAÇÃO] autoria do relato preservada localmente.")
    if avaliacao_comunicacao.get("problemas_bloqueantes") == [DESCUMPRIDA]:
        pergunta = pergunta_solicitada_vigente(plano_comunicacao)
        if pergunta is not None and pergunta.recorte(fala_limpa):
            from mente_laylay.cognicao.plano_turno import verificar_fala_turno

            plano_revisao = {**plano_comunicacao, "suporte_autoria_proposto": suporte_inicial}
            if reescrita_aceita and autoria_atual is not None:
                plano_revisao["autoria_revisada_proposta"] = autoria_atual
            verificacao = verificar_fala_turno(
                fala_limpa, plano=plano_revisao, ultima_resposta=ultima_resposta_comunicacao,
            )
            if "pergunta_excedente_removida" in verificacao.get("problemas", ()):
                # A publicação recebe a emissão original e o suporte original.
                # O juiz final confere novamente o mesmo recorte literal.
                avaliacao_comunicacao = {**avaliacao_comunicacao, "requer_reparo": False}
    if (avaliacao_comunicacao.get('problemas_bloqueantes') == ['retomada_usuario_sem_nucleo_conferido']
            and not comandos and not falha_tecnica_llm):
        from mente_laylay.cognicao.recordacao_atributo import avaliar_recordacao_atributo
        from mente_laylay.cognicao.plano_turno import verificar_fala_turno

        recordacao = avaliar_recordacao_atributo(fala_limpa, plano=plano_comunicacao)
        realizacao = (recordacao.get('resposta_conferida') or recordacao.get('esclarecimento_recordacao')) if recordacao else ''
        if realizacao:
            plano_revisao = {**plano_comunicacao, 'suporte_autoria_proposto': suporte_inicial}
            verificacao = verificar_fala_turno(fala_limpa, plano=plano_revisao)
            conferida = verificacao.get('fala')
            if (conferida == realizacao
                    and avaliar_qualidade_comunicacao(texto, conferida, plano=plano_revisao,
                        ultima_resposta=ultima_resposta_comunicacao,
                        entrada_usuario_repetida=entrada_usuario_repetida).get('aceita')):
                # Mantém emissão/suporte originais. O juiz de publicação refaz
                # a conferência da mesma fonte; não há nova geração para uma
                # projeção literal que o host já conseguiu demonstrar.
                avaliacao_comunicacao = {**avaliacao_comunicacao, 'requer_reparo': False}
    if avaliacao_comunicacao.get("requer_reparo"):
        problemas = list(avaliacao_comunicacao.get("problemas") or [])
        somente_consultiva = bool(avaliacao_comunicacao.get("somente_consultiva"))
        registrar_log(
            "🧭 [COMUNICAÇÃO] "
            + ("observação consultiva | " if somente_consultiva else "reparo semântico solicitado | ")
            + ",".join(problemas)
        )
        if somente_consultiva:
            # Uma preferência estilística não pode apagar uma fala completa da
            # LLM. Ela fica disponível para diagnóstico e melhoria futura, mas
            # não adiciona latência, não chama reparo e não produz fallback.
            avaliacao_comunicacao = {**avaliacao_comunicacao, "requer_reparo": False}
        fala_reparada = ""
        reparo_modelo_indisponivel = False
        motivo_falha_reparo = "reparo_rejeitado"
        if not somente_consultiva:
            autoria_local = montar_reparo_parcial_local(
                fala_limpa, avaliacao_comunicacao, plano=plano_comunicacao,
                principal=resposta_bruta, anterior=autoria_atual,
            )
            if autoria_local is not None and avaliar_qualidade_comunicacao(
                texto, autoria_local.fala_original, plano=plano_comunicacao,
                ultima_resposta=ultima_resposta_comunicacao,
                entrada_usuario_repetida=entrada_usuario_repetida,
            ).get("aceita"):
                from mente_laylay.cognicao.plano_turno import verificar_fala_turno

                verificacao = verificar_fala_turno(autoria_local.fala_original,
                    plano={**plano_comunicacao, "autoria_revisada_proposta": autoria_local},
                    ultima_resposta=ultima_resposta_comunicacao)
                if verificacao.get("aceita") and verificacao.get("fala") == autoria_local.fala_original:
                    autoria_atual = autoria_local
                    reescrita_aceita = True
                    fala_reparada = autoria_local.fala_original
                    registrar_log("🧭 [COMUNICAÇÃO] autoria parcial validada antes de pedir reparo.")
        if not somente_consultiva and not fala_reparada and callable(enviar_mensagem_cb):
            try:
                pacote_reparo = montar_pacote_reparo_comunicacao(
                    texto, fala_limpa, avaliacao_comunicacao,
                    plano=plano_comunicacao, mensagens=mensagens_comunicacao)
                reparada_raw = enviar_mensagem_cb(
                    list(pacote_reparo.mensagens),
                    _com_tools=False,
                    max_tokens=360,
                    modo_rapido=True,
                    timeout=12,
                    _prioridade_interativa=True,
                    _tipo_chamada="reparo_comunicacao",
                    _classe_timeout="rapida",
                    _contexto_fechado=pacote_reparo.contexto_fechado,
                    _contrato_saida=pacote_reparo.contrato_saida,
                )
                reparo_modelo_indisponivel = _fala_representa_falha_tecnica_llm(
                    reparada_raw
                )
                if reparo_modelo_indisponivel:
                    motivo_falha_reparo = categoria_estado_tecnico_llm(reparada_raw) or "falha_tecnica"
                candidata, comandos_reparo = limpar_resposta_da_ia(
                    reparada_raw,
                    limpar_texto_fala_cb=limpar_texto_fala_cb,
                    fallback_fala=fallback_fala,
                )
                candidata_autoral = candidata
                autoria_anterior = autoria_atual if autoria_atual is not None and autoria_atual.fala_original == fala_limpa else None
                candidata = compor_reparo_comunicacao(
                    fala_limpa, candidata, avaliacao_comunicacao,
                    plano=plano_comunicacao,
                )
                segunda_avaliacao = avaliar_qualidade_comunicacao(
                    texto,
                    candidata,
                    plano=plano_comunicacao,
                    ultima_resposta=ultima_resposta_comunicacao,
                    entrada_usuario_repetida=entrada_usuario_repetida,
                )
                if (
                    not reparo_modelo_indisponivel
                    and candidata
                    and not comandos_reparo
                    and segunda_avaliacao.get("aceita")
                ):
                    fala_reparada = candidata
                    if candidata == candidata_autoral:
                        selecionar_autoria(candidata)
                    elif (autoria_anterior is not None
                          and candidata == candidata_autoral.strip() + " " + autoria_anterior.fala_original):
                        selecionar_autoria(candidata, anterior=autoria_anterior)
                    else:
                        autoria_atual = None
                elif candidata:
                    registrar_log(
                        "🧭 [COMUNICAÇÃO] reparo rejeitado | "
                        + ",".join(segunda_avaliacao.get("problemas") or ["motivo_desconhecido"])
                    )
            except Exception as erro:
                motivo_falha_reparo = "falha_tecnica"
                reparo_modelo_indisponivel = True
                registrar_log(
                    "⚠️ [COMUNICAÇÃO] tentativa de reparo falhou: "
                    f"{type(erro).__name__}"
                )
        if not somente_consultiva and not fala_reparada and not comandos and not realidade_bloqueada:
            from mente_laylay.cognicao.presenca_conversacional import realizar_despedida_social

            despedida = realizar_despedida_social(texto, plano=plano_comunicacao)
            if despedida and avaliar_qualidade_comunicacao(
                texto, despedida, plano=plano_comunicacao,
                ultima_resposta=ultima_resposta_comunicacao,
                entrada_usuario_repetida=entrada_usuario_repetida,
            ).get("aceita"):
                fala_reparada = despedida
                autoria_atual = None
                registrar_log("🧭 [COMUNICAÇÃO] despedida recuperada pelo contrato do turno.")
        preserva_parcial = False
        if (not somente_consultiva and not fala_reparada and not comandos
                and not realidade_bloqueada and not falha_tecnica_llm
                and autoria_atual is not None and autoria_atual.fala_original == fala_limpa):
            from mente_laylay.cognicao.plano_turno import verificar_fala_turno

            verificacao = verificar_fala_turno(fala_limpa, plano={
                **plano_comunicacao, "autoria_revisada_proposta": autoria_atual,
            }, ultima_resposta=ultima_resposta_comunicacao)
            preserva_parcial = verificacao.get("entrega_parcial") is True
        if somente_consultiva:
            pass
        elif fala_reparada:
            fala_limpa = fala_reparada
            bot_raw = json.dumps(
                {"fala": fala_reparada, "comandos": []},
                ensure_ascii=False,
            )
            comunicacao_autocorrigida = True
            registrar_log("🧭 [COMUNICAÇÃO] resposta reparada antes da fala e da memória.")
        elif preserva_parcial:
            # A publicação refaz a conferência usando a autoria original.
            # A projeção parcial verificada não substitui a declaração de fonte.
            reescrita_aceita = True
            registrar_log("🧭 [COMUNICAÇÃO] apoio parcial preservado após falha de reparo.")
        else:
            registrar_log(f"🛟 [IA:CONTINGÊNCIA] causa={motivo_falha_reparo} etapa=reparo")
            problemas_observados = tuple(avaliacao_comunicacao.get("problemas_bloqueantes") or ())
            if (captura_turno and motivo_falha_reparo == "reparo_rejeitado"
                and avaliacao_comunicacao.get("aceita") is False and problemas_observados):
                import hashlib
                from mente_laylay.cognicao.estado_tecnico_llm import FalhaRespostaObservada
                falhas_resposta_observadas.append(FalhaRespostaObservada(
                    turno_id=captura_turno, texto_usuario=texto,
                    principal_sha256=hashlib.sha256(str(resposta_bruta).encode("utf8")).hexdigest(),
                    etapa="revisao_comunicacao", estado_tecnico="", problemas_revisao=problemas_observados))
            fala_segura = contingencia_comunicacao(
                texto,
                foco=avaliacao_comunicacao.get("foco"),
                contrato_reparo=avaliacao_comunicacao.get("contrato_reparo"),
                falas_evitar=falas_recentes_comunicacao,
                motivo_falha=motivo_falha_reparo,
            )
            autoria = None
            if reparo_modelo_indisponivel:
                registrar_log(
                    "🧭 [COMUNICAÇÃO] autoria final não tentada | "
                    "motivo=reparo_modelo_indisponivel"
                )
            else:
                autoria = criar_fala_autoral(
                    texto,
                    fala_segura,
                    enviar_mensagem=enviar_mensagem_cb,
                    mensagens=mensagens_comunicacao,
                    foco=avaliacao_comunicacao.get("foco"),
                    contrato_reparo=avaliacao_comunicacao.get("contrato_reparo"),
                )
            fala_limpa = fala_segura
            if autoria is not None and autoria.usada_llm:
                avaliacao_autoral = avaliar_qualidade_comunicacao(
                    texto,
                    autoria.fala,
                    plano=plano_comunicacao,
                    ultima_resposta=ultima_resposta_comunicacao,
                    entrada_usuario_repetida=entrada_usuario_repetida,
                )
                if avaliacao_autoral.get("aceita"):
                    selecionar_autoria(autoria.fala)
                    fala_limpa = autoria.fala
                    comunicacao_autocorrigida = True
                    registrar_log(
                        "✍️ [COMUNICAÇÃO] Laylay criou a contingência final com voz própria."
                    )
                else:
                    registrar_log(
                        "⚠️ [COMUNICAÇÃO] autoria final rejeitada | "
                        + ",".join(
                            avaliacao_autoral.get("problemas")
                            or ["contrato_nao_preservado"]
                        )
                    )
            elif autoria is not None:
                if autoria.categoria_falha:
                    registrar_log(f"🛟 [IA:CONTINGÊNCIA] causa={autoria.categoria_falha} etapa=autoria_final")
                    fala_limpa = contingencia_comunicacao(
                        texto, foco=avaliacao_comunicacao.get("foco"),
                        contrato_reparo=avaliacao_comunicacao.get("contrato_reparo"),
                        falas_evitar=falas_recentes_comunicacao,
                        motivo_falha=autoria.categoria_falha,
                    )
                registrar_log(
                    "⚠️ [COMUNICAÇÃO] autoria final indisponível | "
                    f"motivo={autoria.motivo_fallback or 'desconhecido'}"
                )
            bot_raw = json.dumps(
                {"fala": fala_limpa, "comandos": []},
                ensure_ascii=False,
            )
            estrategia_reparo = str(
                dict(avaliacao_comunicacao.get("contrato_reparo") or {}).get("estrategia") or ""
            )
            if autoria is not None and autoria.usada_llm and fala_limpa == autoria.fala:
                registrar_log(
                    "🧭 [COMUNICAÇÃO] turno recuperado pela autoria conversacional."
                )
            elif estrategia_reparo == "reacao_social_curta":
                comunicacao_autocorrigida = True
                registrar_log(
                    "🧭 [COMUNICAÇÃO] reação social recuperada sem expor o reparo."
                )
            else:
                registrar_falha_contingencia("qualidade_comunicacao_nao_reparada")
                registrar_log(
                    "🧭 [COMUNICAÇÃO] reparo indisponível; usei contingência contextual."
                )
    tipo_interacao = extrair_tipo_interacao_da_ia(bot_raw)
    emocao_resposta, nivel_emocao_resposta = extrair_emocao_da_ia(bot_raw)
    suprimir_fala = False
    if realidade_bloqueada:
        fala_limpa = contingencia_comunicacao(
            texto,
            falas_evitar=falas_recentes_comunicacao,
        )
        bot_raw = json.dumps({"fala": fala_limpa, "comandos": []}, ensure_ascii=False)
        registrar_log(
            "⚠️ [IA:REALIDADE] invenção pessoal substituída por contingência contextual."
        )
    elif not comandos and falha_tecnica_llm:
        fala_limpa = _fala_contingencia_sem_llm(texto, contexto_contingencia, motivo_falha=categoria_falha)
        registrar_log(f"🛟 [IA:CONTINGÊNCIA] causa={categoria_falha} etapa=principal")
        registrar_log("🛟 [IA] Contingência conversacional manteve o turno aberto.")
    elif not comandos and not _fala_entregavel(fala_limpa, fallback_fala):
        recuperacao = _recuperar_fala_no_mesmo_turno(
            texto,
            bot_raw,
            enviar_mensagem_cb=enviar_mensagem_cb,
            limpar_texto_fala_cb=limpar_texto_fala_cb,
            fallback_fala=fallback_fala,
        )
        if recuperacao.fala:
            selecionar_autoria(recuperacao.fala)
            fala_limpa = recuperacao.fala
            registrar_log("🛟 [IA] Resposta refeita e concluída no mesmo turno.")
        else:
            fala_limpa = _fala_contingencia_sem_llm(
                texto, contexto_contingencia, motivo_falha=recuperacao.motivo_falha,
            )
            registrar_log(f"🛟 [IA:CONTINGÊNCIA] causa={recuperacao.motivo_falha} etapa=recuperacao_vazio")
            registrar_falha_contingencia("saida_nao_entregavel")
            registrar_log("🛟 [IA] Saída vazia; contingência manteve o turno aberto.")
    registrar_log(
        f"✨ [IA] Fala limpa: '{fala_limpa}' | "
        f"Tipo: {tipo_interacao or 'legado'} | Comandos: {len(comandos)}"
    )
    aprendizados = salvar_aprendizados_da_ia(bot_raw, memoria_sqlite, texto)

    if tipo_interacao in {"aprendizado", "conversa"} and comandos:
        acoes_bloqueadas = [
            str(comando.get("acao", ""))
            for comando in comandos
            if isinstance(comando, dict)
        ]
        registrar_log(
            f"🧠 [INTENÇÃO] tipo={tipo_interacao}; bloqueando "
            f"{len(comandos)} comando(s): {acoes_bloqueadas}"
        )
        comandos = []

    comandos, bloqueados_sem_pedido = filtrar_comandos_sem_pedido_atual(
        texto,
        comandos,
        tipo_interacao=tipo_interacao,
    )
    if bloqueados_sem_pedido:
        registrar_log(
            "🛡️ [AUTORIZAÇÃO] conversa sem pedido prático; bloqueando ações da IA: "
            f"{bloqueados_sem_pedido}"
        )

    from mente_laylay.cognicao.estado_tecnico_llm import realizacao_falha_resposta
    falha_observada = next((f for f in reversed(falhas_resposta_observadas)
        if realizacao_falha_resposta({**plano_autoria, "falha_resposta_observada": f}) == fala_limpa), None)
    return ContratoRespostaTurno(
        resposta_bruta=bot_raw,
        fala=fala_limpa,
        comandos=tuple(comandos),
        tipo_interacao=tipo_interacao,
        aprendizados=tuple(aprendizados),
        leitura_semantica=leitura_semantica_original,
        leitura_semantica_reparada=(
            extrair_leitura_semantica_da_ia(bot_raw, texto, origem="resposta_reparada")
            if bot_raw != resposta_bruta else {}
        ),
        autocorrigida=bool(corrigida or comunicacao_autocorrigida),
        suprimir_fala=suprimir_fala,
        emocao=emocao_resposta,
        nivel_emocao=nivel_emocao_resposta,
        extracao_original=decodificacao_original.extracao,
        falha_resposta_observada=falha_observada,
        autoria_revisada_proposta=(autoria_atual if reescrita_aceita and autoria_atual is not None
                                   and autoria_atual.fala_original == fala_limpa else None),
    ).como_dict()
