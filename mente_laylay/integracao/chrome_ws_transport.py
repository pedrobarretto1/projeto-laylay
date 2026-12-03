"""Transporte WebSocket da extensao Chrome."""

from __future__ import annotations

import asyncio
import json
import threading
import time
import uuid
from typing import Any, Callable, Dict


def _get(ctx: Dict[str, Any], key: str, default: Any = None) -> Any:
    if isinstance(ctx, dict) and key in ctx:
        return ctx.get(key, default)
    return default


class ChromeSolicitacoesRuntime:
    """Centraliza pedidos e respostas correlacionadas da extensao Chrome.

    O runtime nao decide intencoes nem produz fala. Ele apenas mantem o estado
    transitorio do transporte para que todas as habilidades consultem a mesma
    conexao e as mesmas filas de resposta.
    """

    def __init__(
        self,
        *,
        obter_loop: Callable[[], Any],
        obter_extensoes: Callable[[], Any],
        transmitir: Callable[[str], Any],
        log: Callable[[str], Any] = print,
        registrar_falha: Callable[..., Any] | None = None,
    ) -> None:
        self._obter_loop = obter_loop
        self._obter_extensoes = obter_extensoes
        self._transmitir = transmitir
        self.log = log
        self.registrar_falha = registrar_falha
        self.pendencias_abas: Dict[str, Any] = {}
        self.pendencias_aba_ativa: Dict[str, Any] = {}
        self.pendencias_checagem_abas: Dict[str, Any] = {}
        self.pendencias_conteudo_pagina: Dict[str, Any] = {}
        self.pendencias_comandos: Dict[str, Any] = {}
        self.pendencias_lock = threading.RLock()
        self.ultimo_resultado_comando: Dict[str, Any] = {}
        self._contador_lock = threading.Lock()
        self._contador = 0

    def _registrar_erro(self, codigo: str, erro: Exception) -> None:
        self.log(
            f"⚠️ [CHROME:TRANSPORTE] {codigo}: "
            f"{type(erro).__name__}: {erro}"
        )
        if callable(self.registrar_falha):
            try:
                self.registrar_falha(
                    "chrome_transporte", codigo, erro=erro,
                )
            except Exception as erro_diagnostico:
                self.log(
                    "⚠️ [CHROME:TRANSPORTE] diagnóstico recusou falha: "
                    f"{type(erro_diagnostico).__name__}"
                )

    def _novo_request_id(self) -> str:
        # O contador evita colisao quando dois pedidos nascem no mesmo milissegundo.
        with self._contador_lock:
            self._contador += 1
            contador = self._contador
        return f"{int(time.time() * 1000)}-{contador}"

    def conectado(self) -> bool:
        try:
            return self._obter_loop() is not None and bool(self._obter_extensoes())
        except Exception as erro:
            self._registrar_erro("consulta_conexao", erro)
            return False

    def _enviar_no_loop(self, mensagem: Dict[str, Any], destinatario: Any = None) -> bool:
        loop = self._obter_loop()
        if loop is None:
            return False
        try:
            asyncio.run_coroutine_threadsafe(
                (destinatario.send if destinatario is not None else self._transmitir)(json.dumps(mensagem)),
                loop,
            )
            return True
        except Exception as erro:
            self._registrar_erro("envio_assincrono", erro)
            return False

    def enviar_confirmado(self, mensagem: Dict[str, Any], timeout_s: float = 1.5) -> bool:
        """Confirma que ao menos uma extensao recebeu a mensagem no socket."""
        loop = self._obter_loop()
        if loop is None:
            return False
        try:
            futuro = asyncio.run_coroutine_threadsafe(
                self._transmitir(json.dumps(mensagem)),
                loop,
            )
            enviados = futuro.result(timeout=max(0.1, float(timeout_s)))
            return bool(enviados)
        except Exception as erro:
            self._registrar_erro("confirmacao_socket", erro)
            return False

    def executar_confirmado(self, mensagem: Dict[str, Any], timeout_s: float = 3.0) -> bool:
        """Aguarda a extensão devolver o resultado real de um comando de página."""
        resultado = self._aguardar_resultado_comando(mensagem, timeout_s)
        self.ultimo_resultado_comando = resultado
        return resultado.get("ok") is True

    def executar_acao_pagina(self, operacao: dict[str, Any]) -> dict[str, Any]:
        extensoes = list(self._obter_extensoes())
        if len(extensoes) != 1:
            return {"status": "multiple_browsers" if extensoes else "offline"}
        return self._aguardar_resultado_comando(
            {"action": "page_action", "payload": operacao,
             "expiresAt": int(time.time() * 1000) + 5000},
            6.0,
            destinatario=extensoes[0],
        )

    def _aguardar_resultado_comando(
        self, mensagem: Dict[str, Any], timeout_s: float, *, destinatario: Any = None,
    ) -> dict[str, Any]:
        if not self.conectado():
            return {}
        request_id = str(mensagem.get("requestId") or self._novo_request_id())
        evento = threading.Event()
        entrada = {"event": evento, "result": None}
        with self.pendencias_lock:
            self.pendencias_comandos[request_id] = entrada
        payload = dict(mensagem)
        payload["requestId"] = request_id
        enviado = (
            self._enviar_no_loop(payload) if destinatario is None
            else self._enviar_no_loop(payload, destinatario)
        )
        if not enviado:
            with self.pendencias_lock:
                self.pendencias_comandos.pop(request_id, None)
            return {}
        respondeu = evento.wait(max(0.1, float(timeout_s)))
        with self.pendencias_lock:
            final = self.pendencias_comandos.pop(request_id, None) or entrada
        resultado = final.get("result")
        if not respondeu or not isinstance(resultado, dict):
            return {}
        if destinatario is not None and resultado.get("action") != mensagem.get("action"):
            return {}
        return dict(resultado)

    def solicitar_lista_abas(self, timeout_s: float = 6.0) -> list[Any]:
        if not self.conectado():
            return []
        request_id = self._novo_request_id()
        evento = threading.Event()
        with self.pendencias_lock:
            self.pendencias_abas[request_id] = {"event": evento, "tabs": []}
        if not self._enviar_no_loop({"action": "get_tabs_list", "requestId": request_id}):
            with self.pendencias_lock:
                self.pendencias_abas.pop(request_id, None)
            return []
        respondeu = evento.wait(max(0.0, float(timeout_s)))
        with self.pendencias_lock:
            entrada = self.pendencias_abas.pop(request_id, None) or {}
        if not respondeu:
            return []
        abas = entrada.get("tabs")
        return abas if isinstance(abas, list) else []

    def solicitar_tab_reciclagem(self, target_domain: str, timeout_s: float = 3.0) -> int | None:
        if not self.conectado():
            return None
        dominio = str(target_domain or "").strip().lower().split(":")[0]
        if dominio.startswith("www."):
            dominio = dominio[4:]
        if not dominio:
            return None

        request_id = self._novo_request_id()
        evento = threading.Event()
        with self.pendencias_lock:
            self.pendencias_checagem_abas[request_id] = {"event": evento, "tabId": None}
        mensagem = {"action": "check_tabs", "requestId": request_id, "target_domain": dominio}
        if not self._enviar_no_loop(mensagem):
            with self.pendencias_lock:
                self.pendencias_checagem_abas.pop(request_id, None)
            return None
        respondeu = evento.wait(max(0.0, float(timeout_s)))
        with self.pendencias_lock:
            entrada = self.pendencias_checagem_abas.pop(request_id, None) or {}
        if not respondeu:
            return None
        tab_id = entrada.get("tabId")
        return int(tab_id) if isinstance(tab_id, int) else None

    def solicitar_aba_ativa(self, timeout_s: float = 4.0) -> Dict[str, Any]:
        # P0_NAVEGADOR_ABA_ATIVA_REAL_V4_20260815
        # Estado geral do navegador não pode depender do seletor de player do
        # YouTube: a aba audível pode estar em segundo plano.
        vazio = {
            "url": "",
            "title": "",
            "tabId": None,
            "windowId": None,
            "active": False,
        }
        if not self.conectado():
            return vazio
        loop = self._obter_loop()
        if loop is None:
            return vazio

        async def _solicitar() -> Dict[str, Any]:
            request_id = self._novo_request_id()
            futuro = asyncio.get_running_loop().create_future()
            with self.pendencias_lock:
                self.pendencias_aba_ativa[request_id] = futuro
            try:
                await self._transmitir(json.dumps({
                    "action": "get_active_tab_url",
                    "requestId": request_id,
                }))
                resposta = await asyncio.wait_for(
                    futuro,
                    timeout=max(0.0, float(timeout_s)),
                )
                if not isinstance(resposta, dict):
                    return vazio
                tab_id = resposta.get("tabId")
                window_id = resposta.get("windowId")
                return {
                    "url": str(resposta.get("url") or ""),
                    "title": str(resposta.get("title") or ""),
                    "tabId": (
                        tab_id
                        if isinstance(tab_id, int) and not isinstance(tab_id, bool)
                        else None
                    ),
                    "windowId": (
                        window_id
                        if isinstance(window_id, int) and not isinstance(window_id, bool)
                        else None
                    ),
                    "active": resposta.get("active") is True,
                }
            except Exception as erro:
                self._registrar_erro("consulta_aba_ativa", erro)
                return vazio
            finally:
                with self.pendencias_lock:
                    self.pendencias_aba_ativa.pop(request_id, None)

        try:
            futuro = asyncio.run_coroutine_threadsafe(_solicitar(), loop)
            return futuro.result(timeout=max(0.0, float(timeout_s)) + 0.5)
        except Exception as erro:
            self._registrar_erro("espera_aba_ativa", erro)
            return vazio

    async def solicitar_conteudo_pagina(self, timeout_s: float = 15.0) -> Dict[str, Any]:
        if not self._obter_extensoes():
            print("❌ Nenhuma extensão conectada para solicitar conteúdo da página.")
            return {"success": False, "error": "Nenhuma extensão conectada"}
        if self._obter_loop() is None:
            print("❌ ws_loop não inicializado.")
            return {"success": False, "error": "ws_loop não inicializado"}

        request_id = str(uuid.uuid4())
        futuro = asyncio.get_running_loop().create_future()
        with self.pendencias_lock:
            self.pendencias_conteudo_pagina[request_id] = futuro
        try:
            await self._transmitir(json.dumps({"action": "get_page_content", "requestId": request_id}))
            print(f"[WS] Solicitando conteúdo da página com requestId: {request_id}")
            resposta = await asyncio.wait_for(futuro, timeout=max(0.0, float(timeout_s)))
            print(f"[WS] Resposta de conteúdo da página recebida para requestId: {request_id}")
            return resposta
        except asyncio.TimeoutError:
            print(f"❌ Timeout ao aguardar conteúdo da página para requestId: {request_id}")
            return {"success": False, "error": "Timeout ao obter conteúdo da página"}
        except Exception as exc:
            print(f"❌ Erro ao solicitar conteúdo da página: {exc}")
            return {"success": False, "error": str(exc)}
        finally:
            with self.pendencias_lock:
                self.pendencias_conteudo_pagina.pop(request_id, None)


async def broadcast_command(ctx: Dict[str, Any], msg: str) -> int:
    """Envia mensagem para todas as extensoes Chrome conectadas."""
    connected_extensions = _get(ctx, "connected_extensions", set())
    enviados = 0
    for client in list(connected_extensions):
        try:
            await client.send(msg)
            enviados += 1
        except Exception as e:
            print(f"❌ ERRO AO ENVIAR PARA CLIENTE: {type(e).__name__} → {e}")
            try:
                connected_extensions.discard(client)
            except Exception:
                pass
    return enviados
