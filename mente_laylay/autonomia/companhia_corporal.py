"""Gestos da mente sob concessão efêmera: percepção nunca concede movimento."""
from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from mente_laylay.cognicao.gramatica_corpo import detectar_intencao_corpo
from mente_laylay.cognicao.modalidade_turno import autoriza_execucao_efetiva
from mente_laylay.especialistas.rosto_oled_runtime import projetar_rosto
from mente_laylay.cognicao.decisao_corporal import IntencaoCorporal, decidir_intencao_corporal, planejar_objetivo_curto
from mente_laylay.cognicao.modelo_corporal import (
    proposta_corporal_vigente, VALIDADE_OBJETIVO_CORPORAL_S, MAX_TURNOS_OBJETIVO_CORPORAL,
    PERFIL_EXPLORACAO_CHAO, PERFIS_CORPORAIS,
)
from mente_laylay.cognicao.decisao_turno import motivo_incoerencia_contratos_turno
from mente_laylay.cognicao.contratos_turno import SnapshotComandoIA
from mente_laylay.memoria_mental.decisao_observada import DecisaoObservada
from mente_laylay.memoria_mental.atividade_operacional_runtime import (
    projetar_sucesso_operacional, projetar_atividade_operacional, projetar_falha_operacional, projetar_execucao_operacional,
)

# Ritmo de iniciativa, separado de PWM, segurança e reação a fatos novos.
PAUSAS_PASSEIO_S = (45, 70, 55, 90)


@dataclass(frozen=True)
class GestoCorporal:
    """Partitura finita; duração é PWM aplicado, nunca distância observada."""
    nome: str
    antecipacao_ms: int
    movimentos: tuple[tuple[int, int, int], ...]
    pausa_ms: int = 0


# Autoria própria inspirada na composição expressiva do Cozmo: rosto, reação,
# pausa e acomodação. Sem copiar animações, ângulos ou velocidades de outro robô.
# PWM100 preservado; comandos individuais respeitam os 500 ms do firmware.
# A concessão pertence à sessão, sem expirar por contagem ou tempo de conversa.
INTERVALO_GESTOS_S = 2
DURACAO_MOTOR_GESTO_MS = 1500
DURACAO_PLANEJADA_GESTO_MS = 2400
GESTOS = {
    1: GestoCorporal("alegria_balanco", 100, ((100, 100, 220), (-100, -100, 220)), 100),
    2: GestoCorporal("tristeza_recolhimento", 300, ((-100, -100, 180),)),
    3: GestoCorporal("braveza_negacao", 70,
                    ((100, -100, 180), (-100, 100, 220), (100, -100, 140), (-100, 100, 100)), 60),
    4: GestoCorporal("irritacao_desviar", 180, ((-100, 100, 220), (100, -100, 100)), 200),
    5: GestoCorporal("surpresa_recuo", 0, ((-100, -100, 150),)),
    6: GestoCorporal("vergonha_hesitacao", 220, ((-100, 100, 130), (100, -100, 90)), 250),
    7: GestoCorporal("deboche_olhar_lateral", 120, ((100, -100, 300), (-100, 100, 140)), 160),
}
COMEMORACOES = (
    # Tempos práticos das rotinas comemorar/wiggle de control_display; PWM100.
    GestoCorporal("comemoracao_balanco", 120, ((-100, 100, 240), (100, -100, 480), (-100, 100, 240)), 80),
    GestoCorporal("comemoracao_dancinha", 100,
                  ((-100, 100, 170), (100, -100, 330), (-100, 100, 330), (100, -100, 170)), 100),
    GestoCorporal("comemoracao_giro", 100, ((100, -100, 400),) * 3),
)
PASSEIOS = (
    GestoCorporal("passeio_avanco", 80, ((100, 100, 300), (-100, 100, 180)), 120),
    GestoCorporal("passeio_recuo", 80, ((-100, -100, 220), (100, -100, 180)), 120),
    GestoCorporal("passeio_curva", 80, ((100, 100, 250), (100, -100, 220)), 120),
    GestoCorporal("passeio_olhar", 80, ((-100, 100, 220), (100, -100, 120)), 120),
)
PASSEIOS_EXPLORACAO = (
    GestoCorporal("passeio_avanco", 100, ((190, 190, 3400),), 100),
    GestoCorporal("passeio_curva_direita", 100, ((245, 175, 3200),), 100),
    GestoCorporal("passeio_avanco_rapido", 100, ((235, 235, 3200),), 100),
    GestoCorporal("passeio_curva_esquerda", 100, ((175, 245, 3200),), 100),
)
ESPACO_PASSEIO_LONGO_MM = 220
SONDAGENS_EXPLORACAO = (
    GestoCorporal("passeio_sondagem", 100, ((170, -170, 500),)),
    GestoCorporal("passeio_sondagem", 100, ((-170, 170, 500),)),
)
PAUSAS_EXPLORACAO_CHAO_S = (3, 3, 4, 3)
DURACAO_MAXIMA_PASSEIO_EXPLORACAO_MS = max(p.movimentos[0][2] for p in PASSEIOS_EXPLORACAO)


def selecionar_gesto(emocao: int, nivel: int, *, espelhar: bool = False) -> GestoCorporal | None:
    """Intensidade altera o tempo, preservando o piso PWM e o orçamento total."""
    base = GESTOS.get(emocao)
    if base is None:
        return None
    delta = (max(1, min(3, nivel)) - 2) * 30
    teto = min(500, DURACAO_MOTOR_GESTO_MS // len(base.movimentos))
    movimentos = tuple((d if espelhar else e, e if espelhar else d, max(50, min(teto, ms + delta)))
                       for e, d, ms in base.movimentos)
    return GestoCorporal(base.nome, base.antecipacao_ms, movimentos, base.pausa_ms)


class CompanhiaCorporalRuntime:
    def __init__(self, *, corpo: Any, estado: Any,
                 companhia_bancada_ao_iniciar: bool = False,
                 passeio_bancada_ao_iniciar: bool = False,
                 perfil_corporal: str = "bancada",
                 prioridade_interacao_getter: Callable[[], bool] | None = None,
                 monotonic: Callable[[], float] = time.monotonic) -> None:
        self.corpo, self.estado, self.monotonic = corpo, estado, monotonic
        if perfil_corporal not in PERFIS_CORPORAIS:
            raise ValueError("perfil_corporal_invalido")
        self.perfil_corporal = perfil_corporal
        self.prioridade_interacao_getter = prioridade_interacao_getter or (lambda: False)
        self._variantes: dict[str, int] = {}
        self._intencao: dict[str, Any] = {}
        self._falha_observada = 0
        self._lock = threading.RLock()
        self._execucao_corporal = threading.Lock()
        self._ordens_manuais = 0
        self._revogada = threading.Event()
        self._revogada.set()
        self._concessao: dict[str, Any] | None = None
        self._automatica_ao_iniciar = companhia_bancada_ao_iniciar is True
        self._passeio_ao_iniciar = self._automatica_ao_iniciar and passeio_bancada_ao_iniciar is True
        self._ativacao_pendente = self._automatica_ao_iniciar
        self._retomada_pendente: dict[str, Any] | None = None
        self._reconexao_estavel: tuple[str, float] | None = None
        self._falhas_tecnicas_consecutivas = 0
        self._motivo = "aguardando_ativacao_explicita"
        self._observado = (0, 1, 0)
        self._alternar = False
        self._sucesso_observado = 0
        self._comemoracoes = 0
        self._passeios = 0
        self.coordenador: Any = None
        self._publicar()

    def _retrato(self) -> tuple[int, int, int]:
        if self.estado is None:
            return (0, 1, 0)
        estado = self.estado.retrato_dominio("conversacional")
        olhos = projetar_rosto(estado)
        # Gesto lê a causa na mente; não depende de enviar voz ao OLED.
        return olhos[0], olhos[1], int(estado.get("is_speaking") is True)

    def _olhos_confirmados(self, diagnostico: Mapping[str, Any]) -> bool:
        retrato = self._retrato()
        return tuple(diagnostico.get("confirmado") or ()) == (retrato[0], retrato[1], 0)

    def _atividade(self) -> dict[str, Any]:
        return self.estado.obter_copia("mental", "atividade_operacional", {}) if self.estado is not None else {}

    def _sucesso(self) -> tuple[int, float] | None:
        return projetar_sucesso_operacional(self._atividade(), agora=self.monotonic())

    def revogar(self, motivo: str) -> None:
        # Publicado antes de aguardar o transporte: STOP pode interromper MACK.
        self._revogada.set()
        with self._lock:
            self._concessao = None
            self._ativacao_pendente = False
            self._retomada_pendente = None
            self._reconexao_estavel = None
            self._motivo = motivo
            if self._intencao:
                self._intencao.update(estado="interrompida", fase="interrompida", motivo_termino=motivo,
                                      objetivo_encerrado=True)
        self._publicar()

    def _publicar(self) -> None:
        if self.estado is not None:
            self.estado.atualizar_campos("mental", companhia_corporal=self.diagnostico())
            self.estado.atualizar_campos("mental", intencao_corporal={
                **self._intencao, "origem": "owner_companhia_corporal",
                "perfil": self.perfil_corporal, "autoriza_execucao": False,
                "prova_deslocamento": False,
            })
        self.corpo.observar_dev()

    def _suspender_conexao(self, motivo: str, *, falha_tecnica: bool = False) -> bool:
        """Pedido sobrevive à falha; a concessão elétrica antiga termina.

        Suspender não é repetir nem conceder: a retomada identifica o mesmo
        corpo, revalida prontidão e, nas falhas de gesto, exige STOP confirmado.
        """
        saude = (self.corpo.transporte.diagnostico().get("saude") or {}) if falha_tecnica else {}
        with self._lock:
            c=self._concessao
            if not c or self._revogada.is_set() or not c.get("dispositivo"):
                return False
            self._retomada_pendente={k:c[k] for k in ("id","dispositivo","passeio","origem")}
            if falha_tecnica:
                self._falhas_tecnicas_consecutivas = min(8, self._falhas_tecnicas_consecutivas + 1)
                pausa = (2, 5, 15, 30)[min(3, self._falhas_tecnicas_consecutivas - 1)]
                self._retomada_pendente.update(motivo_suspensao=motivo,
                    retomar_apos=self.monotonic()+pausa, exigir_parada=True,
                    saude_consulta_id=saude.get("consulta_id", 0))
            self._revogada.set()
            self._concessao=None
            self._reconexao_estavel=None
            self._motivo=motivo
            if self._intencao:
                self._intencao.update(estado="interrompida",fase="interrompida",
                    motivo_termino=motivo,objetivo_encerrado=True)
        self._publicar()
        return True

    @staticmethod
    def _canal_permitido(diag: Mapping[str, Any]) -> bool:
        """USB ou rádio autenticado pelo owner; descoberta não concede movimento."""
        if diag.get("transporte") == "simulado":
            return diag.get("modo_conexao") == "bancada_virtual" and diag.get("canal_autenticado") is True
        return diag.get("transporte") == "serial" or (
            diag.get("transporte") in {"tcp", "ble"} and diag.get("canal_autenticado") is True
        )

    def _recuperar_conexao(self, diag: Mapping[str, Any]) -> dict[str, Any]:
        with self._lock:
            pedido=dict(self._retomada_pendente or {})
        if not pedido:
            return {"ok":False,"motivo":"retomada_revogada"}
        saude=diag.get("saude") or {}
        sensores=diag.get("sensores") or {}
        if (not self._canal_permitido(diag) or diag.get("aplicacao_confirmada") is not True
            or not saude.get("recente") or not saude.get("suportado")):
            self._reconexao_estavel=None
            return {"ok":False,"motivo":"aguardando_reconexao_identificada"}
        if saude.get("dispositivo")!=pedido.get("dispositivo"):
            self.revogar("corpo_diferente_na_reconexao")
            return {"ok":False,"motivo":"corpo_diferente_na_reconexao"}
        if (diag.get("imu") or {}).get("bloqueio_manuseio") is True:
            self._reconexao_estavel=None
            return {"ok":False,"motivo":"manuseio_ou_calibracao_na_recuperacao"}
        motor=diag.get("motor") or {}
        if motor.get("disponivel") is not True or motor.get("em_andamento"):
            self._reconexao_estavel=None
            return {"ok":False,"motivo":"aguardando_motor_parado_na_recuperacao"}
        if self.monotonic() < pedido.get("retomar_apos", 0):
            return {"ok":False,"motivo":"pausa_apos_falha_tecnica"}
        if (pedido.get("exigir_parada")
                and saude.get("consulta_id", 0) <= pedido.get("saude_consulta_id", 0)):
            return {"ok":False,"motivo":"aguardando_nova_saude_apos_falha"}
        if sensores.get("suportado") and (not sensores.get("recente") or
            any((sensores.get("leituras") or {}).get(n,{}).get("estado") not in
                ({"VALIDA","INVALIDA","DESATIVADA"} if n=="borda" else {"VALIDA","INVALIDA"})
                for n in ("frente","borda"))):
            return {"ok":False,"motivo":"aguardando_sensores_na_reconexao"}
        sessao=str(diag.get("sessao") or "")
        with self._lock:
            estavel=self._reconexao_estavel
            if not estavel or estavel[0]!=sessao:
                self._reconexao_estavel=(sessao,self.monotonic())
                return {"ok":False,"motivo":"confirmando_estabilidade_corporal"}
        if self.monotonic()-estavel[1]<1:
            return {"ok":False,"motivo":"confirmando_estabilidade_corporal"}
        if pedido.get("exigir_parada"):
            try:
                parada = self.corpo.transporte.parar_corpo()
            except Exception:
                parada = {}
            if parada.get("ok") is not True or parada.get("parada_confirmada") is not True:
                with self._lock:
                    if self._retomada_pendente == pedido:
                        self._retomada_pendente["retomar_apos"] = self.monotonic()+2
                        self._reconexao_estavel = None
                        self._motivo = "parada_nao_confirmada_na_recuperacao"
                self._publicar()
                return {"ok":False,"motivo":"parada_nao_confirmada_na_recuperacao"}
        return self._ativar_sessao(passeio=pedido["passeio"],retomada=pedido)

    def diagnostico(self) -> dict[str, Any]:
        with self._lock:
            concessao = dict(self._concessao or {})
            ativa = bool(concessao and not self._revogada.is_set())
            return {"ativa": ativa, "motivo": self._motivo, "transporte_exigido": "serial_ou_radio_autenticado",
                    "recuperacao_pendente": bool(self._retomada_pendente),
                    "motivo_suspensao": (self._retomada_pendente or {}).get("motivo_suspensao", ""),
                    "falhas_tecnicas_consecutivas": self._falhas_tecnicas_consecutivas,
                    "retomada_em_s": max(0.0, (self._retomada_pendente or {}).get("retomar_apos", 0) - self.monotonic()),
                    "ttl_maximo_s": None, "gestos_maximos": None, "gestos_emitidos": concessao.get("gestos", 0),
                    "intervalo_minimo_s": INTERVALO_GESTOS_S,
                    "pwm_gestos": (245 if self.perfil_corporal == PERFIL_EXPLORACAO_CHAO else
                                   230 if self.perfil_corporal == "rodas_suspensas" else 100),
                    "duracao_maxima_gesto_ms": (DURACAO_MAXIMA_PASSEIO_EXPLORACAO_MS if self.perfil_corporal == PERFIL_EXPLORACAO_CHAO else
                                                 5000 if self.perfil_corporal == "rodas_suspensas" else DURACAO_MOTOR_GESTO_MS),
                    "duracao_planejada_maxima_coreografia_ms": (
                        DURACAO_MAXIMA_PASSEIO_EXPLORACAO_MS if self.perfil_corporal == PERFIL_EXPLORACAO_CHAO else
                        16000 if self.perfil_corporal == "rodas_suspensas" else DURACAO_PLANEJADA_GESTO_MS),
                    "movimentos_maximos_por_gesto": 4,
                    "perfil_expressivo": "presenca_coordenada_v2" if self.perfil_corporal == "rodas_suspensas" else "ritmo_emocional_v2",
                    "perfil_corporal": self.perfil_corporal,
                    "intencao": dict(self._intencao),
                    "continuidade_intencao": True,
                    "objetivos_entre_turnos": True, "planejamento_por_historico": True,
                    "objetivos_curtos": True, "quietude_como_objetivo": True,
                    "validade_objetivo_s": VALIDADE_OBJETIVO_CORPORAL_S,
                    "turnos_objetivo_maximo": MAX_TURNOS_OBJETIVO_CORPORAL,
                    "passeio_ativado": ativa and concessao.get("passeio") is True,
                    "comemoracoes_emitidas": self._comemoracoes, "passeios_emitidos": self._passeios,
                    "giro_360_calibrado": False,
                    "restantes_s": None, "vigencia": "sessao_corporal_atual_ate_revogacao",
                    "origem": concessao.get("origem", "concessao_explicita_de_sessao"),
                    "ativacao_automatica_ao_iniciar": self._automatica_ao_iniciar,
                    "passeio_automatico_ao_iniciar": self._passeio_ao_iniciar,
                    "autoriza_execucao": False,
                    "persistente": False}

    def autorizar_busca_obstaculos(self, sessao: str) -> bool:
        """Decisão do owner da concessão, sem transformar diagnóstico em permissão."""
        with self._lock:
            c = dict(self._concessao or {})
            vigente = bool(c and sessao and c.get("sessao")==sessao and not self._revogada.is_set())
        if vigente and self.perfil_corporal == PERFIL_EXPLORACAO_CHAO:
            vigente = bool(c.get("passeio") and self._leituras_para_explorar(self.corpo.transporte.diagnostico()))
        return bool(vigente and not self._atencao_prioritaria()
                    and not projetar_execucao_operacional(self._atividade()))

    def executar_movimento_manual(self, executar: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        # O gesto em curso perde a vez. A autorização da companhia e a vigia
        # continuam pertencendo à mesma sessão.
        with self._lock:
            self._ordens_manuais += 1
        try:
            with self._execucao_corporal:
                return executar()
        finally:
            with self._lock:
                self._ordens_manuais -= 1

    def configurar(self, acao: str, autorizacao: Mapping[str, Any]) -> dict[str, Any]:
        pedido = detectar_intencao_corpo(str(autorizacao.get("texto") or ""))
        if (not autoriza_execucao_efetiva(autorizacao) or not pedido
            or pedido["intent"] != "CORPO_COMPANHIA" or pedido["params"]["acao"] != acao):
            return {"ok": False, "motivo": "concessao_sem_pedido_atual"}
        if acao == "desativar":
            self.revogar("desativada_pelo_usuario")
            retorno = self.corpo.transporte.parar_corpo()
            return {**retorno, "ok": retorno.get("ok") is True and retorno.get("parada_confirmada") is True}
        return self._ativar_sessao(passeio=pedido["params"].get("passeio") is True)

    def _ativar_sessao(self, *, passeio: bool = False, automatica: bool = False,
                      retomada: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Mesmo owner de sessão para pedido atual ou preferência explícita."""
        diag = self.corpo.transporte.diagnostico()
        if (not self._canal_permitido(diag) or not diag.get("sessao")
            or diag.get("aplicacao_confirmada") is not True
            or (diag.get("motor") or {}).get("disponivel") is not True
            or (diag.get("motor") or {}).get("em_andamento")
            or self.coordenador is None):
            return {"ok": False, "motivo": "companhia_requer_sessao_corporal_pronta"}
        if self.perfil_corporal == "rodas_suspensas" and (diag.get("motor") or {}).get("duracao_maxima_ms", 500) < 5000:
            self._motivo = "rodas_suspensas_requer_firmware_longo"
            self._publicar()
            return {"ok": False, "motivo": self._motivo}
        if self.perfil_corporal == PERFIL_EXPLORACAO_CHAO and (
                (diag.get("motor") or {}).get("duracao_maxima_ms", 500) < DURACAO_MAXIMA_PASSEIO_EXPLORACAO_MS
                or (diag.get("sensores") or {}).get("alerta_suportado") is not True
                or (diag.get("imu") or {}).get("suportado") is not True):
            return {"ok": False, "motivo": "exploracao_chao_requer_firmware_com_protecao_e_imu"}
        retrato = self._retrato()
        with self._lock:
            # STOP pode chegar enquanto a consulta de transporte está em andamento.
            if automatica and not self._ativacao_pendente:
                return {"ok": False, "motivo": "ativacao_automatica_revogada"}
            saude=diag.get("saude") or {}
            if retomada is not None and (self._retomada_pendente!=retomada
                or not saude.get("recente") or saude.get("dispositivo")!=retomada.get("dispositivo")):
                return {"ok":False,"motivo":"retomada_revogada_ou_sem_identidade"}
            self._concessao = {"id": secrets.token_hex(8), "sessao": diag["sessao"],
                              "origem": retomada["origem"] if retomada else "configuracao_explicita_de_bancada" if automatica else "concessao_explicita_de_sessao",
                              "dispositivo":saude.get("dispositivo","") if saude.get("recente") else "",
                              "gestos": 0, "ultimo_gesto": self.monotonic() - INTERVALO_GESTOS_S,
                              "passeio": passeio,
                              "perfil": self.perfil_corporal,
                              "ultimo_fim_gesto": self.monotonic(),
                              "proximo_passeio": self.monotonic() + 8}
            if retomada is None:
                self._falhas_tecnicas_consecutivas = 0
            self._ativacao_pendente = False
            self._retomada_pendente=None
            self._reconexao_estavel=None
            self._observado = retrato  # Não reproduz a emoção anterior à concessão.
            self._sucesso_observado = (self._sucesso() or (0, 0))[0]
            self._falha_observada = (projetar_falha_operacional(self._atividade(), agora=self.monotonic()) or (0, 0))[0]
            self._motivo = "concessao_corporal_renovada_apos_reconexao" if retomada else "concessao_corporal_vigente"
            self._revogada.clear()
        self._publicar()
        return {"ok": True, "modo_ativado": True, "passeio_ativado": passeio,
                "evidencia": "concessao_temporaria_no_owner_corporal"}

    def autorizar_escopo(self, plano: Mapping[str, Any], etapa: Mapping[str, Any]) -> dict[str, Any]:
        meta = plano.get("metadados") or {}
        if (meta.get("fluxo") != "companhia_corporal"
            or etapa.get("intent") not in {"ROSTO_VERIFICAR", "CORPO_GESTO"}):
            return {"permitido": False, "motivo": "operacao_fora_do_escopo"}
        return {"permitido": self._vigente(meta), "motivo": "concessao_corporal_revalidada"}

    def _vigente(self, meta: Mapping[str, Any]) -> bool:
        diag = self.corpo.transporte.diagnostico()
        with self._lock:
            c = self._concessao
            agora = self.monotonic()
            return bool(c and not self._ordens_manuais and not self._revogada.is_set() and c["id"] == meta.get("concessao_id")
                        and (not meta.get("objetivo_curto_id") or (
                            meta["objetivo_curto_id"] == self._intencao.get("id")
                            and agora <= meta.get("objetivo_curto_ate", -1)))
                        and c["sessao"] == diag.get("sessao")
                        and 0 <= agora - float(meta.get("proposto_em", -100)) <= (20 if c.get("perfil") == "rodas_suspensas" else 5)
                        and meta.get("perfil", "bancada") == c.get("perfil", "bancada")
                        and self._canal_permitido(diag) and diag.get("aplicacao_confirmada") is True
                        and (diag.get("motor") or {}).get("disponivel") is True)

    def _aguardar_gesto(self, ms: int, validar: Callable[[], bool]) -> bool:
        # Nenhum lock de transporte durante a pausa; revogação acorda de imediato.
        return validar() and not self._revogada.wait(ms / 1000) and validar()

    def _conversa(self) -> dict[str, Any]:
        return self.estado.retrato_dominio("conversacional") if self.estado is not None else {}

    def _atencao_prioritaria(self) -> bool:
        try:
            return self.prioridade_interacao_getter() is True and self._conversa().get("audio_playing") is not True
        except Exception:
            return True  # Falha de leitura não concede iniciativa.

    def _assinatura_contexto(self) -> tuple[Any, ...]:
        a = self._atividade()
        plano = self._plano_pc()
        d = decidir_intencao_corporal(self._conversa(), a, permitir_passeio=True,
            agora=self.monotonic(), plano=plano, interacao_prioritaria=self._atencao_prioritaria())
        return self._retrato(), d.nome, a.get("falha_id", 0), a.get("sucesso_id", 0), plano.get("id", ""), (plano.get("intencao_corporal") or {}).get("id", "")

    def _plano_pc(self) -> dict[str, Any]:
        return self.estado.obter_copia("mental", "plano_turno_atual", {}) if self.estado is not None else {}

    def _proposta_mente(self, concessao: Mapping[str, Any]) -> dict[str, Any]:
        mental = self.estado.retrato_dominio("mental") if self.estado is not None else {}
        plano = mental.get("plano_turno_atual") or {}
        if motivo_incoerencia_contratos_turno(mental.get("turno_atual"), plano, mental.get("retrato_turno_atual")):
            return {}
        return proposta_corporal_vigente(plano, concessao, agora=self.monotonic())

    def _reservar_proposta(self, proposta: Mapping[str, Any], concessao: Mapping[str, Any]) -> bool:
        reservada = False
        def reservar(mental):
            nonlocal reservada
            plano = dict(mental.get("plano_turno_atual") or {})
            p = proposta_corporal_vigente(plano, concessao, agora=self.monotonic())
            if (p.get("id") != proposta.get("id") or p.get("estado") != "proposta"
                    or motivo_incoerencia_contratos_turno(mental.get("turno_atual"), plano, mental.get("retrato_turno_atual"))):
                return mental
            reservada = True
            return {**mental, "plano_turno_atual": {**plano, "intencao_corporal": {**p, "estado": "executando"}}}
        self.estado.atualizar("mental", reservar)
        return reservada

    def _devolver_experiencia(self, proposta: Mapping[str, Any], retorno: Mapping[str, Any], receipts: list[dict[str, Any]], *, ocorrencia: Mapping[str, Any] | None = None) -> None:
        ocorrencia = ocorrencia or self.corpo.experiencias.iniciar(nome=proposta["nome"], origem_intencao="llm_principal",
            perfil=self.perfil_corporal, turno_id=proposta["turno_id"], intencao_id=proposta["id"])
        experiencia = self.corpo.registrar_experiencia(ocorrencia, retorno, receipts)
        if not experiencia:
            return
        confirmado = experiencia["confirmado"]
        def concluir(mental):
            plano = dict(mental.get("plano_turno_atual") or {})
            p = dict(plano.get("intencao_corporal") or {})
            vigente = (str(plano.get("id")) == proposta["plano_id"] and p.get("id") == proposta["id"]
                and not motivo_incoerencia_contratos_turno(mental.get("turno_atual"), plano, mental.get("retrato_turno_atual")))
            # Experiência tem um writer; esta transação só conclui a proposta.
            novo = {**mental}
            if vigente:
                novo["plano_turno_atual"] = {**plano, "intencao_corporal": {**p,
                    "estado": "concluida" if confirmado else "interrompida", "resultado": experiencia}}
            return novo
        self.estado.atualizar("mental", concluir)

    def _registrar_intencao(self, decisao: Any) -> None:
        agora = self.monotonic()
        plano = self._plano_pc()
        turno = self.estado.obter_copia("mental", "turno_atual", {}) if self.estado is not None else {}
        c = self._concessao or {}
        contexto = (c.get("id", ""), c.get("sessao", ""), str(turno.get("id") or ""), str(plano.get("id") or ""))
        # Identidade do objetivo acompanha a ocorrência, nunca um timeout visual.
        # Este retrato não concede autoridade: proposta/etapas mantêm seus prazos.
        mesmo_objetivo = tuple(self._intencao.get("contexto", ())) == contexto
        p = self._proposta_mente(c) if decisao.proposta_id else {}
        referencia = self._intencao.get("referencia_objetivo") or {}
        anterior = referencia if p.get("objetivo_id") == referencia.get("objetivo_id") else self._intencao
        contexto_anterior = tuple(anterior.get("contexto", ()))
        continuando = bool(p.get("id") == decisao.proposta_id and p.get("objetivo_id")
            and p["objetivo_id"] == anterior.get("objetivo_id")
            and contexto_anterior[:2] == contexto[:2]
            and not anterior.get("objetivo_encerrado")
            and agora <= anterior.get("objetivo_ate_monotonic", 0)
            and anterior.get("turnos_objetivo", MAX_TURNOS_OBJETIVO_CORPORAL) < MAX_TURNOS_OBJETIVO_CORPORAL)
        preservar = mesmo_objetivo or continuando
        base_objetivo = anterior if continuando else self._intencao
        objetivo = base_objetivo.get("objetivo_id") if preservar else secrets.token_hex(6)
        origem_objetivo = base_objetivo.get("objetivo_turno_origem") if preservar else contexto[2]
        tema_objetivo = base_objetivo.get("objetivo_contexto", "") if preservar else str(plano.get("texto_usuario") or turno.get("texto") or "")[:160]
        prazo_objetivo = base_objetivo.get("objetivo_ate_monotonic") if preservar else agora + VALIDADE_OBJETIVO_CORPORAL_S
        turnos_objetivo = base_objetivo.get("turnos_objetivo", 1) + int(continuando and contexto_anterior != contexto) if preservar else 1
        # Uma referência anterior fica observável enquanto se espera a autoria.
        # Não é herança de ação nem classificação privada de mudança de assunto.
        if not mesmo_objetivo and decisao.nome == "atenta" and not decisao.proposta_id:
            candidata = referencia or self._intencao
            if (tuple(candidata.get("contexto", ()))[:2] == contexto[:2]
                    and not candidata.get("objetivo_encerrado")
                    and agora <= candidata.get("objetivo_ate_monotonic", 0)):
                campos = ("objetivo_id", "objetivo_turno_origem", "objetivo_ate_monotonic", "turnos_objetivo", "contexto", "nome", "motivo", "objetivo_contexto")
                referencia = {k: candidata[k] for k in campos if k in candidata}
        evento = self._conversa().get("episodio_emocional") or {}
        causa = (self._sucesso() if decisao.nome == "comemorar" else
                 projetar_falha_operacional(self._atividade(), agora=agora) if decisao.nome == "reagir_falha" else
                 (evento.get("id"), evento.get("ts"), evento.get("evidencia_ref")) if decisao.nome == "expressar" else None)
        chave = (decisao.nome, decisao.emocao, decisao.nivel, decisao.motivo, decisao.proposta_id, causa)
        with self._lock:
            prazo_curto = self._intencao.get("objetivo_curto", {}).get("ate_monotonic", 0)
            reavaliar_curto = agora >= prazo_curto and self._intencao.get("estado") != "executando"
            if not mesmo_objetivo or tuple(self._intencao.get("chave", ())) != chave or reavaliar_curto:
                self._intencao = {"id": secrets.token_hex(6), "objetivo_id": objetivo,
                    "contexto": contexto, "turno_id": contexto[2], "plano_id": contexto[3],
                    "sessao": contexto[1], "nome": decisao.nome, "emocao": decisao.emocao,
                    "objetivo_turno_origem": origem_objetivo, "objetivo_ate_monotonic": prazo_objetivo,
                    "objetivo_contexto": tema_objetivo,
                    "turnos_objetivo": turnos_objetivo,
                    "objetivo_encerrado": bool((preservar and base_objetivo.get("objetivo_encerrado"))
                        or (decisao.proposta_id and decisao.nome == "descansar")),
                    "referencia_objetivo": referencia if decisao.nome == "atenta" and not decisao.proposta_id else {},
                    "nivel": decisao.nivel, "desde_monotonic": agora, "chave": chave,
                    "estado": "proposta", "fase": "aguardando" if not decisao.permite_movimento else "pronta"}
                self._intencao["objetivo_curto"] = planejar_objetivo_curto(decisao, agora=agora)
            self._intencao.update(motivo=decisao.motivo, prioridade=decisao.prioridade,
                                 candidata_a_movimento=decisao.permite_movimento)
            if decisao.pontuacoes:
                self._intencao["pontuacoes"] = dict(decisao.pontuacoes)
                if self._intencao.get("momento_ate_monotonic", 0) <= agora:
                    self._intencao["momento_ate_monotonic"] = agora + decisao.duracao_momento_s
        self._publicar()

    @staticmethod
    def _bloqueio_leituras_exploracao(diagnostico: Mapping[str, Any], *, para_iniciar: bool = False,
                                     passeio_longo: bool = False) -> str:
        sensores = diagnostico.get("sensores") or {}
        frente = (sensores.get("leituras") or {}).get("frente") or {}
        protecao = sensores.get("protecao") or {}
        imu = diagnostico.get("imu") or {}
        mm, idade = frente.get("mm"), frente.get("idade_ms")
        if (sensores.get("recente") is not True or protecao.get("recente") is not True
                or frente.get("estado") != "VALIDA" or type(mm) is not int or mm <= 0
                or type(idade) is not int or not 0 <= idade <= 300):
            return "aguardando_leitura_frontal"
        if (imu.get("recente") is not True or imu.get("manuseio") != "ESTAVEL"
                or imu.get("bloqueio_manuseio") is not False
                or (para_iniciar and imu.get("fase_manuseio", "TRANQUILA") != "TRANQUILA")):
            return "aguardando_estabilidade_da_imu"
        if para_iniciar:
            if protecao.get("risco") != "NENHUM" or protecao.get("fase") not in {"PRONTA", "CONCLUIDA"}:
                return "aguardando_superficie_segura"
            limite_obstaculo = protecao.get("limite_obstaculo_mm")
            if type(limite_obstaculo) is not int or limite_obstaculo <= 0 or mm <= limite_obstaculo:
                return "aguardando_superficie_segura"
            if passeio_longo and mm < ESPACO_PASSEIO_LONGO_MM:
                return "espaco_frontal_insuficiente"
        return ""

    def _leituras_para_explorar(self, diagnostico: Mapping[str, Any], *, para_iniciar: bool = False) -> bool:
        return not self._bloqueio_leituras_exploracao(diagnostico, para_iniciar=para_iniciar)

    def _planejar_passeio_chao(self, diagnostico: Mapping[str, Any]) -> tuple[GestoCorporal | None, str]:
        bloqueio = self._bloqueio_leituras_exploracao(diagnostico, para_iniciar=True)
        if bloqueio:
            return None, bloqueio
        frente = diagnostico["sensores"]["leituras"]["frente"]["mm"]
        variantes = SONDAGENS_EXPLORACAO if frente < ESPACO_PASSEIO_LONGO_MM else PASSEIOS_EXPLORACAO
        return variantes[self._passeios % len(variantes)], ""

    def _ritmo_corporal(self, concessao: Mapping[str, Any], diagnostico: Mapping[str, Any], *,
                       passeio_chao: GestoCorporal | None, bloqueio_passeio: str) -> dict[str, Any]:
        ritmo = self.corpo.experiencias.ritmo_recente(sessao=diagnostico["sessao"], perfil=self.perfil_corporal)
        agora = self.monotonic()
        turno = self.estado.obter_copia("mental", "turno_atual", {}) if self.estado is not None else {}
        contexto = (concessao["id"], diagnostico["sessao"], str(turno.get("id") or ""), str(self._plano_pc().get("id") or ""))
        ritmo.update(tempo_sem_gesto_s=max(0, agora - concessao.get("ultimo_fim_gesto", agora)),
                     primeira_iniciativa=concessao.get("gestos", 0) == 0)
        if self.perfil_corporal == PERFIL_EXPLORACAO_CHAO:
            ritmo.update(exploracao_chao=True,
                         duracao_proximo_passeio_ms=passeio_chao.movimentos[0][2] if passeio_chao else 0,
                         espaco_para_explorar=passeio_chao is not None, bloqueio_exploracao=bloqueio_passeio)
        if self._intencao.get("pontuacoes") and tuple(self._intencao.get("contexto", ())) == contexto:
            ritmo.update(momento_nome=self._intencao.get("nome"),
                         momento_ate=self._intencao.get("momento_ate_monotonic", 0))
        return ritmo

    def _fase_intencao(self, identidade: str, fase: str, *, estado: str | None = None,
                       resultado: Mapping[str, Any] | None = None) -> None:
        """Um resultado atrasado só conclui a intenção capturada pelo executor."""
        with self._lock:
            if self._intencao.get("id") != identidade:
                return
            self._intencao["fase"] = fase
            if estado is not None:
                self._intencao["estado"] = estado
            if resultado is not None:
                self._intencao["resultado"] = dict(resultado)
            objetivo = self._intencao.get("objetivo_curto")
            if objetivo:
                if resultado is not None:
                    objetivo["estado"] = ("confirmado_por_receipts" if resultado.get("ok") is True
                        and resultado.get("parada_confirmada") is True else "interrompido")
                elif estado in {"executando", "interrompida"}:
                    objetivo["estado"] = estado
        self._publicar()

    def _gesto_suspenso(self, decisao: Any, retrato: tuple[int, int, int], *, variante: int = 0) -> GestoCorporal | None:
        base = self._gesto_suspenso_base(decisao, retrato, variante=variante)
        if base is None:
            return None
        # Variações finitas por estilo: mantém a assinatura, muda lado e ritmo.
        escala = (1.0, .88, 1.12)[variante % 3]
        espelhar = variante % 3 == 1
        movimentos = tuple((d if espelhar else e, e if espelhar else d,
                            max(50, min(5000, round(ms * escala)))) for e, d, ms in base.movimentos)
        return GestoCorporal(f"{base.nome}_v{variante % 3 + 1}",
                             round(base.antecipacao_ms * escala), movimentos, round(base.pausa_ms * escala))

    def _gesto_suspenso_base(self, decisao: Any, retrato: tuple[int, int, int], *, variante: int = 0) -> GestoCorporal | None:
        nivel, emo = retrato[1], retrato[0]
        forte = min(230, 110 + 35 * nivel)
        if variante % 3 == 2:
            # Uma frase distinta após as duas primeiras reações. A causa e a
            # concessão continuam sendo revalidadas pelo mesmo coordenador.
            frases = {
                "comemorar": ((forte, forte, 650), (-forte, forte, 900), (forte, -forte, 1800), (-forte, forte, 900)),
                "reagir_falha": ((-110, -110, 650), (-130, 130, 700), (130, -130, 1100)),
                "interagir": ((120, 120, 250), (-120, 120, 450)),
                "explorar": ((-150, 150, 1100), (160, 160, 3200), (150, -150, 1300)),
            }
            emocionais = {
                1: ((-120, -120, 450), (forte, -forte, 950), (-forte, forte, 1900), (forte, forte, 600)),
                2: ((-110, -110, 1200), (-110, 110, 550)),
                3: ((forte, -forte, 1100), (-forte, forte, 1100), (-130, -130, 650)),
                4: ((-120, -120, 450), (-forte, forte, 1200), (forte, -forte, 450)),
                5: ((-150, -150, 750), (120, -120, 500), (120, 120, 300)),
                6: ((-110, -110, 500), (-115, 115, 700), (115, -115, 1100)),
                7: ((140, -140, 1200), (-110, -110, 400), (-140, 140, 550)),
            }
            movimentos = emocionais.get(emo) if decisao.nome == "expressar" else frases.get(decisao.nome)
            if movimentos:
                return GestoCorporal(f"{decisao.nome}_frase", 180 if emo == 6 else 100,
                                    movimentos, 180 if emo in {2, 6} else 100)
        if decisao.nome == "comemorar":
            return GestoCorporal("comemoracao_suspensa", 120,
                ((forte, -forte, 2500), (-forte, forte, 1800), (forte, forte, 1500)), 140)
        if decisao.nome == "reagir_falha":
            return GestoCorporal("descontentamento_suspenso", 150,
                ((-130, 130, 900), (130, -130, 900), (-110, -110, 900)), 180)
        if decisao.nome == "interagir":
            return GestoCorporal("atencao_conversa", 80, ((-120, 120, 500), (120, -120, 350)), 160)
        if decisao.nome == "explorar":
            if self._passeios % 2:
                return GestoCorporal("exploracao_curva_suspensa", 100,
                    ((150, -150, 1800), (160, 160, 3500), (-140, -140, 1000)), 180)
            return GestoCorporal("exploracao_avanco_suspensa", 100,
                ((160, 160, 3500), (-150, 150, 1800), (150, 150, 2000)), 180)
        if decisao.nome != "expressar":
            return None
        if emo in {1, 7}:
            return GestoCorporal("alegria_suspensa", 100,
                ((forte, -forte, 1800), (-forte, forte, 2200), (forte, forte, 1200)), 160)
        if emo == 2:
            return GestoCorporal("recolhimento_suspenso", 280, ((-110, -110, 1800),))
        if emo in {3, 4}:
            return GestoCorporal("negacao_firme_suspensa", 100,
                ((forte, -forte, 1700), (-forte, forte, 1700), (forte, -forte, 1200)), 150)
        if emo == 6:
            return GestoCorporal("hesitacao_suspensa", 220,
                ((-115, 115, 900), (115, -115, 700), (-110, -110, 1000)), 300)
        if emo == 5:
            return GestoCorporal("surpresa_suspensa", 0, ((-150, -150, 1400),))
        return None

    def processar(self) -> dict[str, Any]:
        with self._execucao_corporal:
            with self._lock:
                if self._ordens_manuais:
                    return {"ok": False, "motivo": "movimento_manual_prioritario"}
            return self._processar_companhia()

    def _processar_companhia(self) -> dict[str, Any]:
        retrato = self._retrato()
        diag = self.corpo.transporte.diagnostico()
        self.corpo.experiencias.observar_sensores(diag, perfil=self.perfil_corporal)
        with self._lock:
            anterior = self._observado
            c = dict(self._concessao or {})
            ativar_automaticamente = self._ativacao_pendente
            recuperar = bool(self._retomada_pendente)
        if not c:
            self._observado = retrato
            if recuperar:
                return self._recuperar_conexao(diag)
            if ativar_automaticamente:
                return self._ativar_sessao(automatica=True, passeio=self._passeio_ao_iniciar)
            return {"ok": False, "motivo": "companhia_inativa"}
        if (diag.get("sessao") != c["sessao"] or diag.get("aplicacao_confirmada") is not True
            or not self._canal_permitido(diag) or (diag.get("motor") or {}).get("disponivel") is not True):
            if not self._suspender_conexao("aguardando_recuperacao_corporal"):
                self.revogar("concessao_expirada_ou_conexao_perdida")
            return {"ok": False, "motivo": self._motivo}
        if not self._olhos_confirmados(diag):
            return {"ok": False, "motivo": "aguardando_retrato_no_oled"}
        if (diag.get("imu") or {}).get("bloqueio_manuseio") is True:
            # Observação física suspende iniciativa; não apaga a concessão.
            if self.perfil_corporal == PERFIL_EXPLORACAO_CHAO:
                self._registrar_intencao(IntencaoCorporal("atenta", "aguardando_estabilidade_da_imu", 98, *retrato[:2]))
                self._fase_intencao(self._intencao["id"], "observando", estado="em_observacao")
            return {"ok": False, "motivo": "manuseio_ou_calibracao", "em_observacao": True}
        sensores = diag.get("sensores") or {}
        protecao = sensores.get("protecao") or {}
        vivencia = self.corpo.experiencias.contexto_sensorial(diag,perfil=self.perfil_corporal)
        if sensores.get("suportado") and sensores.get("recente") and (
            protecao.get("reflexo_ativo") or protecao.get("fase") in {"BLOQUEADA","FALHA_PWM","CANCELADA","ESPERA_BUSCA"}):
            decisao = decidir_intencao_corporal(self._conversa(),self._atividade(),permitir_passeio=False,
                interacao_prioritaria=self._atencao_prioritaria(),vivencia_sensorial=vivencia,agora=self.monotonic())
            self._registrar_intencao(decisao)
            self._fase_intencao(self._intencao["id"],"observando_protecao",estado="em_observacao")
        if protecao.get("reflexo_ativo"):
            return {"ok": False, "motivo": "reflexo_local_em_andamento", "em_observacao": True}
        if sensores.get("suportado") and (not sensores.get("recente") or
            protecao.get("fase") in {"BLOQUEADA", "FALHA_PWM", "CANCELADA", "ESPERA_BUSCA"}):
            if self.perfil_corporal == PERFIL_EXPLORACAO_CHAO and not sensores.get("recente"):
                self._registrar_intencao(IntencaoCorporal("atenta", "aguardando_leitura_frontal", 98, *retrato[:2]))
                self._fase_intencao(self._intencao["id"], "observando", estado="em_observacao")
            return {"ok": False, "motivo": "aguardando_superficie_segura", "em_observacao": True}
        atividade = self._atividade()
        ocupada = projetar_atividade_operacional(atividade, agora=self.monotonic())
        sucesso = self._sucesso()
        novo_sucesso = bool(sucesso and sucesso[0] != self._sucesso_observado)
        falha = projetar_falha_operacional(atividade, agora=self.monotonic())
        nova_falha = bool(falha and falha[0] != self._falha_observada)
        proposta = self._proposta_mente(c)
        imu = diag.get("imu") or {}
        evento_manuseio = imu.get("evento_manuseio")
        idade_manuseio = imu.get("idade_fase_ms")
        recompor = (diag.get("transporte") == "simulado" and not proposta
            and imu.get("recente") is True and imu.get("manuseio") == "ESTAVEL"
            and imu.get("fase_manuseio") == "RECOMPONDO"
            and type(evento_manuseio) is int and evento_manuseio > 0
            and evento_manuseio != c.get("manuseio_expresso")
            and type(idade_manuseio) is int and 850 <= idade_manuseio <= 2500
            and sensores.get("recente") is True and protecao.get("risco") == "NENHUM")
        exploracao_chao = self.perfil_corporal == PERFIL_EXPLORACAO_CHAO
        passeio_chao, bloqueio_passeio = self._planejar_passeio_chao(diag) if exploracao_chao else (None, "")
        decisao = decidir_intencao_corporal(self._conversa(), atividade,
            permitir_passeio=bool(c.get("passeio")), nova_emocao=retrato[:2] != anterior[:2],
            passeio_em_repouso=self.monotonic() < c["proximo_passeio"],
            ritmo_corporal=self._ritmo_corporal(c, diag, passeio_chao=passeio_chao, bloqueio_passeio=bloqueio_passeio),
            novo_sucesso=novo_sucesso, nova_falha=nova_falha, agora=self.monotonic(),
            interacao_prioritaria=self._atencao_prioritaria(),
            plano=self._plano_pc() if self.perfil_corporal == "rodas_suspensas" or proposta else None,
            proposta_corporal=proposta, vivencia_sensorial=vivencia, recuperacao_manuseio=recompor)
        self._registrar_intencao(decisao)
        if not decisao.permite_movimento:
            observar = decisao.nome == "atenta"
            self._fase_intencao(self._intencao["id"], "observando" if observar else "repousando",
                estado="em_observacao" if observar else "em_repouso")
            return {"ok": False, "em_observacao": observar, "em_repouso": not observar, "movimento_executado": False,
                    "motivo": decisao.motivo}
        if self._atencao_prioritaria() or projetar_execucao_operacional(atividade):
            return {"ok": False, "motivo": "atividade_pc_prioritaria" if projetar_execucao_operacional(atividade) else decisao.motivo}
        contexto_inicial = self._assinatura_contexto()
        origem_gesto = "emocao"
        if novo_sucesso and not ocupada:
            gesto = COMEMORACOES[self._comemoracoes % len(COMEMORACOES)]
            origem_gesto = "sucesso_operacional"
        else:
            gesto = selecionar_gesto(retrato[0], retrato[1], espelhar=bool(c["gestos"] % 2)) if retrato[:2] != anterior[:2] else None
        if gesto is None and retrato[2] and not anterior[2]:
            self._alternar = not self._alternar
            motores_fala = (100, -100, 150) if self._alternar else (-100, 100, 150)
            gesto = GestoCorporal("fala_enfase", 60, (motores_fala,))
            origem_gesto = "fala"
        if (gesto is None and c.get("passeio") and not ocupada and not retrato[2]
                and self.monotonic() >= c["proximo_passeio"]):
            gesto = PASSEIOS[self._passeios % len(PASSEIOS)]
            origem_gesto = "passeio"
        chave_variante = ""
        variante = 0
        if self.perfil_corporal == "rodas_suspensas":
            origem_gesto = {"comemorar": "sucesso_operacional", "explorar": "passeio", "interagir": "fala",
                            "reagir_falha": "falha_operacional"}.get(decisao.nome, "emocao")
            if not decisao.proposta_id and (origem_gesto == "passeio" and self.monotonic() < c["proximo_passeio"]
                    or origem_gesto == "fala" and anterior[2] == retrato[2]):
                return {"ok": False, "motivo": "intencao_em_acomodacao"}
            chave_variante = f"{decisao.nome}:{retrato[0]}"
            variante = self._variantes.get(chave_variante, 0)
            variante = self.corpo.experiencias.selecionar_variante(chave_variante, self.perfil_corporal, variante)
            if variante is None:
                return {"ok": False, "motivo": "sem_variante_compativel_com_preferencia"}
            gesto = self._gesto_suspenso(decisao, retrato, variante=variante)
        elif decisao.proposta_id:
            origem_gesto = "mente"
            gesto = (selecionar_gesto(retrato[0], retrato[1]) if decisao.nome == "expressar" else
                COMEMORACOES[self._comemoracoes % len(COMEMORACOES)] if decisao.nome == "comemorar" else
                PASSEIOS[self._passeios % len(PASSEIOS)] if decisao.nome == "explorar" else
                GestoCorporal("interacao_mente", 60, ((100, -100, 150),)) if decisao.nome == "interagir" else
                GESTOS[4] if decisao.nome == "reagir_falha" else None)
        if decisao.motivo == "estabilidade_recuperada_apos_manuseio":
            lado = 1 if evento_manuseio % 2 else -1
            repetido = (imu.get("repeticoes_manuseio") or 0) > 1
            gesto = GestoCorporal("recompor_apos_manuseio", 0,
                                 ((110 * lado, -110 * lado, 105 if repetido else 145),))
            origem_gesto = "recuperacao_manuseio"
        sondagem = False
        if exploracao_chao:
            if (decisao.nome != "explorar" or not c.get("passeio") or ocupada or retrato[2]
                    or self.monotonic() < c["proximo_passeio"]
                    or passeio_chao is None):
                return {"ok": False, "motivo": "aguardando_passeio_no_chao", "em_observacao": True}
            gesto = passeio_chao
            sondagem = gesto in SONDAGENS_EXPLORACAO
            origem_gesto = "passeio"
        if gesto is None:
            self._observado = retrato
            return {"ok": False, "motivo": "sem_gesto_novo_ou_em_intervalo"}
        if self.monotonic() - c["ultimo_gesto"] < INTERVALO_GESTOS_S:
            self._fase_intencao(self._intencao["id"], "aguardando_intervalo")
            return {"ok": False, "motivo": "sem_gesto_novo_ou_em_intervalo"}
        if decisao.proposta_id:
            if not self._reservar_proposta(proposta, c):
                return {"ok": False, "motivo": "proposta_corporal_substituida_ou_consumida"}
            origem_gesto = "mente"
        pausas = PAUSAS_EXPLORACAO_CHAO_S if exploracao_chao else PAUSAS_PASSEIO_S
        with self._lock:
            intencao_capturada = dict(self._intencao)
        if tuple(intencao_capturada.get("chave", ())[:5]) != (
                decisao.nome, decisao.emocao, decisao.nivel, decisao.motivo, decisao.proposta_id):
            return {"ok": False, "motivo": "decisao_corporal_substituida"}
        identidade = intencao_capturada["id"]
        meta = {"concessao_id": c["id"], "proposto_em": self.monotonic(), "gesto": gesto.nome,
                "perfil": self.perfil_corporal, "intencao_id": decisao.proposta_id or identidade,
                "objetivo_id": intencao_capturada["objetivo_id"],
                "objetivo_curto_id": identidade,
                "objetivo_curto_ate": intencao_capturada["objetivo_curto"]["ate_monotonic"],
                "contexto_objetivo": intencao_capturada["contexto"],
                "turno_id": proposta.get("turno_id") or intencao_capturada.get("turno_id", ""),
                "origem_intencao": "llm_principal" if decisao.proposta_id else "mente_causal"}
        # A chave pertence à decisão já tomada, não ao resultado nem a uma
        # consulta posterior ao estado vivo. Congelar antes de qualquer efeito.
        causa = intencao_capturada["chave"][-1]
        fonte_decisao = DecisaoObservada(id=identidade, owner="owner_companhia_corporal",
            nome=decisao.nome, motivo=decisao.motivo,
            turno_id=meta["turno_id"], sessao=c["sessao"],
            intencao_id=meta["intencao_id"], objetivo_id=meta["objetivo_id"],
            registrada_em=self.corpo.experiencias.clock(),
            evidencias=SnapshotComandoIA({"referencia_causal": list(causa) if causa is not None else []}),
            criterios=decisao.pontuacoes)
        ocorrencia = self.corpo.experiencias.iniciar(nome=gesto.nome, origem_intencao=meta["origem_intencao"],
            perfil=self.perfil_corporal, intencao_id=meta["intencao_id"],
            turno_id=proposta.get("turno_id") if decisao.proposta_id else None,
            variante=variante if self.perfil_corporal == "rodas_suspensas" else 0,
            familia=chave_variante if self.perfil_corporal == "rodas_suspensas" else gesto.nome,
            movimentos=gesto.movimentos, decisao_origem=fonte_decisao)
        ocorrencia["objetivo_id"] = meta["objetivo_id"]
        meta["experiencia_id"] = ocorrencia["id"]
        with self._lock:
            if not self._concessao or self._concessao["id"] != c["id"] or self._revogada.is_set():
                return {"ok": False, "motivo": "concessao_revogada"}
            if origem_gesto == "recuperacao_manuseio":
                if self._concessao.get("manuseio_expresso") == evento_manuseio:
                    return {"ok": False, "motivo": "recomposicao_ja_expressa"}
                self._concessao["manuseio_expresso"] = evento_manuseio
            self._concessao["gestos"] += 1
            self._observado = retrato
            self._concessao["ultimo_gesto"] = self.monotonic()
            self._concessao["proximo_passeio"] = self.monotonic() + pausas[self._passeios % len(pausas)]
            if origem_gesto == "sucesso_operacional" and sucesso is not None:
                self._sucesso_observado = sucesso[0]
                self._comemoracoes += 1
            elif (origem_gesto == "passeio" or exploracao_chao) and not sondagem:
                self._passeios += 1
            elif origem_gesto == "falha_operacional" and falha is not None:
                self._falha_observada = falha[0]
            self._intencao["estado"] = "executando"
            if chave_variante:
                self._variantes[chave_variante] = self._variantes.get(chave_variante, 0) + 1
        self._fase_intencao(identidade, "antecipando", estado="executando")
        falha_inicial = atividade.get("falha_id", 0)
        def causa_vigente() -> bool:
            if self._atencao_prioritaria() or projetar_execucao_operacional(self._atividade()):
                return False
            turno_atual = self.estado.obter_copia("mental", "turno_atual", {}) if self.estado is not None else {}
            if (str(turno_atual.get("id") or ""), str(self._plano_pc().get("id") or "")) != tuple(meta["contexto_objetivo"])[2:]:
                return False
            if self.perfil_corporal == "rodas_suspensas" and self._assinatura_contexto() != contexto_inicial:
                return False
            if decisao.proposta_id and self._proposta_mente(c).get("id") != decisao.proposta_id:
                return False
            if exploracao_chao and not self._leituras_para_explorar(self.corpo.transporte.diagnostico()):
                return False
            if origem_gesto == "sucesso_operacional":
                return self._sucesso() == sucesso and self._atividade().get("falha_id", 0) == falha_inicial
            if origem_gesto == "passeio":
                return (self._retrato() == retrato and not projetar_atividade_operacional(
                        self._atividade(), agora=self.monotonic()) and self._sucesso() == sucesso)
            return self._retrato() == retrato
        # Não enfileira/reenvia um gesto descartado; cada etapa revalida a concessão.
        interrompido_por_causa = False
        receipts_mente: list[dict[str, Any]] = []
        ultimo_receipt_expressao: dict[str, Any] = {}
        estilo = {"comemorar": 1, "reagir_falha": 4, "explorar": 10, "interagir": 0}.get(decisao.nome, retrato[0])
        coordenar = self.perfil_corporal == "rodas_suspensas" and diag.get("expressao", {}).get("suportado") is True
        def expressar(fase: int, e: int = 0, d: int = 0, duracao: int = 1800) -> dict[str, Any]:
            nonlocal interrompido_por_causa, ultimo_receipt_expressao
            if not coordenar:
                return {"ok": True, "suportado": False}
            lado = 0 if e == d else 1 if e > d else -1
            retorno = self.corpo.transporte.expressar_gesto(estilo, fase, lado, duracao,
                validar_inicio=lambda: self._vigente(meta) and causa_vigente(), tocar_som=fase == 1)
            ultimo_receipt_expressao = retorno
            # A guarda do transporte revalida depois da espera pelo lock. Uma
            # causa encerrada ali cancela esta ocorrência, não a concessão USB.
            if retorno.get("motivo") == "expressao_sem_sessao_ou_causa":
                interrompido_por_causa = self._vigente(meta) and not causa_vigente()
            return retorno
        def rosto_confirmado() -> dict[str, Any]:
            nonlocal interrompido_por_causa
            d = self.corpo.transporte.diagnostico()
            interrompido_por_causa = self._vigente(meta) and not causa_vigente()
            ok = self._vigente(meta) and causa_vigente() and self._olhos_confirmados(d)
            cue = expressar(0, *gesto.movimentos[0][:2], max(300, gesto.antecipacao_ms + 300)) if ok else {}
            ok = ok and cue.get("ok") is True
            return {"ok": ok, "confirmado": ok, "evidencia": "ack_do_mesmo_retrato_causal", "expressao": cue}

        def movimento() -> dict[str, Any]:
            nonlocal interrompido_por_causa
            validar = lambda: self._vigente(meta) and causa_vigente()
            receipts: list[dict[str, Any]] = []
            for indice, motores in enumerate(gesto.movimentos):
                espera = gesto.antecipacao_ms if indice == 0 else gesto.pausa_ms
                if not self._aguardar_gesto(espera, validar):
                    interrompido_por_causa = self._vigente(meta) and not causa_vigente()
                    return {"ok": False, "confirmado": False, "motivo": "gesto_interrompido",
                            "gesto": gesto.nome, "receipts_movimentos": receipts}
                bloqueio = self._bloqueio_leituras_exploracao(self.corpo.transporte.diagnostico(),
                    para_iniciar=True, passeio_longo=not sondagem) if exploracao_chao else ""
                if bloqueio:
                    interrompido_por_causa = True
                    return {"ok": False, "confirmado": False, "motivo": bloqueio}
                cue = expressar(1, motores[0], motores[1], min(6000, motores[2] + 250))
                if not cue.get("ok"):
                    return {"ok": False, "confirmado": False, "motivo": "expressao_nao_confirmada", "expressao": cue}
                kwargs_movimento = {"suave": True} if coordenar and diag.get("motor", {}).get("rampa_suportada") is True else {}
                self._fase_intencao(identidade, "gesticulando", estado="executando")
                retorno = self.corpo.transporte.mover_corpo(*motores, validar_inicio=validar, **kwargs_movimento)
                retorno = self.corpo.confirmar_receipt(retorno, "CORPO_MOVER")
                receipts.append(retorno)
                receipts_mente.append(retorno)
                if not retorno["ok"]:
                    interrompido_por_causa = (retorno.get("motivo") == "concessao_expirada_antes_do_motor"
                                             and self._vigente(meta) and not causa_vigente())
                    return {**retorno, "confirmado": False, "gesto": gesto.nome,
                            "receipts_movimentos": receipts}
            acomodacao = expressar(2)
            return {"ok": acomodacao.get("ok") is True, "confirmado": acomodacao.get("ok") is True, "gesto": gesto.nome,
                    "acomodacao": acomodacao,
                    "receipts_movimentos": receipts, "prova_rotacao": False}

        falha_gesto = False
        try:
            retorno = self.coordenador.executar_gesto_corporal(meta, rosto_confirmado, movimento)
        except Exception as erro:
            retorno = {"ok": False, "status": "falha_coordenador_corporal", "motivo": type(erro).__name__}
        if not retorno.get("ok"):
            detalhe = (receipts_mente[-1] if receipts_mente and not receipts_mente[-1].get("ok")
                       else ultimo_receipt_expressao if not ultimo_receipt_expressao.get("ok") else {})
            if detalhe.get("motivo"):
                retorno = {**retorno, "motivo": detalhe["motivo"]}
        if not retorno.get("ok") and receipts_mente and receipts_mente[-1].get("interrompido_por_protecao") is True:
            # O coordenador conclui o plano; o receipt do owner preserva a causa
            # física específica da mesma execução, sem promover o parcial a sucesso.
            retorno = {**retorno, "interrompido_por_protecao": True,
                "risco_detectado": receipts_mente[-1].get("risco_detectado"),
                "protecao": receipts_mente[-1].get("protecao"), "receipts_movimentos": receipts_mente}
        with self._lock:
            cedendo_ao_manual = bool(self._ordens_manuais)
        if not retorno.get("ok") and cedendo_ao_manual:
            retorno = {**retorno, "motivo": "movimento_manual_prioritario", "cancelado": True}
        elif not retorno.get("ok"):
            causa_substituida = interrompido_por_causa and self._vigente(meta)
            falha = not self._revogada.is_set() and not causa_substituida
            falha_gesto = falha
            protecao_interrompeu = retorno.get("interrompido_por_protecao") is True
            if protecao_interrompeu:
                falha = falha_gesto = False
                with self._lock:
                    self._observado = retrato  # Não retoma a emoção interrompida ao liberar a superfície.
                    self._motivo = "interrompido_por_protecao"
                    if self._concessao:
                        self._concessao["proximo_passeio"] = self.monotonic() + 8
            elif not causa_substituida:
                d=self.corpo.transporte.diagnostico()
                conexao_perdida=(d.get("aplicacao_confirmada") is not True or d.get("sessao")!=c["sessao"])
                if conexao_perdida and self._suspender_conexao("gesto_interrompido_por_desconexao"):
                    falha=falha_gesto=False
                elif self._suspender_conexao(str(retorno.get("motivo") or "gesto_nao_confirmado"), falha_tecnica=True):
                    # O gesto continua falho. Sua falha não revoga o pedido
                    # humano que também autoriza a vigia dos sensores.
                    pass
                else:
                    self.revogar("gesto_nao_confirmado")
            else:
                with self._lock:
                    self._motivo = "gesto_interrompido_por_nova_expressao"
            self.corpo.transporte.parar_corpo()
            if falha and callable(self.corpo.observar_resultado_cb):
                self.corpo.observar_resultado_cb({**retorno, "status": "falha_gesto_corporal", "origem": "executor"})
            if falha and callable(self.corpo.registrar_falha_cb):
                self.corpo.registrar_falha_cb("corpo_motor", "gesto_nao_confirmado")
        retorno_experiencia = {**retorno, **({"cancelado": True} if not retorno.get("ok") and not falha_gesto else {})}
        if decisao.proposta_id:
            self._devolver_experiencia(proposta, retorno_experiencia, receipts_mente, ocorrencia=ocorrencia)
        else:
            self.corpo.registrar_experiencia(ocorrencia, retorno_experiencia, receipts_mente)
        self._fase_intencao(identidade, "acomodando" if retorno.get("ok") else "interrompida",
            estado="concluida" if retorno.get("ok") else "interrompida",
            resultado={"experiencia_id": ocorrencia["id"], "ok": retorno.get("ok") is True,
                       "motivo": retorno.get("motivo") or retorno.get("status") or "",
                       "parada_confirmada": bool(receipts_mente and receipts_mente[-1].get("parada_confirmada") is True),
                       "prova_deslocamento": False})
        if retorno.get("ok"):
            # O sossego começa depois da coreografia, não durante ela.
            with self._lock:
                if self._concessao and self._concessao["id"] == c["id"]:
                    self._concessao["ultimo_fim_gesto"] = self.monotonic()
                    self._concessao["proximo_passeio"] = self.monotonic() + pausas[self._passeios % len(pausas)]
                    self._falhas_tecnicas_consecutivas = 0
        self._publicar()
        return retorno

    def executar(self, *, deve_parar: Callable[[], bool], aguardar_fn: Callable[[float], Any]) -> None:
        try:
            while not deve_parar():
                try:
                    self.processar()
                except Exception:
                    if not self._suspender_conexao("falha_presenca_corporal", falha_tecnica=True):
                        with self._lock:
                            pendente = bool(self._retomada_pendente)
                        if not pendente:
                            self.revogar("falha_presenca_corporal")
                    self.corpo.transporte.parar_corpo()
                if aguardar_fn(.2):
                    break
        finally:
            self.revogar("aplicacao_encerrada")
