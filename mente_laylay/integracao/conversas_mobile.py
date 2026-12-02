"""Replicação da projeção visível de conversas para o celular pareado."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
import hashlib
import json
import time
from uuid import UUID, uuid5

import requests

from mente_laylay.integracao.chat_mobile import carregar_configuracao_worker_mobile
from mente_laylay.integracao.desktop_bridge import sanitizar_historico


def _id(value):
    try:
        return str(UUID(str(value)))
    except ValueError:
        return None


def _milissegundos(value):
    try:
        if isinstance(value, (str, int, float)):
            try:
                number = float(value)
                if 0 < number < 4_000_000_000:
                    return int(number * 1000)
            except ValueError:
                return int(datetime.fromisoformat(str(value)).timestamp() * 1000)
    except (ValueError, OverflowError, OSError):
        pass
    return 0


def mensagens_para_mobile(conversa_id, mensagens, criada_em, agora, conhecidos):
    contagem = Counter()
    for indice, mensagem in enumerate(mensagens):
        if mensagem.get("mobile_sync_id"):
            continue
        visiveis = sanitizar_historico([mensagem])
        if not visiveis:
            continue
        item = visiveis[0]
        papel, texto = item["role"], item["content"].replace("\0", "").strip()
        if not texto:
            continue
        digest = hashlib.sha256(texto.encode()).hexdigest()
        contagem[(papel, digest)] += 1
        identidade = str(uuid5(UUID(conversa_id), f"{papel}:{digest}:{contagem[(papel, digest)]}"))
        if identidade not in conhecidos:
            data = _milissegundos(item.get("timestamp")) or (agora if conhecidos else criada_em + indice)
            yield {"id": identidade, "sender": "user" if papel == "user" else "laylay",
                   "text": texto[:12000], "createdAt": min(agora, data)}


class ConversasMobileRuntime:
    def __init__(self, url, token, *, gerenciador, stop_event, registrar_falha, publicar_conversas):
        self._url = url.rstrip("/") + "/v1/worker/shared-conversations"
        self._token = token
        self._gerenciador = gerenciador
        self._parar = stop_event
        self._registrar_falha = registrar_falha
        self._publicar_conversas = publicar_conversas
        self._recebidos = {}
        self._publicados = {}
        self._titulos = {}

    def _request(self, sessao, suffix="", payload=None):
        with sessao.request("GET" if payload is None else "POST", self._url + suffix,
                            data=None if payload is None else json.dumps(payload, ensure_ascii=False).encode(),
                            headers={"Content-Type": "application/json"},
                            timeout=(4, 10), allow_redirects=False) as resposta:
            resposta.raise_for_status()
            return resposta.json()

    def sincronizar(self, sessao):
        gerenciador = self._gerenciador
        locais = {uid: item for item in gerenciador.listar(incluir_arquivadas=True)
                  if (uid := _id(item["id"]))}
        remotos = self._request(sessao)["conversations"]
        for item in remotos:
            cloud_id, title = _id(item["id"]), item["title"]
            if not cloud_id or not isinstance(title, str) or not title.strip():
                continue
            local = locais.get(cloud_id)
            local_id = local["id"] if local else cloud_id
            anterior = self._recebidos.get(cloud_id)
            versao = item["remoteSequence"], item["titleUpdatedAt"]
            if anterior == versao:
                continue
            mensagens = []
            if anterior is None or anterior[0] != versao[0]:
                for turno in self._request(sessao, "/" + cloud_id)["turns"]:
                    for papel, conteudo in (("user", turno.get("text")), ("assistant", turno.get("reply"))):
                        if isinstance(conteudo, str) and conteudo:
                            mensagens.append({
                                "role": papel, "content": conteudo,
                                "timestamp": turno["createdAt"] / 1000,
                                "mobile_sync_id": turno["requestId"] + ":" + papel,
                            })
            topo_local = _milissegundos(local["atualizada_em"]) if local else 0
            if gerenciador.sincronizar_conversa_mobile(
                local_id, title, mensagens, renomear=versao[1] > topo_local,
            ):
                self._publicar_conversas()
                if local and versao[1] > topo_local:
                    local["titulo"] = title
            self._recebidos[cloud_id] = versao

        agora = int(time.time() * 1000)
        for uid, item in locais.items():
            if self._parar.is_set():
                return
            publicados = self._publicados.setdefault(uid, set())
            titulo = " ".join(item["titulo"].split())[:60] or "Nova conversa"
            base = {"id": uid, "title": titulo, "titleUpdatedAt": min(agora, _milissegundos(item["atualizada_em"]))}
            novas = list(mensagens_para_mobile(
                uid, gerenciador.mensagens(item["id"]), _milissegundos(item["criada_em"]), agora, publicados,
            ))
            if not novas and self._titulos.get(uid) == titulo:
                continue
            # Um item por chamada quando grande e lotes limitados pelo tamanho em UTF-8.
            lote = []
            for mensagem in novas:
                if lote and (len(lote) >= 16 or len(json.dumps([*lote, mensagem], ensure_ascii=False).encode()) > 58000):
                    self._publicar_lote(sessao, base, lote, publicados)
                    lote = []
                lote.append(mensagem)
            self._publicar_lote(sessao, base, lote, publicados)
            self._titulos[uid] = titulo

    def _publicar_lote(self, sessao, base, mensagens, publicados):
        if self._request(sessao, payload={**base, "messages": mensagens}).get("saved") is not True:
            raise RuntimeError("publicação não confirmada")
        publicados.update(item["id"] for item in mensagens)

    def executar(self):
        with requests.Session() as sessao:
            sessao.trust_env = False
            sessao.headers["Authorization"] = f"Bearer {self._token}"
            while not self._parar.is_set():
                try:
                    self.sincronizar(sessao)
                except (requests.RequestException, ValueError, KeyError, TypeError, RuntimeError):
                    self._registrar_falha("conversas_mobile", "sincronizacao_indisponivel")
                self._parar.wait(8)


def criar_conversas_mobile_runtime(*, pasta_memoria, gerenciador, stop_event, registrar_falha, publicar_conversas):
    config = carregar_configuracao_worker_mobile(pasta_memoria=pasta_memoria)
    if config is None:
        return None
    return ConversasMobileRuntime(
        *config, gerenciador=gerenciador, stop_event=stop_event,
        registrar_falha=registrar_falha, publicar_conversas=publicar_conversas,
    )
