from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from mente_laylay.autonomia.comandos_imediatos import _candidato_prioritario_autorizado
from mente_laylay.autonomia.orquestrador_deterministico import detectar_intencao_deterministica_mente
from mente_laylay.cognicao.modalidade_turno import classificar_modalidade_turno
from mente_laylay.especialistas.capacidades import consultar_capacidade
from mente_laylay.especialistas.mapa_habilidades import MapaHabilidadesRuntime
from mente_laylay.integracao.chrome_ws_handlers import handle_command_result
from mente_laylay.integracao.chrome_ws_transport import ChromeSolicitacoesRuntime


@pytest.mark.parametrize(("texto", "params"), [
    ("volta para a tela inicial do YouTube", {"acao": "home", "site": "youtube"}),
    ("volta pra página anterior", {"acao": "back"}),
    ("deixa o vídeo em tela cheia", {"acao": "fullscreen"}),
    ("sai da tela cheia", {"acao": "fullscreen_exit"}),
    ("rola a página pra baixo", {"acao": "scroll", "direcao": "down"}),
    ("poderia rolar a página pra cima?", {"acao": "scroll", "direcao": "up"}),
    ("pesquisa música clássica dentro do YouTube",
     {"acao": "search", "alvo": "música clássica", "site": "youtube"}),
    ("seleciona o primeiro vídeo", {"acao": "video_ordinal", "ordem": 0}),
    ("clica no link Programação", {"acao": "select", "alvo": "Programação"}),
])
def test_pedido_direto_chega_ao_executor_com_autoridade_do_turno(texto, params):
    candidato = detectar_intencao_deterministica_mente(texto, {})
    assert candidato == {"intent": "BROWSER_PAGE_ACTION", "params": params}
    assert _candidato_prioritario_autorizado(candidato, classificar_modalidade_turno(texto))


@pytest.mark.parametrize("texto", [
    "não rola a página",
    "como eu faço para colocar o vídeo em tela cheia?",
    "ela disse: «clica no link Programação»",
    "se eu precisar, quero rolar a página",
])
def test_instrucao_citada_hipotese_e_negacao_nao_viram_comando_de_pagina(texto):
    candidato = detectar_intencao_deterministica_mente(texto, {}) or {}
    assert candidato.get("intent") != "BROWSER_PAGE_ACTION"


def test_catalogo_publica_o_controle_com_limites_e_conexao():
    assert consultar_capacidade("BROWSER_PAGE_ACTION")["dominio"] == "navegador"
    texto = "Você consegue rolar uma página do navegador e colocar um vídeo em tela cheia?"
    ligado = MapaHabilidadesRuntime(operacional_getter=lambda: {"navegador": {"disponivel": True}})
    desligado = MapaHabilidadesRuntime(operacional_getter=lambda: {"navegador": {"disponivel": False}})
    assert "clic" in ligado.responder_pergunta_capacidade(texto)
    assert "indisponível" in desligado.responder_pergunta_capacidade(texto)


def test_comando_e_resultado_sao_correlacionados_e_nao_fazem_broadcast(monkeypatch):
    clientes = {object(), object()}
    transporte = ChromeSolicitacoesRuntime(
        obter_loop=object, obter_extensoes=lambda: clientes, transmitir=lambda _: None,
    )
    acionado = Event()
    envios = []

    def enviar(payload, destinatario):
        envios.append((payload, destinatario))
        acionado.set()
        return True

    monkeypatch.setattr(transporte, "_enviar_no_loop", enviar)
    assert transporte.executar_acao_pagina({"acao": "home"})["status"] == "multiple_browsers"
    assert envios == []
    clientes.pop()
    with ThreadPoolExecutor() as tarefas:
        retorno = tarefas.submit(transporte.executar_acao_pagina, {"acao": "home"})
        assert acionado.wait(1)
        payload, destinatario = envios[0]
        assert destinatario in clientes
        handle_command_result(
            {"requestId": "outro", "action": "page_action", "ok": True},
            transporte.pendencias_comandos,
        )
        assert not retorno.done()
        handle_command_result(
            {"requestId": payload["requestId"], "action": "page_action", "ok": False, "status": "ambiguous"},
            transporte.pendencias_comandos,
        )
        assert retorno.result(timeout=1)["status"] == "ambiguous"
