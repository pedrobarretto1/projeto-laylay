"""Interpretação dos pedidos diretos sobre a página ativa."""

from __future__ import annotations

import re
import unicodedata
from typing import Any


def detectar_comando_pagina(texto: str) -> dict[str, Any] | None:
    bruto = " ".join(texto.strip().split())
    normalizado = "".join(
        ch for ch in unicodedata.normalize("NFD", bruto)
        if not unicodedata.combining(ch)
    ).lower()
    prefixo = re.match(r"(?:(?:laylay|lay)[, ]+)?(?:(?:por favor|pode|poderia)\s+)?", normalizado)
    inicio = prefixo.end() if prefixo else 0
    pedido = normalizado[inicio:].rstrip("!.? ")
    regras = (
        ("home", r"(?:volta(?:r)?|va|vai|ir|abre|abrir) (?:para |pra )?(?:a )?(?:pagina|tela) inicial (?:d[oa] (?:site|pagina|aba)|d[oe] youtube)"),
        ("back", r"(?:volta(?:r)?|va|vai) (?:para |pra )?(?:a )?pagina anterior(?: (?:do site|no navegador))?"),
        ("scroll", r"(?:(?:rola(?:r)?|desliza(?:r)?) (?:a )?(?:pagina |aba )?(?:para |pra )?|(?:sobe|desce) (?:a )?)(?P<direcao>baixo|cima|pagina|aba)"),
        ("fullscreen_exit", r"(?:sai(?:r)?|tira(?:r)? (?:o video )?) (?:da|de) tela cheia(?: (?:no|do) youtube)?"),
        ("fullscreen", r"(?:(?:coloca(?:r)?|bota(?:r)?|deixa(?:r)?|poe) (?:o )?video (?:em )?|ativa(?:r)? (?:a )?)tela cheia(?: (?:no|do) youtube)?"),
        ("search", r"(?:pesquisa(?:r)?|busca(?:r)?|procura(?:r)?) (?:por )?(?P<alvo>.+?) (?:aqui|(?:dentro )?n[ao] (?:site|pagina|aba)(?: atual)?|dentro (?:do|no) youtube)"),
        ("video_ordinal", r"(?:seleciona(?:r)?|abre|abrir|clica(?:r)? no) (?:o )?(?P<ordem>primeiro|segundo|terceiro|quarto|quinto) video(?: (?:no|do) youtube)?"),
        ("select", r"(?:(?:clica(?:r)?|toca(?:r)?) n[oa] (?:botao |link |video |item )?|(?:seleciona(?:r)?|abre|abrir) (?:o |a )?(?:video|link|item) )(?P<alvo>.+)"),
    )
    for acao, padrao in regras:
        ocorrencia = re.fullmatch(padrao, pedido)
        if not ocorrencia:
            continue
        params: dict[str, Any] = {"acao": acao}
        alvo = ocorrencia.groupdict().get("alvo")
        if alvo:
            pos, fim = ocorrencia.span("alvo")
            # Recupera texto do usuário para buscas e rótulos com acentos.
            indices = [
                i for i, ch in enumerate(bruto)
                if not unicodedata.combining(ch)
            ]
            params["alvo"] = bruto[indices[inicio + pos]:indices[inicio + fim - 1] + 1].strip("\"“”'")
            if not params["alvo"] or len(params["alvo"]) > 160:
                return None
        if acao == "scroll":
            params["direcao"] = "up" if (
                ocorrencia["direcao"] == "cima" or pedido.startswith("sobe ")
            ) else "down"
        if acao == "video_ordinal":
            params["ordem"] = ("primeiro", "segundo", "terceiro", "quarto", "quinto").index(ocorrencia["ordem"])
        if pedido.endswith(("no youtube", "do youtube", "de youtube")) and acao != "select":
            params["site"] = "youtube"
        return {"intent": "BROWSER_PAGE_ACTION", "params": params}
    return None
