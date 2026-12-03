"""Coordena a apresentação local com os runtimes de fala e navegador."""

from dataclasses import dataclass, field
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic
from typing import Any, Callable, Mapping

from mente_laylay.autonomia.executor_cooperacao import ExecutorPlanoCooperativoRuntime
from mente_laylay.autonomia.governanca_cooperacao import GovernancaPlanoCooperativoRuntime
from mente_laylay.autonomia.quadro_cooperacao import QuadroCooperacaoRuntime
from mente_laylay.cognicao.comandos_apresentacao import detectar_comando_apresentacao
from mente_laylay.cognicao.modalidade_turno import autoriza_execucao_efetiva
from mente_laylay.integracao.pagina_apresentacao import PaginaApresentacao, URL_APRESENTACAO
from mente_laylay.percepcao.consumo_processos import observar_consumo
from mente_laylay.personalidade.progresso_fala import ProgressoFala


ESCOPO = "apresentacao_tcc_local"
ROTEIRO = (
    ("inicio", "Oi, eu sou a Laylay, assistente pessoal do Pedro. Esta apresentação mostra como trabalho no computador e como percebo o ambiente pelo meu corpo."),
    ("navegador", "Começo pelo navegador. Vou mostrar como abro páginas, encontro links e faço buscas na aba em que estou trabalhando."),
    ("rolar", "Há um exemplo mais abaixo. Vou descer a página para vocês acompanharem no projetor."),
    ("computador", "Agora, o computador. Posso encontrar arquivos, organizar janelas e consultar quanta memória os programas estão usando. Vou conferir a memória agora."),
    ("corpo", "Hora de olhar aqui para a bancada. Meu corpo tem olhos no OLED e sensores de distância e movimento. Posso reagir ao que eles medem. O Pedro pode mostrar isso aproximando um objeto."),
    ("como-funciona", "Por trás de cada demonstração tem o mesmo ciclo. Eu interpreto o pedido, escolho uma habilidade e confiro o que aconteceu antes de dizer que deu certo."),
    ("encerramento", "Obrigada por conhecerem a Laylay. Agora vocês podem escolher uma habilidade para ver ao vivo ou fazer uma pergunta sobre o projeto."),
)
FALAS = dict(ROTEIRO)


@dataclass(slots=True)
class _Sessao:
    plano: dict[str, Any]
    turno: str
    cancelada: Event = field(default_factory=Event)
    encerrada: Event = field(default_factory=Event)
    aba_id: int | None = None
    url_atual: str = ""
    progresso: ProgressoFala | None = None
    leitura_ram: str = ""


class ApresentacaoTccRuntime:
    def __init__(
        self, *, raiz: Path, quadro: QuadroCooperacaoRuntime,
        governanca: GovernancaPlanoCooperativoRuntime, executor: ExecutorPlanoCooperativoRuntime,
        leitura: Any, operacoes: Any, anunciar: Callable[..., ProgressoFala | None],
        falar: Callable[..., Any], vigencia_getter: Callable[[], str],
        servir: Callable[[], bool] | None = None, amostrar_ram: Callable[[], str] | None = None,
        log: Callable[[str], Any] = print,
    ) -> None:
        self.quadro = quadro
        self.executor = executor
        self.leitura = leitura
        self.operacoes = operacoes
        self.anunciar = anunciar
        self.falar = falar
        self.vigencia_getter = vigencia_getter
        self.amostrar_ram = amostrar_ram
        self.log = log
        self.servir = servir if servir is not None else PaginaApresentacao(
            raiz / "docs" / "apresentacao-laylay" / "index.html",
        ).preparar
        self._cadeado = Lock()
        self._sessao: _Sessao | None = None
        self._resultado: dict[str, Any] = {}
        governanca.registrar_autorizador_escopo(ESCOPO, self._autorizar_etapa)

    def _vigente(self, sessao: _Sessao) -> bool:
        return not sessao.cancelada.is_set() and self.vigencia_getter() == sessao.turno

    def _autorizar_etapa(self, plano: Mapping, etapa: Mapping) -> dict[str, Any]:
        sessao = self._sessao
        autorizada = bool(sessao and plano.get("id") == sessao.plano.get("id")
                          and plano.get("estado") == "executando"
                          and etapa.get("id") in FALAS and etapa.get("acao") == "apresentar"
                          and self._vigente(sessao))
        return {"permitido": autorizada, "motivo": "roteiro_local_autorizado" if autorizada else "sessao_expirada"}

    def processar(self, texto: str, turno: Mapping[str, Any]) -> bool:
        comando = detectar_comando_apresentacao(texto)
        if not comando or not autoriza_execucao_efetiva(turno):
            return False
        with self._cadeado:
            anterior = self._sessao
            em_curso = anterior is not None and not anterior.encerrada.is_set()
            if comando == "parar":
                if em_curso:
                    anterior.cancelada.set()
                    self.quadro.solicitar_cancelamento(anterior.plano["id"])
            elif not em_curso:
                plano = self.quadro.criar_plano(
                    objetivo="demonstrar a Laylay no TCC",
                    evento_ids=(), confianca=1.0, risco="baixo",
                    autorizacao="autonomia_previamente_concedida",
                    validade_s=180, orcamento_total_ms=170_000,
                    metadados={"fluxo": "apresentacao_tcc", "escopo_autorizacao": ESCOPO},
                    etapas=(
                        {"id": etapa, "acao": "apresentar", "intent": "APRESENTACAO_TCC",
                         "habilidade": "navegador", "orcamento_ms": 30_000}
                        for etapa, _ in ROTEIRO
                    ),
                )
                sessao = _Sessao(plano, self.vigencia_getter())
                self._sessao = sessao
                self._resultado = {}
                Thread(target=self._executar, args=(sessao,), daemon=True, name="Laylay-TCC").start()
                return True
        if comando == "iniciar":
            self.falar("A apresentação já está em andamento.")
        else:
            self.falar("Interrompi a apresentação." if em_curso else "A apresentação já está parada.")
        return True

    @staticmethod
    def _recibo(ok: bool, status: str) -> dict[str, Any]:
        return {"ok": ok, "confirmado": ok, "status": status}

    def _abrir_inicio(self, sessao: _Sessao) -> dict[str, Any]:
        if not self.leitura.conectado() or not self.servir() or not self._vigente(sessao):
            return self._recibo(False, "projetor_local_indisponivel")
        retorno = self.operacoes.atuar_na_pagina({"acao": "apresentacao_tcc", "secao": "inicio"})
        aba = retorno.get("tab") or {}
        if (retorno.get("ok") is not True or aba.get("url") != URL_APRESENTACAO
                or type(aba.get("id")) is not int):
            return self._recibo(False, str(retorno.get("status") or "aba_de_apresentacao_nao_observada"))
        sessao.aba_id = aba["id"]
        sessao.url_atual = URL_APRESENTACAO
        return self._recibo(True, "aba_de_apresentacao_confirmada")

    def _executar_etapa(self, sessao: _Sessao, etapa: Mapping[str, Any], _plano: Mapping) -> dict[str, Any]:
        chave = etapa["id"]
        if chave == "inicio":
            return self._abrir_inicio(sessao)
        if sessao.aba_id is None or not self._vigente(sessao):
            return self._recibo(False, "aba_de_apresentacao_nao_vinculada")
        resultado = self.operacoes.atuar_na_pagina({
            "acao": "apresentacao_tcc", "abaId": sessao.aba_id,
            "urlAtual": sessao.url_atual, "secao": chave,
        })
        ok = resultado.get("ok") is True and resultado.get("status") in {"success", "already_set"}
        if ok and chave != "rolar":
            sessao.url_atual = URL_APRESENTACAO + "?secao=" + chave
        if ok and chave == "computador" and self.amostrar_ram is not None and self._vigente(sessao):
            try:
                sessao.leitura_ram = self.amostrar_ram()
            except Exception:
                sessao.leitura_ram = "A consulta de memória ficou indisponível."
        return self._recibo(ok, str(resultado.get("status") or "sem_recibo_da_extensao"))

    def _esperar_fala(self, sessao: _Sessao) -> None:
        progresso = sessao.progresso
        limite = monotonic() + 25
        if progresso is None:
            return
        while self._vigente(sessao) and monotonic() < limite:
            if progresso.encerrado.wait(.15):
                return
        progresso.concluir()

    def _anunciar(self, sessao: _Sessao, plano: Mapping, etapa: Mapping) -> None:
        self._esperar_fala(sessao)
        if not self._vigente(sessao):
            return
        texto = FALAS[etapa["id"]]
        if etapa["id"] == "corpo" and sessao.leitura_ram:
            texto = f"{sessao.leitura_ram} {texto}"
        sessao.progresso = self.anunciar(
            plano, {**etapa, "descricao_progresso": texto}, vigente=lambda: self._vigente(sessao),
        )
        if sessao.progresso is not None and not sessao.progresso.audio_iniciado.is_set():
            sessao.cancelada.wait(1.25)

    def _executar(self, sessao: _Sessao) -> None:
        plano_id = sessao.plano["id"]
        try:
            self._resultado = self.executor.executar(
                plano_id, {"apresentar": lambda etapa, plano: self._executar_etapa(sessao, etapa, plano)},
                antes_da_etapa=lambda plano, etapa: self._anunciar(sessao, plano, etapa),
                etapa_vigente=lambda: self._vigente(sessao),
            )
            self._esperar_fala(sessao)
            if self._vigente(sessao) and self._resultado.get("ok") is not True:
                sessao.progresso = self.anunciar(
                    sessao.plano, {"id": "interrupcao", "descricao_progresso":
                        "A apresentação ficou interrompida. Não consegui confirmar a próxima etapa no Chrome."},
                    vigente=lambda: self._vigente(sessao),
                )
                self._esperar_fala(sessao)
        except Exception as erro:
            self._resultado = {"ok": False, "estado": "falhou", "status": "falha_isolada"}
            self.quadro.atualizar_plano(plano_id, "falhou", resultado=self._resultado)
            self.log(f"[TCC] falha inesperada | tipo={type(erro).__name__}")
        finally:
            sessao.encerrada.set()

    def aguardar(self, timeout_s: float) -> bool:
        sessao = self._sessao
        return sessao is None or sessao.encerrada.wait(timeout_s)

    def diagnostico(self) -> dict[str, Any]:
        sessao = self._sessao
        return {"plano_id": sessao.plano["id"] if sessao else "",
                "ativa": bool(sessao and not sessao.encerrada.is_set()),
                "resultado": dict(self._resultado)}


def criar_apresentacao_tcc_runtime(**kwargs: Any) -> ApresentacaoTccRuntime:
    return ApresentacaoTccRuntime(**kwargs)


def narrar_amostra_ram(psutil_mod: Any) -> str:
    leitura = observar_consumo(psutil_mod, "memoria")
    if not leitura.processos:
        return "A leitura de memória ficou indisponível agora."
    _pid, nome, porcentagem = leitura.processos[0]
    valor = f"{porcentagem:.1f}".replace(".", ",")
    return f"Nesta amostra de memória RAM, o maior valor foi de {valor} por cento, do processo {nome}."
