from pathlib import Path
from threading import Event

import pytest

from mente_laylay.autonomia.apresentacao_tcc import ROTEIRO, criar_apresentacao_tcc_runtime
from mente_laylay.autonomia.executor_cooperacao import ExecutorPlanoCooperativoRuntime
from mente_laylay.autonomia.governanca_cooperacao import GovernancaPlanoCooperativoRuntime
from mente_laylay.autonomia.quadro_cooperacao import QuadroCooperacaoRuntime
from mente_laylay.cognicao.modalidade_turno import classificar_modalidade_turno
from mente_laylay.cognicao.contratos_turno import ComplementoConversacionalTurno
from mente_laylay.cognicao.guardiao_alegacoes import validar_alegacoes_da_fala
from mente_laylay.especialistas.capacidades import consultar_capacidade
from mente_laylay.personalidade.progresso_fala import ProgressoFala


BASE = "http://127.0.0.1:8878/"


class Navegador:
    def __init__(self, recusar=""):
        self.url = ""
        self.acoes = []
        self.recusar = recusar

    def conectado(self):
        return True

    def aba_ativa(self, **_):
        return {"url": self.url, "tabId": 7}

    def atuar_na_pagina(self, pedido):
        assert pedido["acao"] == "apresentacao_tcc"
        secao = pedido["secao"]
        if secao == "inicio":
            self.acoes.append(("abrir", BASE))
            self.url = BASE
            return {"ok": True, "status": "success", "tab": {"id": 7, "url": BASE}}
        assert pedido["abaId"] == 7 and pedido["urlAtual"] == self.url
        self.acoes.append(("pagina", secao))
        if secao != self.recusar and secao != "rolar":
            self.url = BASE + "?secao=" + secao
        return {"ok": secao != self.recusar, "status": "success" if secao != self.recusar else "unverified"}


def montar(navegador, anunciar, **kwargs):
    quadro = QuadroCooperacaoRuntime(modo="sombra")
    governanca = GovernancaPlanoCooperativoRuntime(quadro=quadro)
    executor = ExecutorPlanoCooperativoRuntime(quadro=quadro, governanca=governanca)
    return criar_apresentacao_tcc_runtime(
        raiz=Path.cwd(), quadro=quadro, governanca=governanca, executor=executor,
        leitura=navegador, operacoes=navegador, anunciar=anunciar,
        falar=lambda *_: None, servir=lambda: True, vigencia_getter=lambda: "turno-1",
        **kwargs,
    )


def test_ordem_propria_e_anuncio_antecede_cada_efeito():
    navegador = Navegador()
    narradas = []
    runtime = montar(navegador, lambda _plano, etapa, **_: narradas.append(
        (etapa["id"], len(navegador.acoes))
    ))
    turno = classificar_modalidade_turno("Laylay, começa a apresentação")
    assert turno["autoriza_execucao"] is True
    assert runtime.processar("Laylay, começa a apresentação", turno)
    assert runtime.aguardar(2)
    assert navegador.acoes == [("abrir", BASE)] + [
        ("pagina", s) for s in ("navegador", "rolar", "computador", "corpo", "como-funciona", "encerramento")
    ]
    assert narradas == [(s, i) for i, s in enumerate(
        ("inicio", "navegador", "rolar", "computador", "corpo", "como-funciona", "encerramento")
    )]
    assert runtime.diagnostico()["resultado"]["estado"] == "confirmado"


@pytest.mark.parametrize("texto", (
    "Laylay, começa a apresentação do TCC",
    "Lay, pare a apresentação",
    "Laylay, abra o YouTube",
    "Laylay, pausa a música",
))
def test_vocativo_inicial_nao_gera_complemento_conversacional(texto):
    turno = classificar_modalidade_turno(texto)
    assert turno["texto"] == texto
    assert turno["autoriza_execucao"] is True
    assert [s["modalidade"] for s in turno["segmentos"]] == ["comando"]
    assert ComplementoConversacionalTurno.da_prioridade(turno, texto) is None


def test_vocativo_preserva_uma_pergunta_independente_do_comando():
    texto = "Laylay, abre o navegador. Como a extensão funciona?"
    turno = classificar_modalidade_turno(texto)
    complemento = ComplementoConversacionalTurno.da_prioridade(turno, texto)
    assert complemento is not None
    assert complemento.texto.casefold() == "como a extensão funciona?"


@pytest.mark.parametrize("texto", (
    "Laylay, não começa a apresentação do TCC",
    'Laylay, "começa a apresentação do TCC"',
    "Laylay, se eu pedir, começa a apresentação do TCC",
    "Laylay, tudo bem?",
))
def test_vocativo_nao_concede_autorizacao(texto):
    turno = classificar_modalidade_turno(texto)
    assert turno["autoriza_execucao"] is False


def test_recibo_negativo_interrompe_apresentacao():
    navegador = Navegador(recusar="computador")
    runtime = montar(navegador, lambda *_a, **_k: None)
    assert runtime.processar("começa a apresentação", {"autoriza_execucao": True})
    assert runtime.aguardar(2)
    assert navegador.acoes[-1] == ("pagina", "computador")
    assert len(navegador.acoes) == 4
    assert runtime.diagnostico()["resultado"]["estado"] == "falhou"


def test_negacao_e_parada_durante_anuncio_bloqueiam_efeitos():
    navegador = Navegador()
    iniciou, liberar = Event(), Event()

    def anunciar(*_, **__):
        iniciou.set()
        liberar.wait(2)

    runtime = montar(navegador, anunciar)
    assert not runtime.processar("não começa a apresentação", {"autoriza_execucao": True})
    assert not runtime.processar("começa a apresentação", {"autoriza_execucao": False})
    assert runtime.processar("começa a apresentação", {"autoriza_execucao": True})
    try:
        assert iniciou.wait(1)
        assert runtime.processar("pare a apresentação", {"autoriza_execucao": True})
    finally:
        liberar.set()
    assert runtime.aguardar(2)
    assert not navegador.acoes
    assert runtime.diagnostico()["resultado"]["estado"] == "cancelado"


def test_abertura_acontece_durante_narracao_e_proxima_etapa_espera_a_conclusao():
    abriu = Event()
    navegador = Navegador()
    operar = navegador.atuar_na_pagina
    audio = ProgressoFala("inicio", lambda: True)
    narradas = []

    def abrir(*args, **kwargs):
        if not abriu.is_set():
            assert audio.audio_iniciado.is_set()
            assert not audio.encerrado.is_set()
            abriu.set()
        return operar(*args, **kwargs)

    navegador.atuar_na_pagina = abrir

    def anunciar(_plano, etapa, **_):
        narradas.append(etapa["id"])
        if etapa["id"] == "inicio":
            audio.iniciar_audio()
            return audio
        return None

    runtime = montar(navegador, anunciar)
    assert runtime.processar("começa a apresentação", {"autoriza_execucao": True})
    try:
        assert abriu.wait(1)
        assert narradas == ["inicio"]
    finally:
        audio.concluir()
    assert runtime.aguardar(2)
    assert narradas[-1] == "encerramento"
    assert consultar_capacidade("APRESENTACAO_TCC")["dominio"] == "cooperacao"


def test_roteiro_passa_pelo_guardiao_com_a_amostra_de_memoria():
    for etapa, texto in ROTEIRO:
        if etapa == "corpo":
            texto = ("Nesta amostra de memória RAM, o maior valor foi de 12,5 por cento, "
                     "do processo chrome.exe. " + texto)
        validacao = validar_alegacoes_da_fala(
            texto, plano={"requer_execucao": False, "comandos": [],
                          "exigir_receipt_para_estado": True}, origem="canal_voz",
        )
        assert not validacao.get("problemas"), (etapa, validacao)
