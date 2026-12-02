"""Cliente HTTP compatível para LLM remoto/local usado pela Laylay."""

from __future__ import annotations

import time
import threading
import re
from typing import Any, Callable

import requests

from mente_laylay.cognicao.estado_tecnico_llm import eh_estado_tecnico_llm
from mente_laylay.cognicao.conversa_sobre_capacidades import resposta_conversa_sobre_capacidade
from mente_laylay.personalidade.contingencia_natural import fala_contingencia_natural
from mente_laylay.memoria_mental.observabilidade import relatar_falha_opcional
from mente_laylay.personalidade.prompt_voz_unica import BASE_SYSTEM_PROMPT, BASE_SYSTEM_PROMPT_RAPIDO


# Estados do transporte são dados internos. Eles não são frases da Laylay e
# nunca devem ser enviados à personalidade, ao terminal ou ao TTS como fala.
FALHA_LLM_TIMEOUT = "__LAYLAY_LLM_TIMEOUT__"
FALHA_LLM_INDISPONIVEL = "__LAYLAY_LLM_INDISPONIVEL__"
FALHA_LLM_OCUPADA = "__LAYLAY_LLM_OCUPADA__"
FALHA_LLM_CONTEXTO = "__LAYLAY_LLM_LIMITE_CONTEXTO__"
FALHA_LLM_REQUISICAO = "__LAYLAY_LLM_REQUISICAO_RECUSADA__"


def _recusa_por_capacidade(resposta: Any) -> bool:
    """Reconhece somente a recusa de capacidade demonstrada pelo backend."""
    return bool(getattr(resposta, 'status_code', None) == 400 and re.search(
        r'request \(\d+ tokens\) exceeds the available context size \(\d+ tokens\)',
        str(getattr(resposta, 'text', '') or '')))


class RespostaLLMFallback:
    def __init__(
        self,
        content: str,
        status_code: int = 200,
        *,
        motivo: str = "",
        classe: str = "degradacao",
        impacto: str = "turno",
        fallback: str = "contingencia_conversacional",
    ):
        self.status_code = status_code
        self._content = str(content or "")
        self.text = self._content
        self.motivo = str(motivo or "")
        self.classe = str(classe or "degradacao")
        self.impacto = str(impacto or "turno")
        self.fallback = str(fallback or "contingencia_conversacional")

    def raise_for_status(self):
        return None

    def json(self):
        return {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": self._content,
                    }
                }
            ]
        }


def endpoint_eh_local(base_url: str) -> bool:
    base = str(base_url or "").lower()
    return "localhost" in base or "127.0.0.1" in base or "0.0.0.0" in base


def timeout_padrao(base_url: str, local_timeout: int, remote_timeout: int) -> int:
    return int(local_timeout if endpoint_eh_local(base_url) else remote_timeout)


def conteudo_fallback_llm_local(data: dict) -> str:
    mensagens = data.get("messages") if isinstance(data, dict) else []
    texto = " ".join(str((m or {}).get("content") or "")[:500] for m in list(mensagens or []) if isinstance(m, dict))
    baixo = texto.lower()
    ultima_usuario = ""
    for mensagem in reversed(list(mensagens or [])):
        if isinstance(mensagem, dict) and str(mensagem.get("role") or "").lower() == "user":
            ultima_usuario = str(mensagem.get("content") or "").strip()
            break
    if "intent" in baixo and "json" in baixo:
        # Falha/adiamento do transporte não é uma decisão semântica do modelo.
        return FALHA_LLM_INDISPONIVEL
    # O contrato principal de conversa merece uma fala válida mesmo quando o
    # transporte entra em contingência. Ela não confirma ações nem inventa o
    # conteúdo que o modelo deixou de produzir.
    if '"fala"' in baixo and "comandos" in baixo and "json" in baixo:
        fala = fala_contingencia_natural(ultima_usuario)
        import json
        return json.dumps({"fala": fala, "comandos": []}, ensure_ascii=False)
    if "responda apenas json" in baixo or "json válido" in baixo or "json valido" in baixo:
        return "{}"
    if int((data or {}).get("max_tokens") or 0) <= 5:
        return "NAO"
    resposta_capacidade = resposta_conversa_sobre_capacidade(ultima_usuario)
    if resposta_capacidade:
        return resposta_capacidade
    usuario_baixo = ultima_usuario.lower()
    if any(p in usuario_baixo for p in ("música", "musica", "playlist", "som", "faixa")):
        return "Peguei que o assunto é música, mas meu modelo travou nessa resposta. Me dá o estilo ou artista e eu continuo exatamente desse ponto."
    return FALHA_LLM_INDISPONIVEL


def conteudo_fallback_modo_jogo(data: dict) -> str:
    """Mantém contratos JSON válidos sem acordar o modelo durante uma partida."""
    mensagens = data.get("messages") if isinstance(data, dict) else []
    texto = " ".join(str((m or {}).get("content") or "")[:500] for m in list(mensagens or []) if isinstance(m, dict))
    baixo = texto.casefold()
    if "intent" in baixo and "json" in baixo:
        return FALHA_LLM_OCUPADA
    if "responda apenas json" in baixo or "json válido" in baixo or "json valido" in baixo:
        return "{}"
    try:
        if int((data or {}).get("max_tokens") or 0) <= 5:
            return "NAO"
    except (TypeError, ValueError):
        pass
    return FALHA_LLM_OCUPADA


def _tem_schema_saida(data: dict) -> bool:
    formato = (data or {}).get("response_format")
    return isinstance(formato, dict) and formato.get("type") == "json_schema"


def compactar_payload_llm_local(data: dict) -> dict:
    """Reduz o payload sem separar a identidade do fio da conversa.

    O primeiro ``system`` é o contrato permanente da Laylay. Os demais são
    retratos auxiliares (memória, navegador, páginas etc.). Manter simplesmente
    o primeiro item da lista era incorreto porque versões antigas do preparador
    podiam antepor o resumo diário. Além disso, limitar qualquer ``system`` a
    2.500 caracteres removia metade do contrato atual.
    """
    novo = dict(data or {})
    if not _tem_schema_saida(novo):
        novo.pop("response_format", None)
    novo.pop("tools", None)
    novo.pop("tool_choice", None)
    novo["stream"] = False
    # O schema é parte do contrato negociado. Compactar instruções ou retirá-lo
    # transformaria uma consulta tipada em uma consulta diferente.
    if _tem_schema_saida(novo):
        return novo
    # Pixels são conteúdo estruturado. Stringificar ou truncar a base64
    # remove a imagem da requisição e pode gerar uma descrição sem percepção.
    # As portas visuais já limitam sua pergunta e seu orçamento de saída.
    if any(
        isinstance(msg, dict) and isinstance(msg.get("content"), list)
        for msg in list(novo.get("messages") or [])
    ):
        return novo
    normalizadas = []
    for msg in list(novo.get("messages") or []):
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role") or "user").strip().lower()
        if role not in {"system", "user", "assistant"}:
            role = "user"
        content = str(msg.get("content") or "")
        if not content.strip():
            continue
        normalizadas.append({"role": role, "content": content})

    if not normalizadas:
        mensagens = [{"role": "user", "content": "Responda em português, curto e natural."}]
    else:
        sistemas = [m for m in normalizadas if m["role"] == "system"]
        dialogo = [m for m in normalizadas if m["role"] != "system"][-5:]

        principal = next(
            (
                m for m in sistemas
                if "você é laylay" in m["content"].casefold()
                or "voce e laylay" in m["content"].casefold()
                or "formato estrutural obrigatório do json" in m["content"].casefold()
                or "formato estrutural obrigatorio do json" in m["content"].casefold()
            ),
            sistemas[0] if sistemas else None,
        )
        indice_usuario = next((
            i for i in range(len(normalizadas) - 1, -1, -1)
            if normalizadas[i]["role"] == "user"
        ), -1)
        usuario_atual = normalizadas[indice_usuario] if indice_usuario >= 0 else None
        instrucao_atual = (
            normalizadas[indice_usuario - 1]
            if indice_usuario > 0
            and normalizadas[indice_usuario - 1]["role"] == "system"
            and normalizadas[indice_usuario - 1] is not principal
            else None
        )
        # Um ato iniciado por evento termina numa instrução system do host,
        # depois do diálogo anterior. Ela é o ato atual, não contexto auxiliar.
        instrucao_final = (normalizadas[-1] if novo.get("_laylay_preservar_evento_sistema") is True
                          and normalizadas[-1]["role"]=="system"
                          and normalizadas[-1] is not principal else None)
        if instrucao_final is not None:
            instrucao_atual=instrucao_final
        auxiliares = [m for m in sistemas if m is not principal and m is not instrucao_atual][-2:]

        def compactar_auxiliar(mensagem: dict[str, str]) -> str:
            conteudo = str(mensagem.get("content") or "")
            if "--- MENTE INTEGRADA ---" not in conteudo:
                return conteudo[:500]
            # O retrato mental pode passar de 9 mil caracteres. Um corte pelo
            # começo preserva regras gerais, mas perde exatamente o referente
            # recente usado por "por quê?" e "explica isso". Mantemos só os
            # blocos operacionais/conversacionais que fecham o turno atual.
            prefixos = (
                "--- MENTE INTEGRADA ---",
                "PLANO ÚNICO DESTE TURNO:",
                "RETRATO CONGELADO DESTE TURNO:",
                "ASSUNTO ESTRUTURADO:",
                "Turno atual:",
                "Contexto selecionado pelo filtro:",
                "Continuidade ativa:",
                "Ultima acao real:",
                "Última ação real:",
                "Prioridade do turno:",
                "Limite operacional do turno:",
            )
            linhas = [linha.strip() for linha in conteudo.splitlines() if linha.strip()]
            escolhidas = [
                linha for linha in linhas
                if any(linha.startswith(prefixo) for prefixo in prefixos)
            ]
            if not escolhidas:
                return conteudo[:1100]
            reduzido = "\n".join(dict.fromkeys(escolhidas))
            return reduzido[:2200]

        try:
            limite_saida = int(novo.get("max_tokens") or 512)
        except (TypeError, ValueError):
            limite_saida = 512
        if limite_saida <= 128:
            limite_total, limite_principal = 5000, 2800
        elif limite_saida <= 256:
            limite_total, limite_principal = 7000, 4200
        elif limite_saida <= 400:
            limite_total, limite_principal = 8500, 5000
        else:
            limite_total, limite_principal = 12000, 5500

        mensagens = []
        if principal is not None:
            # O protocolo canônico termina depois da identidade. Cortar por
            # caracteres deixava personalidade, mas removia JSON/semântica.
            # O preparador pode antepor instruções do ato atual. O bloco
            # canônico continua atômico: proteja prefixo + base, sem promover
            # mensagens user/páginas a system nem preservar todo o sufixo.
            fim_base = max((
                inicio + len(base)
                for base in (BASE_SYSTEM_PROMPT, BASE_SYSTEM_PROMPT_RAPIDO)
                if (inicio := principal["content"].find(base)) >= 0
            ), default=0)
            mensagens.append({
                "role": "system",
                "content": principal["content"][:max(limite_principal, fim_base)],
            })
        for auxiliar in auxiliares:
            mensagens.append({
                "role": "system",
                "content": compactar_auxiliar(auxiliar),
            })

        # Reserva o restante para os últimos atos completos. É esse trecho que
        # permite entender continuidades como "por quê?" e "explica isso".
        # O orçamento limita apenas material opcional. A instrução e a fala
        # atuais são atômicas, inclusive no retry de 400. Não cortar o fim de
        # um veto, alvo ou receipt para caber mais personalidade/histórico.
        usados = sum(len(m["content"]) for m in mensagens)
        if instrucao_atual is not None:
            usados += len(instrucao_atual["content"])
        recentes_reverso = []
        for msg in reversed(dialogo):
            restante = limite_total - usados
            if restante <= 0 and msg is not usuario_atual:
                break
            conteudo = (
                msg["content"] if msg is usuario_atual
                else msg["content"][: min(1600, restante)]
            )
            if not conteudo:
                continue
            recentes_reverso.append((
                {"role": msg["role"], "content": conteudo}, msg is usuario_atual,
            ))
            usados += len(conteudo)
        for msg, eh_usuario_atual in reversed(recentes_reverso):
            if instrucao_atual is not None and instrucao_final is None and eh_usuario_atual:
                mensagens.append(dict(instrucao_atual))
            mensagens.append(msg)
        if instrucao_final is not None:
            mensagens.append(dict(instrucao_final))

        if not mensagens:
            mensagens = [{"role": "user", "content": "Responda em português, curto e natural."}]
    novo["messages"] = mensagens
    try:
        # Compactar contexto não deve mutilar a resposta de uma explicação ou
        # conta. O teto de saída já foi escolhido pelo perfil conversacional.
        novo["max_tokens"] = min(int(novo.get("max_tokens") or 512), 800)
    except (TypeError, ValueError):
        novo["max_tokens"] = 384
    return novo


def payload_precisa_compactar_llm_local(data: dict) -> bool:
    mensagens = data.get("messages") if isinstance(data, dict) else []
    if not isinstance(mensagens, list):
        return False
    total_chars = 0
    for msg in mensagens:
        if isinstance(msg, dict):
            total_chars += len(str(msg.get("content") or ""))
    try:
        max_tokens = int((data or {}).get("max_tokens") or 0)
    except (TypeError, ValueError):
        max_tokens = 0
    # O limiar acompanha a proporção da resposta. Pedidos curtos não precisam
    # carregar um contexto maior que a própria tarefa; matemática e
    # explicações preservam uma janela mais ampla.
    if max_tokens <= 128:
        limite_chars = 5000
    elif max_tokens <= 256:
        limite_chars = 7000
    elif max_tokens <= 400:
        limite_chars = 8500
    else:
        limite_chars = 9500
    return total_chars > limite_chars or max_tokens > 800


def _caracteres_payload(data: dict) -> int:
    mensagens = data.get("messages") if isinstance(data, dict) else []
    return sum(
        len(str(item.get("content") or ""))
        for item in list(mensagens or []) if isinstance(item, dict)
    )


def post_chat_llm(
    headers: dict,
    data: dict,
    *,
    base_url: str,
    local_timeout: int,
    remote_timeout: int,
    bad_request_until: float,
    lock: Any,
    requests_post: Callable[..., Any],
    print_fn: Callable[..., Any],
    timeout: int | None = None,
    prioridade_interativa: bool | None = None,
    espera_lock_interativa_s: float = 1.5,
    registrar_orcamento_prompt: Callable[..., Any] | None = None,
    somente_texto: bool = False,
) -> tuple[Any, float]:
    """Serializa chamadas locais e recupera 400 com payload compacto."""
    url = f"{base_url}/chat/completions"
    timeout = timeout_padrao(base_url, local_timeout, remote_timeout) if timeout is None else timeout
    local = endpoint_eh_local(base_url)

    if local and time.time() < float(bad_request_until or 0.0):
        return RespostaLLMFallback(
            conteudo_fallback_llm_local(data),
            motivo="circuito_temporario_ativo",
        ), float(bad_request_until or 0.0)

    def _post(payload: dict):
        externo={k:v for k,v in payload.items() if k!="_laylay_preservar_evento_sistema"}
        return requests_post(url, headers=headers, json=externo, timeout=timeout)

    if not local:
        if callable(registrar_orcamento_prompt):
            total = _caracteres_payload(data)
            try:
                registrar_orcamento_prompt(
                    etapa="transporte",
                    brutos=total,
                    selecionados=total,
                    truncados=0,
                    injetados=0,
                    enviados=total,
                )
            except Exception:
                pass
        return _post(data), float(bad_request_until or 0.0)

    pegou_lock = lock.acquire(blocking=False)
    if not pegou_lock:
        if prioridade_interativa is False:
            print_fn("🧠 [IA] tarefa secundária adiada porque a conversa está usando o modelo.")
            return RespostaLLMFallback(
                conteudo_fallback_llm_local(data),
                motivo="tarefa_secundaria_adiada",
                classe="esperada",
                impacto="nenhum",
                fallback="adiamento_tarefa_secundaria",
            ), float(bad_request_until or 0.0)
        # Uma fala nova do Pedro não deve ficar vários segundos atrás de uma
        # requisição antiga. Ainda damos uma janela curta para reaproveitar o
        # modelo já carregado, mas depois liberamos o fluxo com fallback.
        espera_lock = min(
            max(0.1, float(espera_lock_interativa_s or 0.1)),
            max(0.1, float(timeout or 0.1)),
        )
        print_fn(f"[IA] Modelo local ocupado; aguardando no máximo {espera_lock:.1f}s...")
        pegou_lock = lock.acquire(timeout=espera_lock)
        if not pegou_lock:
            print_fn("⚠️ [IA] Modelo local continuou ocupado; chamada liberada sem bloquear o fluxo.")
            contingencia = conteudo_fallback_llm_local(data)
            if not (contingencia.startswith('{"fala":') and '"comandos":[]' in contingencia):
                contingencia = FALHA_LLM_OCUPADA
            return RespostaLLMFallback(
                contingencia,
                motivo="modelo_local_ocupado",
            ), float(bad_request_until or 0.0)
    try:
        payload_envio = compactar_payload_llm_local(data) if payload_precisa_compactar_llm_local(data) else data
        if callable(registrar_orcamento_prompt):
            bruto = _caracteres_payload(data)
            enviado = _caracteres_payload(payload_envio)
            try:
                registrar_orcamento_prompt(
                    etapa="transporte",
                    brutos=bruto,
                    selecionados=enviado,
                    truncados=max(0, bruto - enviado),
                    injetados=0,
                    enviados=enviado,
                )
            except Exception:
                pass
        resp = _post(payload_envio)
        if resp.status_code == 400:
            if _recusa_por_capacidade(resp):
                print_fn("⚠️ [IA] capacidade recusada pelo modelo; causa preservada sem retry nem circuito global.")
                return resp, float(bad_request_until or 0.0)
            if _tem_schema_saida(payload_envio):
                print_fn("⚠️ [IA] 400 em saída estruturada; contrato preservado, sem retry permissivo.")
                return resp, float(bad_request_until or 0.0)
            detalhe = "" if somente_texto else f" Corpo: {str(resp.text or '')[:500]}"
            print_fn(f"⚠️ [IA] 400 do modelo local.{detalhe}")
            retry_data = compactar_payload_llm_local(payload_envio)
            if callable(registrar_orcamento_prompt):
                bruto_retry = _caracteres_payload(payload_envio)
                enviado_retry = _caracteres_payload(retry_data)
                try:
                    registrar_orcamento_prompt(
                        etapa="transporte_retry",
                        brutos=bruto_retry,
                        selecionados=enviado_retry,
                        truncados=max(0, bruto_retry - enviado_retry),
                        injetados=0,
                        enviados=enviado_retry,
                    )
                except Exception:
                    pass
            resp_retry = _post(retry_data)
            if _recusa_por_capacidade(resp_retry):
                return resp_retry, float(bad_request_until or 0.0)
            if resp_retry.status_code != 400:
                print_fn("✓ [IA] Requisição local recuperada com payload compacto.")
                return resp_retry, float(bad_request_until or 0.0)
            detalhe = "" if somente_texto else f" Corpo: {str(resp_retry.text or '')[:500]}"
            print_fn(f"⚠️ [IA] 400 persistiu no retry compacto.{detalhe}")
            novo_bad_request_until = time.time() + 20.0
            return RespostaLLMFallback(
                conteudo_fallback_llm_local(data),
                motivo="requisicao_invalida_persistente",
                classe="defeito",
            ), novo_bad_request_until
        if resp.status_code >= 500:
            print_fn(f"⚠️ [IA] {resp.status_code} temporário do modelo local; usando resposta contextual.")
            novo_bad_request_until = time.time() + 10.0
            return RespostaLLMFallback(
                conteudo_fallback_llm_local(data),
                motivo="servidor_llm_temporariamente_indisponivel",
            ), novo_bad_request_until
        return resp, float(bad_request_until or 0.0)
    finally:
        if pegou_lock:
            lock.release()


class LLMHttpRuntime:
    """Mantém configuração e estado transitório do transporte HTTP da LLM."""

    def __init__(
        self,
        *,
        base_url: str,
        local_timeout: int,
        remote_timeout: int,
        requests_post: Callable[..., Any],
        print_fn: Callable[..., Any] = print,
        ao_finalizar_conversa_modo_jogo: Callable[[], Any] | None = None,
        game_timeout: int = 15,
        game_idle_unload_s: float = 60.0,
        espera_lock_interativa_s: float = 1.5,
        timer_factory: Callable[..., Any] = threading.Timer,
        registrar_falha: Callable[..., Any] | None = None,
        registrar_orcamento_prompt: Callable[..., Any] | None = None,
        atividade_local_getter: Callable[[], bool] | None = None,
    ) -> None:
        self.base_url = str(base_url or "").rstrip("/")
        self.local_timeout = int(local_timeout)
        self.remote_timeout = int(remote_timeout)
        self.game_timeout = max(1, int(game_timeout))
        self.game_idle_unload_s = max(5.0, float(game_idle_unload_s))
        self.espera_lock_interativa_s = max(0.1, float(espera_lock_interativa_s))
        self.timer_factory = timer_factory
        self.requests_post = requests_post
        self.print_fn = print_fn
        self.ao_finalizar_conversa_modo_jogo = ao_finalizar_conversa_modo_jogo
        self.registrar_falha = registrar_falha
        self.registrar_orcamento_prompt = registrar_orcamento_prompt
        self.atividade_local_getter = atividade_local_getter
        # Estado e transporte não podem compartilhar o mesmo lock: uma chamada
        # local pode durar minutos, enquanto o monitor de jogos precisa ativar
        # o bloqueio imediatamente para mandar o Ollama liberar a GPU.
        self._state_lock = threading.RLock()
        self._request_lock = threading.RLock()
        self._bad_request_until = 0.0
        self._modo_jogo_ativo = False
        self._requisicoes_ativas = 0
        self._game_unload_timer: Any = None
        self._game_session_generation = 0
        self._game_session_state = "fria"

    def _relatar(
        self,
        codigo: str,
        erro: BaseException,
        *,
        classe: str = "degradacao",
        impacto: str = "servico",
        fallback: str = "sessao_jogo_sem_descarga_automatica",
        fase: str = "ciclo_sessao_jogo",
    ) -> bool:
        return relatar_falha_opcional(
            self.registrar_falha,
            "llm_http",
            codigo,
            erro=erro,
            classe=classe,
            impacto=impacto,
            fallback=fallback,
            dominio="llm",
            fase=fase,
        )

    @property
    def bad_request_until(self) -> float:
        with self._state_lock:
            return self._bad_request_until

    def endpoint_eh_local(self) -> bool:
        return endpoint_eh_local(self.base_url)

    @property
    def modo_jogo_ativo(self) -> bool:
        with self._state_lock:
            return self._modo_jogo_ativo

    @property
    def requisicao_local_em_andamento(self) -> bool:
        with self._state_lock:
            return bool(self.endpoint_eh_local() and (
                self._requisicoes_ativas > 0 or self._atividade_transporte_local()
            ))

    def _atividade_transporte_local(self) -> bool:
        """Inclui infraestrutura sem adquirir o lock de serialização HTTP."""
        if not self.endpoint_eh_local() or not callable(self.atividade_local_getter):
            return False
        try:
            return bool(self.atividade_local_getter())
        except Exception as erro:
            self._relatar("falha_consultar_atividade_local", erro,
                fallback="modelo_mantido_ate_confirmar_ociosidade", fase="atividade_local")
            # Estado desconhecido não autoriza descarregar por suposta ociosidade.
            return True

    def definir_modo_jogo(self, ativo: bool) -> None:
        with self._state_lock:
            self._modo_jogo_ativo = bool(ativo)
            if not ativo:
                self._game_session_state = "encerrada"
                self._game_session_generation += 1
                timer = self._game_unload_timer
                self._game_unload_timer = None
            else:
                self._game_session_state = "fria"
                timer = None
        if timer is not None:
            try:
                timer.cancel()
            except Exception as erro:
                # Timer é uma fronteira substituível; falhar ao cancelar não
                # invalida a resposta já entregue, mas precisa aparecer no diagnóstico.
                self._relatar("falha_cancelar_timer_jogo", erro)

    @property
    def estado_sessao_jogo(self) -> str:
        with self._state_lock:
            return self._game_session_state

    def _agendar_descarregamento_jogo(self) -> None:
        """Renova a sessão; o modelo só sai após silêncio conversacional."""
        with self._state_lock:
            if not self._modo_jogo_ativo:
                return
            anterior = self._game_unload_timer
            self._game_session_generation += 1
            geracao = self._game_session_generation
            self._game_session_state = "resfriando"
            timer = self.timer_factory(
                self.game_idle_unload_s,
                lambda: self._descarregar_sessao_jogo(geracao),
            )
            try:
                timer.daemon = True
            except Exception as erro:
                self._relatar(
                    "falha_configurar_timer_jogo",
                    erro,
                    fallback="timer_sem_daemon",
                )
            self._game_unload_timer = timer
        if anterior is not None:
            try:
                anterior.cancel()
            except Exception as erro:
                self._relatar("falha_cancelar_timer_anterior", erro)
        try:
            timer.start()
        except Exception as erro:
            with self._state_lock:
                if self._game_unload_timer is timer:
                    self._game_unload_timer = None
                    self._game_session_state = "fria"
            self._relatar("falha_iniciar_timer_jogo", erro)
            return
        self.print_fn(
            f"🎮 [CONVERSA:JOGO] sessão local mantida por até "
            f"{self.game_idle_unload_s:.0f}s de silêncio."
        )

    def _descarregar_sessao_jogo(self, geracao: int) -> None:
        with self._state_lock:
            if (
                geracao != self._game_session_generation
                or not self._modo_jogo_ativo
            ):
                return
            if self._requisicoes_ativas > 0 or self._atividade_transporte_local():
                reagendar = True
            else:
                reagendar = False
                self._game_unload_timer = None
                self._game_session_state = "encerrada"
        if reagendar:
            self._agendar_descarregamento_jogo()
            return
        if callable(self.ao_finalizar_conversa_modo_jogo):
            try:
                self.ao_finalizar_conversa_modo_jogo()
                self.print_fn("🎮 [CONVERSA:JOGO] sessão ociosa encerrada; VRAM liberada.")
            except Exception as erro:
                self.print_fn(f"⚠️ [MODO JOGO] não consegui descarregar a IA local: {erro}")
                self._relatar(
                    "falha_descarregar_modelo_jogo",
                    erro,
                    fallback="modelo_mantido_carregado",
                )

    def post(self, headers: dict, data: dict, timeout: int | None = None, *, somente_texto: bool = False):
        dados_envio = dict(data or {})
        permitir_conversa_jogo = bool(dados_envio.pop("_laylay_conversa_modo_jogo", False))
        percepcao_visual = bool(dados_envio.pop("_laylay_percepcao_visual", False))
        prioridade_interativa = dados_envio.pop("_laylay_prioridade_interativa", None)
        local_em_jogo = self.endpoint_eh_local() and self.modo_jogo_ativo
        if local_em_jogo and not (permitir_conversa_jogo or percepcao_visual):
            return RespostaLLMFallback(
                conteudo_fallback_modo_jogo(dados_envio),
                motivo="economia_modo_jogo",
                classe="esperada",
                impacto="nenhum",
                fallback="bloqueio_modelo_local_em_jogo",
            )

        if local_em_jogo and not percepcao_visual:
            # A resposta principal pode acordar o modelo uma única vez, usando
            # menos contexto e menos tokens para reduzir o impacto na partida.
            dados_envio = compactar_payload_llm_local(dados_envio)
            try:
                dados_envio["max_tokens"] = min(int(dados_envio.get("max_tokens") or 256), 256)
            except (TypeError, ValueError):
                dados_envio["max_tokens"] = 256
            self.print_fn("🎮 [MODO JOGO] conversa solicitada; IA local acordada só para esta resposta.")
            with self._state_lock:
                self._game_session_state = "respondendo"

        timeout_efetivo = timeout
        if timeout_efetivo is None and local_em_jogo:
            timeout_efetivo = self.game_timeout

        with self._state_lock:
            self._requisicoes_ativas += 1
            bad_request_until = self._bad_request_until
        try:
            resposta, novo_limite = post_chat_llm(
                headers,
                dados_envio,
                base_url=self.base_url,
                local_timeout=self.local_timeout,
                remote_timeout=self.remote_timeout,
                bad_request_until=bad_request_until,
                lock=self._request_lock,
                requests_post=self.requests_post,
                print_fn=self.print_fn,
                timeout=timeout_efetivo,
                prioridade_interativa=prioridade_interativa,
                espera_lock_interativa_s=self.espera_lock_interativa_s,
                registrar_orcamento_prompt=self.registrar_orcamento_prompt,
                somente_texto=somente_texto,
            )
            with self._state_lock:
                self._bad_request_until = novo_limite
            return resposta
        finally:
            with self._state_lock:
                self._requisicoes_ativas = max(0, self._requisicoes_ativas - 1)
            if local_em_jogo:
                self._agendar_descarregamento_jogo()


def criar_llm_http_runtime(**kwargs: Any) -> LLMHttpRuntime:
    return LLMHttpRuntime(**kwargs)


def executar_chat_llm(
    data: dict,
    *,
    post_chat: Callable[..., Any],
    interpretar_payload: Callable[[dict], str],
    api_key: str,
    http_referer: str,
    app_title: str,
    endpoint_local: bool,
    timeout: int | None = None,
    log: Callable[[str], Any] = print,
    registrar_falha: Callable[..., Any] | None = None,
    somente_texto: bool = False,
) -> str:
    """Executa uma chamada preparada e converte rede/payload em fala."""
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": http_referer,
        "X-Title": app_title,
    }
    try:
        opcoes = {}
        if timeout is not None:
            opcoes["timeout"] = timeout
        if somente_texto:
            opcoes["somente_texto"] = True
        response = post_chat(headers, data, **opcoes)
        if isinstance(response, RespostaLLMFallback):
            # Transportes externos podem devolver o mesmo contrato sem passar
            # pelo runtime local. O relator suprime duplicatas por janela.
            if response.motivo and callable(registrar_falha):
                registrar_falha(
                    "llm_http",
                    response.motivo,
                    classe=response.classe,
                    impacto=response.impacto,
                    fallback=response.fallback,
                )
            if somente_texto:
                if response.motivo in {
                    "modelo_local_ocupado", "circuito_temporario_ativo", "servidor_llm_temporariamente_indisponivel",
                }:
                    return FALHA_LLM_OCUPADA
                return FALHA_LLM_INDISPONIVEL
        if response.status_code == 401:
            log("Erro 401 (Unauthorized) no OpenRouter.")
            if callable(registrar_falha):
                registrar_falha(
                    "llm_http", "credencial_recusada",
                    classe="defeito", impacto="turno",
                    fallback="aviso_credencial",
                )
            return FALHA_LLM_INDISPONIVEL if somente_texto else "Cheque sua chave do OpenRouter."
        if response.status_code == 400:
            capacidade = _recusa_por_capacidade(response)
            if callable(registrar_falha):
                registrar_falha('llm_http', 'limite_contexto' if capacidade else 'requisicao_recusada',
                    classe='defeito', impacto='turno', fallback='aviso_falha_geracao')
            return FALHA_LLM_CONTEXTO if capacidade else FALHA_LLM_REQUISICAO
        if response.status_code == 404 and not endpoint_local:
            modelo = re.sub(
                r"[^A-Za-z0-9._:/-]+", "",
                str((data or {}).get("model") or "configurado"),
            )[:160]
            log(
                "Erro 404 na OpenRouter: o modelo "
                f"{modelo or 'configurado'} não existe ou está sem provedor ativo."
            )
            if callable(registrar_falha):
                registrar_falha(
                    "llm_http", "modelo_remoto_indisponivel",
                    classe="defeito", impacto="turno",
                    fallback="troca_modelo_openrouter",
                )
            return FALHA_LLM_INDISPONIVEL
        response.raise_for_status()
        payload = response.json()
        return interpretar_payload(payload)
    except requests.exceptions.ReadTimeout as erro:
        log("Timeout na LLM local/API." if somente_texto else f"Timeout na LLM local/API: {erro}")
        if callable(registrar_falha):
            registrar_falha(
                "llm_http", "timeout_resposta", erro=erro,
                classe="degradacao", impacto="turno",
                fallback="contingencia_conversacional",
            )
        return FALHA_LLM_TIMEOUT
    except requests.exceptions.RequestException as erro:
        log("Erro na API da LLM." if somente_texto else f"Erro na API: {erro}")
        if callable(registrar_falha):
            registrar_falha(
                "llm_http", "transporte_indisponivel", erro=erro,
                classe="degradacao", impacto="turno",
                fallback="contingencia_conversacional",
            )
        return FALHA_LLM_INDISPONIVEL
