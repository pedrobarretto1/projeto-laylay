"""Canal textual do chat mobile. A fila possui o histórico e a vigência dos turnos."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
from threading import Event
from time import monotonic
from typing import Any
from urllib.parse import urlsplit

import requests

from mente_laylay.cognicao.estado_tecnico_llm import categoria_estado_tecnico_llm
from mente_laylay.integracao.registro_conversa_llm import (
    ContextoCanalConversa,
    PedidoModelo,
    PortaModeloLLM,
)
from mente_laylay.personalidade.perfil_amizade import (
    CONTRATO_AMIZADE_COMPACTO,
    IDENTIDADE_VOZ_LAYLAY,
)


LIMITE_TEXTO = 2_000
LIMITE_RESPOSTA = 12_000
LIMITE_CONTEXTO = 12_000
LIMITE_TURNOS_HISTORICO = 12
LEASE_S = 300
_TOKEN_WORKER = re.compile(r"[A-Za-z0-9_-]{43}")
_CODIGO_MOBILE = re.compile(r"[A-Za-z0-9_-]{43}")
_FALHAS_TRANSITORIAS_MODELO = frozenset({
    "chamada_nao_disponivel", "timeout", "orcamento_circuito_aberto", "orcamento_probe_em_andamento",
})

_CONTEXTO_MOBILE = ContextoCanalConversa(
    canal="chat_mobile",
    interlocutor="pessoa conversando pelo app",
    somente_texto=True,
    instrucao=(
        "Este chat responde exclusivamente por texto. Use somente o histórico desta conversa e "
        "a mensagem atual como contexto sobre a pessoa. Pedidos de ações externas devem receber "
        "uma explicação curta da limitação do chat. Não afirme que viu o PC, usou uma ferramenta "
        "ou executou uma ação. Escreva apenas a resposta para a pessoa, sem envelope operacional."
    ),
)


class _FalhaTransitoriaModelo(Exception):
    pass


class RespostaTextoMobile:
    def __init__(self, modelo: PortaModeloLLM) -> None:
        self._modelo = modelo

    def __call__(self, texto: str, historico: Sequence[tuple[str, str]]) -> str | None:
        recentes: list[tuple[str, str]] = []
        restante = LIMITE_CONTEXTO - len(texto)
        for pergunta, resposta in reversed(historico[-LIMITE_TURNOS_HISTORICO:]):
            if len(pergunta) + len(resposta) > restante:
                if not recentes and restante > len(pergunta):
                    recentes.append((pergunta, resposta[:restante - len(pergunta)]))
                break
            recentes.append((pergunta, resposta))
            restante -= len(pergunta) + len(resposta)

        mensagens = [{
            "role": "system",
            "content": f"{IDENTIDADE_VOZ_LAYLAY}\n\n{CONTRATO_AMIZADE_COMPACTO}",
        }]
        for pergunta, resposta in reversed(recentes):
            mensagens.extend((
                {"role": "user", "content": pergunta},
                {"role": "assistant", "content": resposta},
            ))
        mensagens.append({"role": "user", "content": texto})

        resultado = self._modelo.executar(PedidoModelo.criar(
            mensagens,
            contexto_fechado=True,
            contexto_canal=_CONTEXTO_MOBILE,
            com_tools=False,
            prioridade_interativa=True,
            tipo_chamada="chat_mobile",
            classe_timeout="longa",
            timeout=60,
        ))
        resposta = resultado.texto.strip() if isinstance(resultado.texto, str) else ""
        categoria = categoria_estado_tecnico_llm(resposta)
        if categoria in _FALHAS_TRANSITORIAS_MODELO:
            raise _FalhaTransitoriaModelo(categoria)
        if not resultado.sucesso or not resposta or categoria:
            return None
        return resposta[:LIMITE_RESPOSTA]


class _FalhaFila(Exception):
    def __init__(self, codigo: str, *, temporaria: bool = True) -> None:
        super().__init__(codigo)
        self.codigo = codigo
        self.temporaria = temporaria


@dataclass(frozen=True, repr=False)
class _Turno:
    request_id: str
    claim_token: str
    texto: str
    historico: list[tuple[str, str]]


def _texto_valido(valor: Any, limite: int) -> bool:
    return isinstance(valor, str) and 0 < len(valor) <= limite and bool(valor.strip()) and "\0" not in valor


def _ler_turno(dados: dict[str, Any]) -> _Turno | None:
    if "turn" not in dados:
        raise _FalhaFila("turno_invalido")
    turno = dados["turn"]
    if turno is None:
        return None
    if not isinstance(turno, dict) or not all(
        _texto_valido(turno.get(chave), limite)
        for chave, limite in (("requestId", 128), ("claimToken", 128), ("conversationId", 128), ("text", LIMITE_TEXTO))
    ):
        raise _FalhaFila("turno_invalido")
    historico = turno.get("history")
    if not isinstance(historico, list) or len(historico) > LIMITE_TURNOS_HISTORICO:
        raise _FalhaFila("historico_invalido")
    if not all(
        isinstance(par, dict)
        and _texto_valido(par.get("text"), LIMITE_TEXTO)
        and _texto_valido(par.get("reply"), LIMITE_RESPOSTA)
        for par in historico
    ):
        raise _FalhaFila("historico_invalido")
    return _Turno(
        turno["requestId"], turno["claimToken"], turno["text"],
        [(par["text"], par["reply"]) for par in historico],
    )


class ChatMobileRuntime:
    """Consome um turno por vez e preserva a conclusão enquanto o lease estiver vigente."""

    def __init__(
        self,
        url: str,
        token: str,
        responder: Callable[[str, list[tuple[str, str]]], str | None],
        *,
        stop_event: Event,
        intervalo_ocioso_s: float = 15.0,
        atraso_erro_s: float = 2.0,
        atraso_modelo_s: float = 6.0,
        registrar_falha: Callable[[str, str], Any] | None = None,
    ) -> None:
        if not _url_worker_valida(url, permitir_loopback=True) or not _TOKEN_WORKER.fullmatch(token):
            raise ValueError("endereço ou credencial do worker inválidos")
        self._url = url.rstrip("/")
        self._token = token
        self._responder = responder
        self._parar = stop_event
        self._intervalo_ocioso_s = intervalo_ocioso_s
        self._atraso_erro_s = atraso_erro_s
        self._atraso_modelo_s = atraso_modelo_s
        self._registrar_falha = registrar_falha

    def _relatar(self, codigo: str) -> None:
        if self._registrar_falha is not None:
            self._registrar_falha("chat_mobile", codigo)

    def _post(self, sessao: requests.Session, operacao: str, corpo: dict[str, Any]) -> dict[str, Any]:
        try:
            with sessao.post(
                f"{self._url}/v1/worker/{operacao}", json=corpo,
                timeout=(4, 10), allow_redirects=False,
            ) as resposta:
                status = resposta.status_code
                if status != 200:
                    raise _FalhaFila(f"http_{status}", temporaria=status in {408, 429} or status >= 500)
                dados = resposta.json()
        except requests.exceptions.JSONDecodeError:
            raise _FalhaFila("resposta_invalida") from None
        except requests.RequestException:
            raise _FalhaFila("api_indisponivel") from None
        if not isinstance(dados, dict):
            raise _FalhaFila("resposta_invalida")
        return dados

    def _gerar_resposta(self, turno: _Turno, prazo: float) -> str | None:
        for tentativa in range(3):
            if self._parar.is_set() or monotonic() >= prazo:
                return None
            try:
                resposta = self._responder(turno.texto, turno.historico)
            except _FalhaTransitoriaModelo as erro:
                self._relatar(f"modelo_{erro}")
                if tentativa < 2:
                    atraso = min(self._atraso_modelo_s * (tentativa + 1), max(0.0, prazo - monotonic()))
                    self._parar.wait(atraso)
                continue
            except Exception:
                self._relatar("modelo_falhou")
                return None
            if not _texto_valido(resposta, LIMITE_RESPOSTA):
                self._relatar("modelo_sem_resposta")
                return None
            return resposta
        return None

    def executar(self) -> None:
        pendente: dict[str, Any] | None = None
        prazo = 0.0
        atraso = self._atraso_erro_s
        with requests.Session() as sessao:
            sessao.trust_env = False
            sessao.headers["Authorization"] = f"Bearer {self._token}"
            while not self._parar.is_set():
                if pendente is not None and monotonic() >= prazo:
                    self._relatar("lease_expirou")
                    pendente = None
                try:
                    if pendente is None:
                        inicio_claim = monotonic()
                        turno = _ler_turno(self._post(sessao, "claim", {}))
                        atraso = self._atraso_erro_s
                        if turno is None:
                            self._parar.wait(self._intervalo_ocioso_s)
                            continue
                        prazo = inicio_claim + LEASE_S
                        if self._parar.is_set():
                            return
                        pendente = {
                            "requestId": turno.request_id,
                            "claimToken": turno.claim_token,
                            "reply": self._gerar_resposta(turno, prazo),
                        }
                    else:
                        dados = self._post(sessao, "complete", pendente)
                        if type(dados.get("saved")) is not bool:
                            raise _FalhaFila("conclusao_invalida")
                        if not dados["saved"]:
                            self._relatar("conclusao_recusada")
                        pendente = None
                        atraso = self._atraso_erro_s
                except _FalhaFila as erro:
                    self._relatar(erro.codigo)
                    if not erro.temporaria:
                        return
                    espera = min(atraso, max(0.0, prazo - monotonic())) if pendente is not None else atraso
                    self._parar.wait(espera)
                    atraso = min(atraso * 2, 60.0)


def _url_worker_valida(url: str, *, permitir_loopback: bool = False) -> bool:
    if "?" in url or "#" in url or any(caractere.isspace() for caractere in url):
        return False
    try:
        partes = urlsplit(url)
        host = partes.hostname
        porta = partes.port
        protocolo_valido = partes.scheme == "https" or (
            permitir_loopback and partes.scheme == "http" and host in {"localhost", "127.0.0.1", "::1"}
        )
        return (
            protocolo_valido and bool(host) and (porta is None or porta > 0)
            and partes.username is None and partes.password is None
        )
    except ValueError:
        return False


def carregar_configuracao_worker_mobile(
    *,
    pasta_memoria: str | Path,
    registrar_falha: Callable[[str, str], Any] | None = None,
) -> tuple[str, str] | None:
    """Lê a configuração HTTPS do worker compartilhada pelos serviços móveis."""
    local = {}
    caminho = Path(pasta_memoria) / "chat_mobile_local.json"
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8-sig"))
        if not isinstance(dados, dict):
            raise ValueError("configuração inválida")
        local = dados
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        if registrar_falha is not None:
            registrar_falha("chat_mobile", "arquivo_configuracao_invalido")

    url = os.environ.get("LAYLAY_CHAT_API_URL", local.get("url", ""))
    token = os.environ.get("LAYLAY_CHAT_WORKER_TOKEN", local.get("token", ""))
    if not url and not token:
        return None
    if not isinstance(url, str) or not isinstance(token, str):
        url, token = "", ""
    if not _url_worker_valida(url.strip()) or not _TOKEN_WORKER.fullmatch(token.strip()):
        if registrar_falha is not None:
            registrar_falha("chat_mobile", "configuracao_incompleta_ou_invalida")
        return None
    return url.strip(), token.strip()


def carregar_codigo_pareamento_mobile(pasta_memoria: str | Path) -> str | None:
    """Lê a chave móvel provisionada, protegida no formato SecureString do Windows."""
    try:
        import win32crypt

        caminho = Path(pasta_memoria) / "chat_mobile_pairing.dpapi"
        with caminho.open("r", encoding="utf-8-sig") as arquivo:
            protegido = bytes.fromhex(arquivo.read(8193).strip())
        if not protegido or len(protegido) > 4096:
            return None
        _, bruto = win32crypt.CryptUnprotectData(protegido, None, None, None, 1)
        codigo = bytes(bruto).decode("utf-16-le")
    except Exception:
        # O DPAPI e a leitura podem falhar. Nenhum detalhe ou segredo sai para logs.
        return None
    return codigo if _CODIGO_MOBILE.fullmatch(codigo) else None


def criar_chat_mobile_runtime(
    *,
    modelo: PortaModeloLLM,
    pasta_memoria: str | Path,
    stop_event: Event,
    registrar_falha: Callable[[str, str], Any] | None = None,
) -> ChatMobileRuntime | None:
    """Ativa o chat se o desktop já possui a credencial do worker mobile."""
    configuracao = carregar_configuracao_worker_mobile(
        pasta_memoria=pasta_memoria, registrar_falha=registrar_falha,
    )
    if configuracao is None:
        return None
    return ChatMobileRuntime(
        *configuracao, RespostaTextoMobile(modelo),
        stop_event=stop_event, registrar_falha=registrar_falha,
    )
