"""Porta do corpo com pulsos finitos no proprietário serial já instalado."""
from __future__ import annotations

from typing import Any, Callable, Mapping, Protocol
from mente_laylay.autonomia.companhia_corporal import CompanhiaCorporalRuntime
from mente_laylay.memoria_mental.experiencia_corporal_runtime import criar_experiencia_corporal_runtime, expectativas_corpo_observadas
from mente_laylay.memoria_mental.decisao_observada import FontesComparacaoResultado, FalhaExecucaoComFontes


LIMITE_CURTO_MOVIMENTO_MS = 500
LIMITE_LONGO_MOVIMENTO_MS = 5000


class PortaTransporteCorpo(Protocol):
    def mover_corpo(self, pwm_esquerdo: int, pwm_direito: int, duracao_ms: int,
                    *, validar_inicio: Callable[[], bool] | None = None) -> dict[str, Any]: ...
    def parar_corpo(self) -> dict[str, Any]: ...
    def diagnostico(self) -> dict[str, Any]: ...


class CorpoMotorRuntime:
    def __init__(self, *, transporte: PortaTransporteCorpo, estado: Any = None,
                 registrar_falha_cb: Callable[..., Any] | None = None,
                 observar_resultado_cb: Callable[..., Any] | None = None,
                 companhia_bancada_ao_iniciar: bool = False,
                 passeio_bancada_ao_iniciar: bool = False,
                 perfil_corporal: str = "bancada",
                 prioridade_interacao_getter: Callable[[], bool] | None = None,
                 monotonic: Callable[[], float] | None = None) -> None:
        self.transporte = transporte
        self.estado = estado
        self.registrar_falha_cb = registrar_falha_cb
        self.observar_resultado_cb = observar_resultado_cb
        self.observar_corpo_cb: Callable[[], Any] | None = None
        self.experiencias = criar_experiencia_corporal_runtime(estado=estado,
            diagnostico_getter=lambda: self.transporte.diagnostico(), relatar_falha=registrar_falha_cb,
            prioridade_interacao_getter=prioridade_interacao_getter)
        self.companhia = CompanhiaCorporalRuntime(corpo=self, estado=estado,
            companhia_bancada_ao_iniciar=companhia_bancada_ao_iniciar,
            passeio_bancada_ao_iniciar=passeio_bancada_ao_iniciar,
            perfil_corporal=perfil_corporal,
            prioridade_interacao_getter=prioridade_interacao_getter,
            **({"monotonic": monotonic} if monotonic is not None else {}))

    def _limite_manual(self, diagnostico: Mapping[str, Any]) -> int:
        motor = diagnostico.get("motor") or {}
        if (self.companhia.perfil_corporal == "rodas_suspensas"
                and isinstance(diagnostico.get("sessao"), str) and diagnostico["sessao"]
                and motor.get("disponivel") is True
                and motor.get("duracao_maxima_ms") == LIMITE_LONGO_MOVIMENTO_MS):
            return LIMITE_LONGO_MOVIMENTO_MS
        return LIMITE_CURTO_MOVIMENTO_MS

    def diagnostico(self) -> dict[str, Any]:
        diag: dict[str, Any] = {}
        try:
            diag = self.transporte.diagnostico()
            motor = dict(diag.get("motor") or {})
            sensores = dict(diag.get("sensores") or {})
            saude=dict(diag.get("saude") or {})
        except Exception:
            motor = {"disponivel": False, "motivo": "diagnostico_serial_indisponivel"}
            sensores = {}
            saude={}
        experiencia = self.experiencias.retrato()
        experiencia["sensorial"] = self.experiencias.contexto_sensorial(
            {"sensores":sensores,"sessao":str(diag.get("sessao") or ""),
             "aplicacao_confirmada":diag.get("aplicacao_confirmada")}, perfil=self.companhia.perfil_corporal)
        return {**motor, "pulsos_limitados": True, "duracao_maxima_ms": motor.get("duracao_maxima_ms", 500),
                "duracao_maxima_manual_ms": self._limite_manual(diag),
                "autonomia_ativada": self.companhia.diagnostico()["ativa"],
                "companhia": self.companhia.diagnostico(), "experiencia": experiencia,
                "sensores": sensores, "imu": diag.get("imu") or {}, "saude":saude, "possui_sensor_de_deslocamento": False}

    def _publicar(self, retorno: dict[str, Any]) -> None:
        if self.estado is None:
            return
        try:
            # Receipt transitório, não aprendizado durável nem autorização.
            self.estado.atualizar_campos("mental", corpo_motor={
                **retorno, "origem": "executor_corpo", "autoriza_execucao": False,
                "prova_rotacao": retorno.get("prova_rotacao") is True, "prova_parada_fisica": False,
            })
        except Exception:
            pass

    def observar_dev(self) -> None:
        """Observabilidade falha aberta: nunca altera execução ou receipt."""
        try:
            if callable(self.observar_corpo_cb):
                self.observar_corpo_cb()
        except Exception:
            pass

    def modelo_para_mente(self, turno_id: Any = None) -> dict[str, Any]:
        """Retrato vivo no owner do corpo; contexto nunca restaura uma concessão."""
        import time
        from mente_laylay.cognicao.decisao_turno import motivo_incoerencia_contratos_turno
        from mente_laylay.memoria_mental.atividade_operacional_runtime import projetar_execucao_operacional
        from mente_laylay.especialistas.rosto_oled_runtime import projetar_rosto, EMOCOES_ROSTO
        from mente_laylay.emocoes.incorporacao_corporal import vivencia_incorporada
        from mente_laylay.emocoes.estado_incorporado import retrato_incorporado, sincronizar_motivacao_social
        sincronizar_motivacao_social(self.estado)
        diag = self.transporte.diagnostico()
        with self.companhia._lock:
            c = dict(self.companhia._concessao or {})
            ativa = bool(c and not self.companhia._revogada.is_set() and c.get("sessao") == diag.get("sessao"))
        motor = diag.get("motor") or {}
        conectada = diag.get("aplicacao_confirmada") is True
        emocao, nivel, _ = projetar_rosto(self.companhia._conversa())
        experiencia = self.experiencias.retrato()
        experiencia["sensorial"] = self.experiencias.contexto_sensorial(diag,perfil=self.companhia.perfil_corporal)
        mental_atual = self.estado.retrato_dominio("mental") if self.estado is not None else {}
        turno_atual_id = str((mental_atual.get("turno_atual") or {}).get("id") or "")
        turno_leitura_id = str(turno_id) if turno_id is not None else turno_atual_id
        intencao = self.companhia.diagnostico().get("intencao") or {}
        campos_intencao = ("id", "objetivo_id", "nome", "motivo", "estado", "fase", "turno_id", "plano_id", "resultado",
                          "pontuacoes", "objetivo_curto",
                          "objetivo_turno_origem", "objetivo_ate_monotonic", "turnos_objetivo", "objetivo_contexto")
        intencao_atual = {k: intencao[k] for k in campos_intencao if k in intencao}
        intencao_atual.update(autoriza_execucao=False, origem="owner_companhia_corporal",
            sessao_vigente=bool(conectada and ativa and intencao.get("sessao") == diag.get("sessao")),
            pertence_ao_turno_atual=bool(turno_atual_id and turno_leitura_id == turno_atual_id
                                       and intencao.get("turno_id") == turno_atual_id))
        from mente_laylay.cognicao.modelo_corporal import MAX_TURNOS_OBJETIVO_CORPORAL
        intencao_atual["continuidade_disponivel"] = bool(intencao_atual["sessao_vigente"]
            and not intencao.get("objetivo_encerrado")
            and self.companhia.monotonic() <= intencao.get("objetivo_ate_monotonic", 0)
            and intencao.get("turnos_objetivo", MAX_TURNOS_OBJETIVO_CORPORAL) < MAX_TURNOS_OBJETIVO_CORPORAL)
        referencia = intencao.get("referencia_objetivo") or {}
        if referencia:
            referencia = {**referencia, "origem": "owner_companhia_corporal",
                "sessao_vigente": bool(intencao_atual["sessao_vigente"]
                    and tuple(referencia.get("contexto", ()))[:2] == (c.get("id", ""), diag.get("sessao", ""))),
                "continuidade_disponivel": bool(self.companhia.monotonic() <= referencia.get("objetivo_ate_monotonic", 0)
                    and referencia.get("turnos_objetivo", MAX_TURNOS_OBJETIVO_CORPORAL) < MAX_TURNOS_OBJETIVO_CORPORAL),
                "autoriza_execucao": False}
            referencia.pop("contexto", None)
        ultima_experiencia = dict(mental_atual.get("experiencia_corporal") or {})
        if ultima_experiencia:
            ultima_experiencia["pertence_ao_turno_atual"] = bool(turno_atual_id and turno_leitura_id == turno_atual_id
                and ultima_experiencia.get("turno_id") == turno_atual_id)
        condicao = ("desconectada" if not conectada else "controle_motor_indisponivel" if motor.get("disponivel") is not True
                    else "acionamento_em_andamento" if motor.get("em_andamento") is True else "pronta")
        sensores = dict(diag.get("sensores") or {})
        inercial = dict(diag.get("imu") or {})
        protecao = dict(sensores.get("protecao") or {})
        if conectada and sensores.get("suportado"):
            condicao = ("percepcao_expirada" if not sensores.get("recente") else
                "descanso_busca_esgotada" if protecao.get("fase")=="FRUSTRADA" else
                "evadindo_risco" if protecao.get("reflexo_ativo") else
                "risco_detectado" if protecao.get("risco") != "NENHUM" else condicao)
        if conectada and inercial.get("bloqueio_manuseio"):
            condicao = "manuseio_ou_calibracao"
        modelo = {"origem": "owner_corpo_usb", "ts": time.time(), "turno_id": turno_leitura_id,
            "transporte_simulado": diag.get("transporte") == "simulado",
            "sessao": diag.get("sessao", ""), "concessao_id": c.get("id", ""),
            "conectada": conectada, "companhia_ativa": ativa and conectada and motor.get("disponivel") is True,
            "passeio_ativo": ativa and conectada and c.get("passeio") is True,
            "perfil": self.companhia.perfil_corporal,
            "condicao": {"estado": condicao, "motivo_motor": str(motor.get("motivo") or ""),
                "saude_executor": {k:v for k,v in (diag.get("saude") or {}).items()
                    if k in {"suportado","recente","motivo_boot","reinicios_observados","motivo_perda_sessao"}},
                "recuperacao_pendente":self.companhia.diagnostico().get("recuperacao_pendente",False),
                "protecao": protecao, "reacao_expressiva": protecao.get("reacao_expressiva", ""),
                "origem": "diagnostico_firmware", "autoriza_execucao": False},
            "experiencia": experiencia,
            "vivencia_incorporada": vivencia_incorporada(mental_atual, diag),
            "estado_incorporado": retrato_incorporado(mental_atual),
            "intencao_em_curso": intencao_atual,
            "objetivo_para_continuar": referencia or intencao_atual,
            "percepcao_fisica": {"deslocamento": "nao_medido", "contato": "nao_medido",
                "distancias": sensores, "obstaculos": "medicao_frontal" if sensores.get("recente") else "nao_medido",
                "cobertura": "somente_frente_e_borda_dianteira", "inercial": inercial,
                "rotacao": "relativa_medida" if inercial.get("recente") else "nao_medida"},
            "olhos": list(diag.get("confirmado") or ()), "motor_em_andamento": motor.get("em_andamento") is True,
            "emocao_causal": {"nome": EMOCOES_ROSTO[emocao], "nivel": nivel},
            "atencao_pc": self.companhia._atencao_prioritaria() or projetar_execucao_operacional(self.companhia._atividade()), "autoriza_execucao": False,
            "ultima_experiencia": ultima_experiencia}
        if self.estado is not None:
            def publicar(mental):
                novo = {**mental, "modelo_corporal": modelo}
                plano = dict(mental.get("plano_turno_atual") or {})
                if (turno_id is not None and str(plano.get("id")) == str(turno_id)
                        and not motivo_incoerencia_contratos_turno(mental.get("turno_atual"), plano, mental.get("retrato_turno_atual"))
                        and not plano.get("intencao_corporal")):
                    novo["plano_turno_atual"] = {**plano, "retrato_corporal": modelo}
                return novo
            self.estado.atualizar("mental", publicar)
        return modelo

    def registrar_experiencia(self, ocorrencia: Mapping[str, Any], retorno: Mapping[str, Any],
                             receipts: list[dict[str, Any]], *, parada: bool = False) -> dict[str, Any]:
        try:
            experiencia = self.experiencias.registrar(ocorrencia, retorno, receipts, parada=parada)
            self.observar_dev()
            return experiencia
        except Exception as erro:
            self.experiencias._falha("falha_publicacao_experiencia", erro)
            return {}

    def _executar_manual_observado(self, ocorrencia: Mapping[str, Any], intent: str, callback: Callable[[], Any]) -> dict[str, Any]:
        # Captura tipada antes do efeito. A projeção do transporte não pode
        # substituir a meta validada, nem fornecer um envelope já certificado.
        fontes = FontesComparacaoResultado(ocorrencia["id"], expectativas_corpo_observadas(ocorrencia),
            iniciada_em=ocorrencia["iniciada_em"])
        try:
            bruto = callback()
            if isinstance(bruto, dict):
                bruto = dict(bruto)
                bruto.pop("_fontes_resultado", None)
            retorno = self.confirmar_receipt(bruto, intent)
        except Exception as erro:
            self.registrar_experiencia(ocorrencia, {"ok": False, "motivo": type(erro).__name__}, [])
            if fontes.expectativas:
                raise FalhaExecucaoComFontes(fontes) from erro
            raise
        self.registrar_experiencia(ocorrencia, retorno, [retorno], parada=intent == "CORPO_PARAR")
        retorno.pop("_fontes_resultado", None)
        if fontes.expectativas:
            retorno["_fontes_resultado"] = fontes
        return retorno

    def confirmar_receipt(self, retorno: Any, intent: str) -> dict[str, Any]:
        retorno = dict(retorno) if isinstance(retorno, dict) else {"ok": False, "motivo": "receipt_serial_invalido"}
        retorno["ok"] = bool(
            retorno.get("ok") is True and retorno.get("parada_confirmada") is True
            and (intent == "CORPO_PARAR" or retorno.get("aplicacao_pwm_confirmada") is True)
        )
        self._publicar(retorno)
        return retorno

    def executar(self, intent: str, params: dict[str, Any], *, autorizacao: Mapping[str, Any] | None = None) -> dict[str, Any]:
        if intent == "CORPO_COMPANHIA":
            return self.companhia.configurar(str(params.get("acao") or ""), autorizacao or {})
        if intent not in {"CORPO_MOVER", "CORPO_PARAR"}:
            return {"ok": False, "motivo": "intencao_corporal_invalida"}
        if intent == "CORPO_PARAR":
            ocorrencia = self.experiencias.iniciar(nome="parar", origem_intencao="pedido_usuario", perfil=self.companhia.perfil_corporal)
            self.companhia.revogar("parada_solicitada")
            return self._executar_manual_observado(ocorrencia, intent, self.transporte.parar_corpo)
        else:
            direcao = params.get("direcao")
            pwm, duracao = params.get("pwm", 255), params.get("duracao_ms", 250)
            angulo = params.get("angulo_graus")
            if angulo is not None:
                if (direcao not in {"esquerda", "direita"} or type(angulo) is not int or not 15 <= angulo <= 360
                        or type(pwm) is not int or not 90 <= pwm <= 200 or duracao != 5000
                        or not callable(getattr(self.transporte, "girar_corpo", None))):
                    return {"ok": False, "motivo": "giro_medido_indisponivel_ou_invalido"}
                angulo_assinado = angulo if direcao == "esquerda" else -angulo
                ocorrencia = self.experiencias.iniciar(nome=f"giro_medido_{direcao}", origem_intencao="pedido_usuario",
                    perfil=self.companhia.perfil_corporal, angulo_solicitado_graus=angulo_assinado)
                return self.companhia.executar_movimento_manual(
                    lambda: self._executar_manual_observado(ocorrencia, intent,
                        lambda: self.transporte.girar_corpo(angulo_assinado, pwm=pwm)))
            if (direcao not in {"frente", "tras", "esquerda", "direita"}
                    or type(pwm) is not int or not 1 <= pwm <= 255
                    or type(duracao) is not int):
                return {"ok": False, "motivo": "parametros_corporais_invalidos"}
            limite = LIMITE_CURTO_MOVIMENTO_MS
            sessao = ""
            if duracao > LIMITE_CURTO_MOVIMENTO_MS:
                diagnostico = self.transporte.diagnostico()
                limite = self._limite_manual(diagnostico)
                sessao = diagnostico.get("sessao") or ""
            if not 50 <= duracao <= limite:
                return {"ok": False, "motivo": "duracao_corporal_fora_do_limite", "duracao_maxima_ms": limite}
            if duracao > LIMITE_CURTO_MOVIMENTO_MS and pwm > 160:
                return {"ok": False, "motivo": "pwm_longo_fora_do_limite"}
            esqu, dire = {
                "frente": (pwm, pwm), "tras": (-pwm, -pwm),
                "esquerda": (-pwm, pwm), "direita": (pwm, -pwm),
            }[direcao]
            ocorrencia = self.experiencias.iniciar(nome=f"mover_{direcao}", origem_intencao="pedido_usuario",
                perfil=self.companhia.perfil_corporal, movimentos=((esqu, dire, duracao),))
            def mover() -> dict[str, Any]:
                if duracao <= LIMITE_CURTO_MOVIMENTO_MS:
                    return self.transporte.mover_corpo(esqu, dire, duracao)
                return self.transporte.mover_corpo(esqu, dire, duracao, validar_inicio=lambda: (
                    self.companhia.perfil_corporal == "rodas_suspensas"
                    and self.transporte.diagnostico().get("sessao") == sessao
                ))
            return self.companhia.executar_movimento_manual(
                lambda: self._executar_manual_observado(ocorrencia, intent, mover))


def criar_corpo_motor_runtime(**kwargs: Any) -> CorpoMotorRuntime:
    return CorpoMotorRuntime(**kwargs)
