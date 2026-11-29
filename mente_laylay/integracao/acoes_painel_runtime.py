"""Execução tipada de controles manuais do Terminal 3.

O painel não é uma segunda interface de linguagem natural. Cada controle
visual vira um intent canônico fechado, passa pelo executor oficial e não
chama interpretação nem autoria por LLM.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Mapping

from mente_laylay.memoria_mental.resultado_acao import (
    interpretar_tratamento_operacional,
)


_ACOES_MIDIA = {
    "media_previous": "prev",
    "media_next": "next",
    "media_replay": "replay",
    "media_repeat": "repeat_toggle",
}
ACOES_MUSICA_PAINEL = frozenset({
    *_ACOES_MIDIA,
    "media_toggle",
    "playlist_play",
    "playlist_shuffle",
    "queue_play",
    "volume_set",
    "audio_output_select",
})
ACOES_IOT_PAINEL = frozenset({"iot_status", "iot_power", "iot_brightness"})
ACOES_ESP32_PAINEL = frozenset({"iot_esp32_config", "iot_esp32_painel"})
ACOES_DIRETAS_PAINEL = frozenset({
    *ACOES_MUSICA_PAINEL,
    *ACOES_IOT_PAINEL,
    *ACOES_ESP32_PAINEL,
    "iot_forget",
    "routine_cancel",
    "iot_esp32_rede",
    "iot_esp32_usb",
    "corpo_configurar_rede",
})


def _nome_playlist(valor: Any) -> str:
    nome = re.sub(r"\s+", " ", str(valor or "").replace('"', " ")).strip()[:80]
    if not nome or re.search(r"[;&|<>]", nome):
        return ""
    return nome


def _identificador_fechado(valor: Any, *, limite: int = 64) -> str:
    identificador = str(valor or "").strip().casefold()[:limite]
    return identificador if re.fullmatch(r"[a-z0-9_]+", identificador) else ""


def comando_tipado_acao_painel(
    acao_id: str,
    payload: Mapping[str, Any] | None,
) -> tuple[dict[str, Any], str] | None:
    """Traduz somente IDs e campos fechados; texto livre nunca é interpretado."""
    acao = str(acao_id or "").strip()
    dados = dict(payload or {})
    params: dict[str, Any]
    texto: str

    if acao in _ACOES_MIDIA:
        comando = _ACOES_MIDIA[acao]
        params = {"acao": comando, "platform": "music"}
        texto = f"controle manual de mídia: {comando}"
        intent = "MEDIA_CONTROL"
    elif acao == "media_toggle":
        comando = str(dados.get("command") or "").strip().casefold()
        if comando not in {"play", "pause"}:
            return None
        params = {"acao": comando, "platform": "music"}
        texto = f"controle manual de mídia: {comando}"
        intent = "MEDIA_CONTROL"
    elif acao in {"playlist_play", "playlist_shuffle"}:
        nome = _nome_playlist(dados.get("playlist"))
        if not nome:
            return None
        params = {"nome_playlist": nome}
        if acao == "playlist_shuffle":
            params["modo"] = "shuffle"
        texto = f"toca a playlist {nome}"
        intent = "PLAYLIST_PLAY"
    elif acao == "volume_set":
        nivel = dados.get("level")
        if isinstance(nivel, bool):
            return None
        try:
            nivel_int = int(nivel)
        except (TypeError, ValueError):
            return None
        if not 0 <= nivel_int <= 100:
            return None
        params = {"acao": "set", "nivel_volume": nivel_int}
        texto = f"controle manual de volume em {nivel_int} por cento"
        intent = "VOLUME"
    elif acao == "queue_play":
        item_id = str(dados.get("item_id") or "").strip()
        origem_fila = str(
            dados.get("queue_source") or "youtube"
        ).strip().casefold()
        if origem_fila not in {"youtube", "laylay_playlist"}:
            return None
        indice = dados.get("queue_index")
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", item_id):
            return None
        if isinstance(indice, bool):
            return None
        try:
            indice = int(indice)
        except (TypeError, ValueError):
            return None
        limite = 999 if origem_fila == "laylay_playlist" else 7
        if not 0 <= indice <= limite:
            return None
        params = {
            "acao": (
                "playlist_queue_select"
                if origem_fila == "laylay_playlist" else "queue_select"
            ),
            "queue_item_id": item_id,
            "queue_index": indice,
            "platform": (
                "laylay" if origem_fila == "laylay_playlist" else "youtube"
            ),
        }
        texto = f"controle manual da fila: item {indice + 1}"
        intent = "MEDIA_CONTROL"
    elif acao == "iot_status":
        dispositivo = _identificador_fechado(dados.get("device"))
        if not dispositivo:
            return None
        params = {"alvo": dispositivo}
        texto = f"consulta manual IoT: {dispositivo}"
        intent = "IOT_STATUS"
    elif acao == "iot_power":
        dispositivo = _identificador_fechado(dados.get("device"))
        estado = str(dados.get("state") or "").strip().casefold()
        if not dispositivo or estado not in {"on", "off"}:
            return None
        comando = "ligar" if estado == "on" else "desligar"
        params = {"acao": comando, "alvo": dispositivo}
        texto = f"controle manual IoT: {comando} {dispositivo}"
        intent = "IOT_CONTROL"
    elif acao == "iot_brightness":
        dispositivo = _identificador_fechado(dados.get("device"))
        valor = dados.get("value")
        if isinstance(valor, bool):
            return None
        try:
            brilho = int(valor)
        except (TypeError, ValueError):
            return None
        if not dispositivo or not 1 <= brilho <= 100:
            return None
        params = {
            "acao": "ajustar_brilho",
            "alvo": dispositivo,
            "valor": brilho,
        }
        texto = (
            f"controle manual IoT: brilho {dispositivo} em {brilho} por cento"
        )
        intent = "IOT_CONTROL"
    elif acao == "routine_cancel":
        nome = _nome_playlist(dados.get("name"))
        if not nome:
            return None
        params = {"alvo": nome}
        texto = f"cancelamento manual de rotina: {nome}"
        intent = "CANCELAR_AGENDAMENTO"
    else:
        return None

    # O executor continua registrando evidência e confirmação. Apenas a fala
    # e qualquer chamada de LLM são suprimidas porque o próprio painel já
    # representa visualmente solicitado/executando/confirmado/falhou.
    params["_execucao_silenciosa"] = True
    params["origem"] = "terminal_panel"
    return {"intent": intent, "params": params}, texto


def executar_acao_painel_tipado(
    acao_id: str,
    payload: Mapping[str, Any] | None,
    *,
    executar_intencao: Callable[[dict[str, Any], str], Any],
    selecionar_saida_audio: Callable[[str], Any] | None = None,
    configurar_esp32: Callable[..., bool] | None = None,
    abrir_painel_esp32: Callable[[], bool] | None = None,
    abrir_configuracao_rede_esp32: Callable[[], bool] | None = None,
    abrir_configuracao_usb_esp32: Callable[[], bool] | None = None,
    abrir_configuracao_rede_corpo: Callable[[], bool] | None = None,
    esquecer_dispositivo: Callable[[str], bool] | None = None,
) -> Any:
    if acao_id == "iot_esp32_rede":
        return bool(not payload and abrir_configuracao_rede_esp32 and abrir_configuracao_rede_esp32())
    if acao_id == "iot_esp32_usb":
        return bool(not payload and abrir_configuracao_usb_esp32 and abrir_configuracao_usb_esp32())
    if acao_id == "corpo_configurar_rede":
        return bool(not payload and abrir_configuracao_rede_corpo and abrir_configuracao_rede_corpo())
    if acao_id == "iot_forget":
        dados = dict(payload or {})
        nome = _identificador_fechado(dados.get("device"))
        if not nome or dados.get("confirmed") is not True or not esquecer_dispositivo:
            return False
        if not esquecer_dispositivo(nome):
            return False
        return {"executou": True, "confirmado": True, "resumo": "Dispositivo esquecido pela Laylay"}
    if acao_id in ACOES_ESP32_PAINEL:
        dados = dict(payload or {})
        if dados.get("device") != "rele_esp32":
            return False
        if acao_id == "iot_esp32_painel":
            return bool(abrir_painel_esp32 and abrir_painel_esp32())
        campos = ("display_name", "room", "transport", "ble_name")
        if not configurar_esp32 or any(not isinstance(dados.get(campo), str) for campo in campos):
            return False
        destino = {"ip_local": dados["lan_ip"]} if "lan_ip" in dados else {}
        if not configurar_esp32(dados["device"], *(dados[campo].strip() for campo in campos), **destino):
            return {
                "executou": False, "confirmado": False,
                "resumo": "Configuração recusada. Confira os campos, o nome e a resposta do ESP32 na rede.",
            }
        return {"executou": True, "confirmado": True, "resumo": "Configuração do ESP32 salva"}
    if str(acao_id or "").strip() == "audio_output_select":
        referencia = str(dict(payload or {}).get("device_ref") or "").strip().casefold()
        if not re.fullmatch(r"[a-f0-9]{16}", referencia):
            return False
        if not callable(selecionar_saida_audio):
            return False
        return selecionar_saida_audio(referencia)
    comando = comando_tipado_acao_painel(acao_id, payload)
    if comando is None:
        return False
    resultado, texto_auditoria = comando
    retorno = executar_intencao(resultado, texto_auditoria)
    return interpretar_tratamento_operacional(
        resultado,
        retorno,
    ).sucesso_habilidade
