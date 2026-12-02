"""Publica as projeções de leitura do desktop para o app pareado."""

from __future__ import annotations

from collections.abc import Callable, Mapping
import math
from pathlib import Path
import re
from threading import Event
from time import time
from typing import Any

import requests

from mente_laylay.integracao.chat_mobile import (
    _TOKEN_WORKER,
    _url_worker_valida,
    carregar_configuracao_worker_mobile,
)
from mente_laylay.integracao.desktop_bridge import (
    _texto_publico_dashboard,
    sanitizar_dashboard_estado,
)


_ESTADOS_MIDIA = {"playing", "paused", "ended"}
_IDADE_PLAYER_S = 30.0
_MARGEM_RELOGIO_S = 2.0


def _numero(valor: Any, maximo: float) -> float:
    if type(valor) in {int, float} and 0 <= valor <= maximo and math.isfinite(valor):
        return float(valor)
    return 0.0


def _retrato_midia(player: Mapping[str, Any], agora: float) -> dict[str, Any] | None:
    video_id = player.get("video_id")
    if not isinstance(video_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        return None
    estado = player.get("state")
    if not isinstance(estado, str) or estado not in _ESTADOS_MIDIA:
        return None
    observado = _numero(player.get("observed_at"), 9_999_999_999)
    if not observado or not -_MARGEM_RELOGIO_S <= agora - observado <= _IDADE_PLAYER_S:
        return None
    origem_bruta = player.get("_source_observed_at")
    if origem_bruta not in (None, 0):
        origem = _numero(origem_bruta, 9_999_999_999_999)
        if origem > 99_999_999_999:
            origem /= 1000.0
        if not origem or not -_MARGEM_RELOGIO_S <= agora - origem <= _IDADE_PLAYER_S:
            return None
        observado = min(observado, origem)
    titulo = _texto_publico_dashboard(player.get("title"), 180, fallback="")
    if not titulo:
        return None
    duracao = _numero(player.get("duration_seconds"), 86_400)
    posicao = _numero(player.get("position_seconds"), 86_400)
    return {
        "id": video_id,
        "title": titulo,
        "channel": _texto_publico_dashboard(player.get("channel"), 120, fallback=""),
        "state": estado,
        "position": min(posicao, duracao) if duracao else posicao,
        "duration": duracao,
        "observedAt": observado,
    }


def projetar_video(player: Mapping[str, Any] | None, agora: float) -> dict[str, Any] | None:
    if not isinstance(player, Mapping) or player.get("is_ad") is not False:
        return None
    return _retrato_midia(player, agora)


def _projetar_musica(retrato: Mapping[str, Any], agora: float) -> dict[str, Any] | None:
    capturado = _numero(retrato.get("catalog_observed_at"), 9_999_999_999)
    if retrato.get("catalog_available") is not True or not 0 < capturado <= agora + _MARGEM_RELOGIO_S:
        return None
    listas = []
    for item in list(retrato.get("catalog") or ())[:40]:
        if not isinstance(item, Mapping):
            continue
        nome = _texto_publico_dashboard(item.get("name"), 80, fallback="")
        quantidade = item.get("count")
        if nome and type(quantidade) is int and 0 <= quantidade <= 10_000:
            listas.append({"name": nome, "count": quantidade})
    return {"current": _retrato_midia(retrato, agora), "playlists": listas, "capturedAt": capturado}


def _projetar_casa(retrato: Mapping[str, Any], agora: float) -> dict[str, Any] | None:
    publico = sanitizar_dashboard_estado({"iot": retrato})["iot"]
    capturado = publico["observed_at"]
    if (
        publico["freshness"] == "unavailable"
        or publico["mode"] not in {"simulado", "tuya"}
        or not 0 < capturado <= agora + _MARGEM_RELOGIO_S
    ):
        return None
    dispositivos = []
    for item in publico["devices"]:
        observado = item["state_observed_at"]
        estado = item["state"]
        if observado > agora + _MARGEM_RELOGIO_S:
            observado, estado = 0.0, "unknown"
        dispositivos.append({
            "id": item["name"], "name": item["display_name"], "room": item["room"],
            "type": item["type"], "state": estado, "observedAt": observado,
        })
    return {"simulated": publico["mode"] == "simulado", "devices": dispositivos, "capturedAt": capturado}


class CompanionMobileRuntime:
    def __init__(
        self, url: str, token: str, *,
        musica_getter: Callable[[], Mapping[str, Any]],
        casa_getter: Callable[[], Mapping[str, Any]],
        video_getter: Callable[[], Mapping[str, Any] | None],
        stop_event: Event,
        registrar_falha: Callable[[str, str], Any] | None = None,
        intervalo_s: float = 25.0,
        clock: Callable[[], float] = time,
    ) -> None:
        if not _url_worker_valida(url, permitir_loopback=True) or not _TOKEN_WORKER.fullmatch(token):
            raise ValueError("endereço ou credencial do worker inválidos")
        self._url = url.rstrip("/") + "/v1/worker/companion"
        self._token = token
        self._musica_getter = musica_getter
        self._casa_getter = casa_getter
        self._video_getter = video_getter
        self._parar = stop_event
        self._registrar_falha = registrar_falha
        self._intervalo_s = intervalo_s
        self._clock = clock
        self._musica: dict[str, Any] | None = None
        self._casa: dict[str, Any] | None = None
        self._falhas: dict[str, str] = {}

    def _falha(self, dominio: str, codigo: str | None) -> None:
        if codigo is None:
            self._falhas.pop(dominio, None)
        elif self._falhas.get(dominio) != codigo:
            self._falhas[dominio] = codigo
            if self._registrar_falha is not None:
                self._registrar_falha("companion_mobile", codigo)

    def _ler(self, dominio, getter, projetar):
        try:
            retrato = projetar(getter(), self._clock())
        except Exception:
            self._falha(dominio, "leitura_" + dominio)
            return None
        self._falha(dominio, None)
        return retrato

    def _retrato(self) -> dict[str, Any]:
        musica = self._ler("musica", self._musica_getter, _projetar_musica)
        if musica is not None:
            self._musica = musica
        casa = self._ler("casa", self._casa_getter, _projetar_casa)
        if casa is not None:
            self._casa = casa
        video = self._ler("video", self._video_getter, projetar_video)
        musica = self._musica
        if musica is not None and (musica["current"] is not None and (
            self._clock() - musica["current"]["observedAt"] > _IDADE_PLAYER_S
        )):
            musica = {**musica, "current": None}
        return {"music": musica, "home": self._casa, "video": video}

    def executar(self) -> None:
        with requests.Session() as sessao:
            sessao.trust_env = False
            sessao.headers["Authorization"] = f"Bearer {self._token}"
            while not self._parar.is_set():
                retrato = self._retrato()
                if self._parar.is_set():
                    return
                try:
                    with sessao.post(
                        self._url, json=retrato, timeout=(4, 10), allow_redirects=False,
                    ) as resposta:
                        if resposta.status_code != 200:
                            codigo = f"http_{resposta.status_code}"
                        else:
                            dados = resposta.json()
                            codigo = None if isinstance(dados, dict) and dados.get("saved") is True else "publicacao_recusada"
                except requests.exceptions.JSONDecodeError:
                    codigo = "resposta_invalida"
                except requests.RequestException:
                    codigo = "api_indisponivel"
                self._falha("publicacao", codigo)
                self._parar.wait(self._intervalo_s)


def criar_companion_mobile_runtime(
    *,
    pasta_memoria: str | Path,
    musica_getter: Callable[[], Mapping[str, Any]],
    casa_getter: Callable[[], Mapping[str, Any]],
    video_getter: Callable[[], Mapping[str, Any] | None],
    stop_event: Event,
    registrar_falha: Callable[[str, str], Any] | None = None,
) -> CompanionMobileRuntime | None:
    configuracao = carregar_configuracao_worker_mobile(pasta_memoria=pasta_memoria)
    if configuracao is None:
        return None
    return CompanionMobileRuntime(
        *configuracao, musica_getter=musica_getter, casa_getter=casa_getter,
        video_getter=video_getter, stop_event=stop_event, registrar_falha=registrar_falha,
    )
