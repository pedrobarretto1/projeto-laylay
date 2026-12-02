"""Dispatcher dos comandos JSON executados pela resposta da IA."""

from __future__ import annotations

import re
from copy import deepcopy
from contextlib import nullcontext
from typing import Any, Dict, List

from mente_laylay.especialistas.capacidades import intents_registradas
from mente_laylay.memoria_mental.resultado_acao import (
    identificar_solicitacao_execucao,
    interpretar_tratamento_operacional,
)


def _get(ctx: Dict[str, Any], key: str, default: Any = None) -> Any:
    if isinstance(ctx, dict) and key in ctx:
        return ctx.get(key, default)
    return default


def adaptar_acao_json_para_intencao(cmd: Dict[str, Any], alvo: str = "", *, compactar_aliases: bool = False) -> Dict[str, Any] | None:
    """Converte o contrato JSON antigo para a intenção canônica da Laylay."""
    if not isinstance(cmd, dict):
        return None
    acao = str(cmd.get("acao") or cmd.get("intent") or "").strip().casefold()
    destino = str(cmd.get("target") or "pc_a").strip().casefold()
    alvo = str(alvo or cmd.get("alvo") or cmd.get("url") or cmd.get("app") or cmd.get("query") or cmd.get("nome") or "").strip()

    simples = {
        "open_url": ("OPEN_URL", "url"),
        "open_app": ("APP_OPEN", "nome_app"),
        "close_app": ("CLOSE_APP", "nome_app"),
        "fechar_programa": ("CLOSE_APP", "nome_app"),
        "maximize_window": ("MAXIMIZE_WINDOW", "nome_app"),
        "capturar_tela": ("SCREEN_CAPTURE", "alvo"),
        "fechar_abas_paradas": ("CLOSE_IDLE_TABS", "alvo"),
        "criar_pasta": ("CREATE_FOLDER", "alvo"),
        "criar_arquivo": ("CREATE_FILE", "alvo"),
        "deletar_item": ("DELETE_ITEM", "alvo"),
        "agendar_lembrete": ("AGENDAR_LEMBRETE", "descricao"),
        "listar_agendamentos": ("LISTAR_AGENDAMENTOS", "alvo"),
        "cancelar_agendamento": ("CANCELAR_AGENDAMENTO", "alvo"),
        "listar_playlist": ("PLAYLIST_LIST", "nome_playlist"),
        "playlist_list": ("PLAYLIST_LIST", "nome_playlist"),
    }
    if acao in {"fecha", "fechar", "feche"} and alvo:
        # Compatibilidade com saídas antigas da LLM. A intenção interna sempre
        # é canônica; como este alias não traz tipo confiável, o executor recebe
        # uma marca explícita e jamais encerra um ``*.exe`` auxiliar por palpite.
        return {
            "intent": "CLOSE_APP",
            "params": {
                "nome_app": alvo,
                "target": destino,
                "referencia_nao_tipificada": True,
            },
        }
    if acao in simples:
        intent, chave_alvo = simples[acao]
        params = {
            k: v for k, v in cmd.items()
            if k not in {"acao", "intent", "id_solicitacao", "request_id"}
        }
        if alvo and not params.get(chave_alvo):
            params[chave_alvo] = alvo
        if compactar_aliases:
            for alias in ("alvo", "url", "app", "query", "nome"):
                if alias != chave_alvo and alias in params:
                    # Somente redundância de representação: conflito entre
                    # seletores não pode desaparecer na projeção para escopo.
                    if params[alias] != params.get(chave_alvo):
                        return None
                    params.pop(alias)
        params.setdefault("target", destino)
        return {"intent": intent, "params": params}

    if acao == "organizar_desktop":
        params_layout = {
            "left": str(cmd.get("left") or cmd.get("esquerda") or "").strip(),
            "right": str(cmd.get("right") or cmd.get("direita") or "").strip(),
            "modo": str(cmd.get("modo") or "").strip(),
            "target": destino,
        }
        if not params_layout["left"] and not params_layout["right"]:
            params_layout["modo"] = params_layout["modo"] or "automatico"
        return {
            "intent": "ORGANIZAR_DESKTOP",
            "params": params_layout,
        }
    if acao in {"ligar", "desligar", "alternar"}:
        return {
            "intent": "IOT_CONTROL",
            "params": {"acao": acao, "alvo": alvo or str(cmd.get("dispositivo") or "")},
        }
    if acao in {"ler_emails", "ler_emails_urgentes"}:
        return {
            "intent": "EMAIL_READ",
            "params": {"urgentes": acao == "ler_emails_urgentes"},
        }
    if acao == "sincronizar_emails":
        return {"intent": "EMAIL_SYNC", "params": {}}
    if acao == "lock_pc":
        return {"intent": "LOCK_PC", "params": {"target": destino}}
    if acao in {"ler_notificacoes", "silenciar_notificacoes", "ativar_notificacoes"}:
        modo = {
            "ler_notificacoes": "ler",
            "silenciar_notificacoes": "silenciar",
            "ativar_notificacoes": "ativar",
        }[acao]
        return {"intent": "NOTIFICATIONS", "params": {"acao": modo}}
    if acao == "youtube_search":
        return {
            "intent": "MUSIC_SEARCH",
            "params": {"query": alvo, "target": destino, "origem": "json_canonico"},
        }
    if acao == "youtube_control":
        return {
            "intent": "MEDIA_CONTROL",
            "params": {"acao": alvo or str(cmd.get("command") or ""), "target": destino},
        }
    if acao == "youtube_play":
        return {"intent": "OPEN_URL", "params": {"url": alvo, "target": destino}}
    if acao == "tocar_playlist":
        return {
            "intent": "PLAYLIST_PLAY",
            "params": {"nome_playlist": alvo, "target": destino},
        }
    if acao in {"adicionar_playlist", "adicionar_a_playlist"}:
        return {
            "intent": "PLAYLIST_ADD",
            "params": {
                "nome_playlist": str(cmd.get("playlist") or cmd.get("alvo") or alvo),
                "target": destino,
            },
        }
    if acao in {"playlist_create", "criar_playlist"}:
        return {
            "intent": "PLAYLIST_CREATE",
            "params": {
                "nome_playlist": str(cmd.get("playlist") or cmd.get("alvo") or alvo),
                "target": destino,
            },
        }
    if acao in {"close_tab", "close_specific_tab"}:
        return {
            "intent": "CLOSE_TAB",
            "params": {"alvo": alvo, "target": destino},
        }
    if acao in {"volume_up", "volume_down", "volume_set", "set_volume", "volume_mute", "mute"}:
        modo = {
            "volume_up": "up", "volume_down": "down", "volume_set": "set",
            "set_volume": "set", "volume_mute": "mute", "mute": "mute",
        }[acao]
        return {
            "intent": "VOLUME",
            "params": {
                "acao": modo,
                "nivel_volume": cmd.get("nivel", cmd.get("level", cmd.get("value", alvo))),
                "target": destino,
            },
        }
    return None


def normalizar_candidato_json_para_intencao(cmd: Dict[str, Any], *, compactar_aliases: bool = False) -> Dict[str, Any] | None:
    """Projeta uma representação isolada, sem resolver alvo ou autorizar efeito.

    Nomes canônicos vêm do catálogo compartilhado. Formatos flat usam o
    adaptador legado; campos concorrentes e formas incertas ficam sem visão.
    Parâmetros, disponibilidade e alvo efetivo ainda exigem seus validadores.
    """
    if not isinstance(cmd, dict):
        return None
    campos = [campo for campo in ("intent", "acao", "action") if campo in cmd]
    if len(campos) != 1:
        return None
    campo = campos[0]
    nome = cmd[campo]
    if not isinstance(nome, str) or not nome.strip() or campo == "action":
        return None
    copia = deepcopy(cmd)
    if "params" in cmd:
        intent = nome.strip().upper()
        if campo != "intent" or intent not in intents_registradas() or not isinstance(cmd["params"], dict):
            return None
        copia["intent"] = intent
        # Equivalência de representação já aceita pelo executor de volume:
        # nível explícito sem modo é atribuição. Só na visão para comparação;
        # não converter valor/unidade, eliminar extras ou reparar conflitos.
        params = copia["params"]
        if (compactar_aliases and intent == "VOLUME" and "nivel_volume" in params
                and not any(k in params for k in ("acao", "modo", "delta"))):
            params["acao"] = "set"
        if compactar_aliases and intent == "OPEN_URL" and "url" in params:
            if "alvo" in params and params["alvo"] != params["url"]:
                return None
            params["alvo"] = params.pop("url")
        # Proveniência declarada não identifica o efeito. O executor de agenda
        # não usa rota_original; removê-la só desta cópia de comparação, nunca
        # do comando executável. Não apagar nomes iguais em outras posições,
        # estruturas no lugar de texto ou parâmetros operacionais/desconhecidos.
        if compactar_aliases and intent == "AGENDAR_ACAO" and "rota_original" in params:
            if not isinstance(params["rota_original"], str):
                return None
            params.pop("rota_original")
        return copia
    adaptado = adaptar_acao_json_para_intencao(copia, compactar_aliases=compactar_aliases)
    # A representação flat convertida recebe a mesma projeção de aliases;
    # o caminho de execução legado (compactar=False) conserva seu contrato.
    return (normalizar_candidato_json_para_intencao(adaptado, compactar_aliases=True)
            if compactar_aliases and adaptado is not None else adaptado)


def executar_comandos_json(
    ctx: Dict[str, Any],
    texto: str,
    comandos: List[Dict[str, Any]],
    fala_limpa_original: str,
    tipo_interacao: str,
    fala_ja_emitida: bool,
    fala_emitida_por_acao: bool,
    fala_salva_no_inicio: bool,
) -> Dict[str, Any]:
    """Executa cada comando e apresenta o pedido composto uma única vez."""
    from mente_laylay.cognicao.roteiro_execucao_por_atos import RoteiroExecucaoPrincipal
    roteiro = _get(ctx, "roteiro_execucao_principal")
    if "roteiro_execucao_principal" in ctx and type(roteiro) is not RoteiroExecucaoPrincipal:
        return {"erros": ["roteiro de execução por atos inválido; nenhum efeito iniciado."]}
    agrupar = _get(ctx, "_agrupar_resultados_operacionais")
    quantidade = len(roteiro.etapas) if roteiro is not None else len(comandos) if isinstance(comandos, list) else 0
    usar_lote = callable(agrupar) and quantidade > 1
    lote = (
        agrupar(texto_usuario=texto, enviar_mensagem=_get(ctx, "enviar_mensagem"))
        if usar_lote else nullcontext()
    )
    with lote as agrupamento:
        if roteiro is not None:
            resultado = _executar_roteiro_por_atos(ctx, texto, roteiro, fala_limpa_original,
                tipo_interacao, fala_ja_emitida, fala_emitida_por_acao, fala_salva_no_inicio)
        else:
            resultado = _executar_comandos_json_sem_lote(
                ctx, texto, comandos, fala_limpa_original, tipo_interacao,
                fala_ja_emitida, fala_emitida_por_acao, fala_salva_no_inicio,
            )
        if agrupamento is not None and resultado.get("erros"):
            # O receipt da etapa falha já descreve o que não aconteceu. Se a
            # falha ocorreu antes de existir receipt, mantenha uma conclusão.
            agrupamento.registrar_falha("", 0, 0)
    if usar_lote:
        resultado.update({
            "resposta_composta_publicada": bool(agrupamento.resposta_publicada),
            "fala_composta": str(agrupamento.fala_publicada),
        })
    return resultado


def _executar_roteiro_por_atos(ctx, texto, roteiro, fala, tipo, fala_emitida, por_acao, salva):
    """Orquestra a fonte; admissão continua no validador, efeito no executor."""
    from mente_laylay.cognicao.escopo_autorizacao import AutorizacaoAto
    from mente_laylay.cognicao.materializacao_contextual import MaterializacaoAtoContextual, ExecucaoContextualVinculada
    erros, observacoes, materializacoes, comandos, tratados, fontes = [], [], [], [], [], []
    callbacks = ("materializar_ato_contextual", "admitir_ato_contextual",
                 "admissao_contextual_vigente", "etapa_independente_vigente", "proposta_principal_vigente")
    if (roteiro.proposta.texto_usuario != str(texto or "").strip()
        or any(not callable(ctx.get(k)) for k in callbacks)
        or not callable(ctx.get("executar_intencao_observando"))):
        return {"erros": ["portas da execução por atos indisponíveis; nenhum efeito iniciado."]}
    for etapa in roteiro.etapas:
        try:
            if ctx["proposta_principal_vigente"]() is not True:
                erros.append("ocorrência da proposta não está vigente; comandos restantes interrompidos.")
                break
            contexto_etapa = dict(ctx, salvar_memoria=None)
            m = None
            if etapa.obrigacao is not None:
                tratados.append(etapa.indice)
                prefixo = tuple(fontes)
                m = ctx["materializar_ato_contextual"](etapa.obrigacao, prefixo)
                a = ctx["admitir_ato_contextual"](m, prefixo) if type(m) is MaterializacaoAtoContextual else None
                if (type(a) is not AutorizacaoAto or a.turno_id != roteiro.proposta.turno_id
                    or a.indice != etapa.indice or a.texto != etapa.texto):
                    erros.append(f"etapa contextual não admitida: {etapa.indice + 1} — {etapa.texto}")
                    continue
                materializacoes.append(m)
                pedido = a.pedido.como_dict()
                contexto_etapa["proposta_principal_vigente"] = lambda a=a, m=m, prefixo=prefixo: (
                    ctx["proposta_principal_vigente"]() is True
                    and ctx["admissao_contextual_vigente"](a, m, prefixo) is True)
            else:
                pedido = etapa.pedido.como_dict()
                a = AutorizacaoAto(roteiro.proposta.turno_id, etapa.indice, etapa.texto, etapa.pedido)
                contexto_etapa["proposta_principal_vigente"] = lambda etapa=etapa: (
                    ctx["proposta_principal_vigente"]() is True
                    and ctx["etapa_independente_vigente"](etapa) is True)
            porta_ato = ctx.get("executar_ato_observando")
            if callable(porta_ato):
                guarda = contexto_etapa["proposta_principal_vigente"]
                contexto_etapa["executar_intencao_observando"] = lambda pedido, texto, a=a, guarda=guarda: (
                    porta_ato(pedido, texto, a, vigente=guarda))
            parcial = _executar_comandos_json_sem_lote(contexto_etapa, etapa.texto, [pedido], fala,
                tipo, fala_emitida, por_acao, salva)
            comandos.append(pedido)
            for observacao in parcial.get("execucoes_observadas", ()):
                observacoes.append(observacao)
                if not observacao.publicacoes:
                    erros.append(f"etapa {etapa.indice + 1} sem publicação desta invocação; efeito não confirmado.")
                # Preservar também a publicação não vinculável. Se o vínculo
                # falhar, o próximo ato deve fechar, não recuperar sucesso antigo.
                fontes.append(observacao)
                if m is not None:
                    fontes[-1] = ExecucaoContextualVinculada(observacao, a, m)
            erros.extend(parcial.get("erros", ()))
            fala_emitida = parcial["fala_ja_emitida"]
            por_acao = parcial["fala_emitida_por_acao"]
            salva = parcial["fala_salva_no_inicio"]
        except Exception as erro:
            erros.append(f"etapa {etapa.indice + 1} não concluída: {type(erro).__name__} — {erro}")
    salvar = ctx.get("salvar_memoria")
    if callable(salvar):
        salvar()
    return {"erros": erros, "execucoes_observadas": tuple(observacoes),
        "execucoes_por_ato": tuple(fontes),
        "atos_materializados": tuple(materializacoes), "indices_contextuais_tratados": tuple(tratados),
        "comandos_admitidos": comandos, "fala_ja_emitida": fala_emitida,
        "fala_emitida_por_acao": por_acao, "fala_salva_no_inicio": salva}


def _executar_comandos_json_sem_lote(
    ctx: Dict[str, Any], texto: str, comandos: List[Dict[str, Any]],
    fala_limpa_original: str, tipo_interacao: str, fala_ja_emitida: bool,
    fala_emitida_por_acao: bool, fala_salva_no_inicio: bool,
) -> Dict[str, Any]:
    """Executa ações JSON usando o contexto compartilhado da Laylay."""
    mensagens = _get(ctx, "messages")
    salvar_memoria = _get(ctx, "salvar_memoria")
    navegador_leitura = _get(ctx, "_registro_navegador_leitura_runtime")
    listar_programas_abertos = _get(ctx, "listar_programas_abertos")
    executar_intencao = _get(ctx, "executar_intencao")
    executar_observando = _get(ctx, "executar_intencao_observando")
    executar_comando_conteudo = _get(ctx, "_executar_comando_conteudo")
    _autorizar_acao_pratica = _get(ctx, "_autorizar_acao_pratica")

    erros_execucao: List[str] = []
    execucoes_observadas = []
    if not isinstance(comandos, list):
        comandos = []

    def _extrair_alvo(cmd: dict) -> str:
        for k in ("alvo", "url", "app", "query", "nome"):
            v = cmd.get(k)
            if v is not None and str(v).strip():
                return str(v).strip()
        return ""

    _MENCOES_PC_B = ["pc b", "pc_b", "computador b", "no b", "pro b", "pra b"]
    _usuario_pediu_pc_b = any(m in texto.lower() for m in _MENCOES_PC_B)

    if _usuario_pediu_pc_b:
        for _cmd in comandos:
            if isinstance(_cmd, dict) and not _cmd.get("target"):
                if str(_cmd.get("acao", "")).strip() in {"open_url", "youtube_search", "youtube_control", "open_app", "close_app", "organizar_desktop", "capturar_tela", "volume_up", "volume_down", "volume_set", "volume_mute", "parar_midia", "tocar_playlist", "close_tab", "close_specific_tab", "notificar", "criar_pasta", "criar_arquivo", "deletar_item"}:
                    _cmd["target"] = "pc_b"
        print(f"🎯 [PC B] Target injetado em {len(comandos)} comando(s) — usuário pediu PC B.")

    for cmd in comandos:
        if not isinstance(cmd, dict):
            continue
        if isinstance(ctx, dict) and "proposta_principal_vigente" in ctx:
            conferir = _get(ctx, "proposta_principal_vigente")
            try:
                vigente = callable(conferir) and conferir() is True
            except Exception:
                vigente = False
            if not vigente:
                erros_execucao.append("ocorrência da proposta não está vigente; comandos restantes interrompidos.")
                break
        # Alguns modelos usam ``intent`` dentro da lista de comandos, apesar
        # do contrato histórico chamar o campo de ``acao``. Ambos precisam
        # chegar ao mesmo executor; ignorar ``intent`` marcava sucesso vazio.
        acao = str(cmd.get("acao") or cmd.get("intent") or "").strip().lower()
        if not acao or acao.upper() in {"", "NENHUM", "NONE"}:
            continue
        alvo_raw = _extrair_alvo(cmd)
        alvo = re.sub(r'\[.*?\]\((.*?)\)', r'\1', str(alvo_raw or "")).replace("[", "").replace("]", "").strip('"\' ')

        try:
            pedido = identificar_solicitacao_execucao(cmd)
            if alvo_raw:
                pedido["alvo"] = alvo
            intencao_canonica = normalizar_candidato_json_para_intencao(pedido)
            if intencao_canonica is not None:
                intencao_canonica["id_solicitacao"] = pedido["id_solicitacao"]
                intencao_canonica.pop("request_id", None)
                params = dict(intencao_canonica["params"])
                params.pop("id_solicitacao", None)
                params.pop("request_id", None)
                intencao_canonica["params"] = params
        except (TypeError, ValueError) as erro_identidade:
            erros_execucao.append(f"pedido inválido: {erro_identidade}")
            continue
        if intencao_canonica is not None:
            if not callable(executar_intencao):
                erros_execucao.append(f"executor canônico indisponível para a ação '{acao}'.")
                continue
            try:
                if callable(executar_observando):
                    from mente_laylay.cognicao.contratos_turno import SnapshotComandoIA
                    from mente_laylay.memoria_mental.observacao_execucao import ExecucaoObservada
                    pedido_capturado = SnapshotComandoIA(intencao_canonica)
                    observacao = executar_observando(intencao_canonica, texto)
                    if (type(observacao) is not ExecucaoObservada
                        or observacao.pedido.como_dict() != pedido_capturado.como_dict()):
                        raise ValueError("observação não pertence ao pedido despachado")
                    execucoes_observadas.append(observacao)
                    retorno = observacao.retorno_legado
                else:
                    retorno = executar_intencao(intencao_canonica, texto)
                tratamento = interpretar_tratamento_operacional(
                    intencao_canonica,
                    retorno,
                )
                if tratamento.tratado:
                    fala_emitida_por_acao = True
                if not tratamento.sucesso_habilidade:
                    detalhe = tratamento.status or "efeito_nao_confirmado"
                    erros_execucao.append(
                        "intenção canônica sem efeito confirmado: "
                        f"{intencao_canonica.get('intent')} ({detalhe})"
                    )
            except Exception as erro_intencao:
                erros_execucao.append(
                    f"intenção {intencao_canonica.get('intent')}: {type(erro_intencao).__name__} — {erro_intencao}"
                )
            continue

        if acao == "verificar_programas" and callable(listar_programas_abertos):
            lista = listar_programas_abertos()
            info_txt = "System: Programas/janelas abertas no momento: " + ", ".join(lista[:25]) if lista else "System: Nenhum programa com janela visível encontrado no momento."
            if isinstance(mensagens, list):
                mensagens.append({"role": "user", "content": info_txt + "\n\n[RESPOSTA OBRIGATÓRIA EM JSON: {\"fala\": \"...\", \"comandos\": [...]}]"})

        elif acao == "verificar_abas" and navegador_leitura is not None:
            abas = navegador_leitura.listar_abas(timeout_s=5.0)
            info_txt = "System: Abas abertas no Chrome:\n" + "\n".join([f"{i}. {str(a.get('titulo') or '')[:60]} | {str(a.get('url') or '')[:80]}" for i, a in enumerate(abas[:20], 1)]) if abas else "System: Nenhuma aba encontrada no Chrome (extensão pode estar desconectada)."
            if isinstance(mensagens, list):
                mensagens.append({"role": "user", "content": info_txt + "\n\n[RESPOSTA OBRIGATÓRIA EM JSON: {\"fala\": \"...\", \"comandos\": [...]}]"})

        else:
            try:
                if callable(executar_comando_conteudo):
                    if acao.lower() in {"youtube", "youtube_search", "tocar_playlist", "youtube_play"} and callable(_autorizar_acao_pratica):
                        decisao = _autorizar_acao_pratica(acao, texto, origem="json_legacy")
                        if not bool(decisao.get("permitido")):
                            print(f"🎵 [AUTONOMIA] ação legada bloqueada: {acao} ({decisao.get('motivo')}).")
                            continue
                    executou_conteudo = bool(executar_comando_conteudo(acao.upper(), alvo))
                    if not executou_conteudo:
                        erros_execucao.append(
                            f"ação não reconhecida ou não executada: '{acao}' (alvo='{alvo}')"
                        )
                else:
                    erros_execucao.append(f"executor indisponível para a ação '{acao}'.")
            except Exception as ef:
                erros_execucao.append(f"ação '{acao}' (alvo='{alvo}'): {type(ef).__name__} — {ef}")

    if callable(salvar_memoria):
        salvar_memoria()

    resultado_dispatch = {
        "erros": erros_execucao,
        "fala_emitida_por_acao": fala_emitida_por_acao,
        "fala_ja_emitida": fala_ja_emitida,
        "fala_salva_no_inicio": fala_salva_no_inicio,
    }
    if callable(executar_observando):
        resultado_dispatch["execucoes_observadas"] = tuple(execucoes_observadas)
    return resultado_dispatch
