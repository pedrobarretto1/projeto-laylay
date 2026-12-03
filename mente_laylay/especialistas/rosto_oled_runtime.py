"""Saída expressiva USB/TCP/BLE: um owner de sessão corporal."""
from __future__ import annotations

import os
import json
import math
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Callable, Mapping

from mente_laylay.emocoes.estado_emocional import retrato_emocional_expressavel
from mente_laylay.especialistas.percepcao_distancia import (
    interpretar_linha_distancia, interpretar_linha_protecao, RISCOS,
)
from mente_laylay.especialistas.saude_corporal import interpretar_saude, validar_identidade_corpo_usb
from mente_laylay.especialistas.percepcao_inercial import interpretar_imu
from mente_laylay.especialistas.corpo_ble_transporte import abrir_corpo_ble
from mente_laylay.memoria_mental.atividade_operacional_runtime import (
    projetar_atividade_operacional, projetar_falha_operacional, projetar_sucesso_operacional, projetar_envio_operacional,
)
from mente_laylay.especialistas.corpo_wifi_transporte import (
    CAMINHO_CONFIGURACAO_WIFI, ConfiguracaoCorpoWifi, ConfiguracaoCorpoWifiInvalida,
    abrir_corpo_tcp, carregar_configuracao_corpo_wifi,
    RedeLocalCorpoWindows,
    ConexaoCorpoIndisponivel,
)

EMOCOES_ROSTO = (
    "calma", "alegre", "triste", "brava", "irritada", "surpresa",
    "envergonhada", "debochada", "acalmando-se",
)


def projetar_rosto(estado: Mapping[str, Any], *, agora: float | None = None) -> tuple[int, int, int]:
    emocao, nivel = retrato_emocional_expressavel(estado, agora=agora)
    indice = EMOCOES_ROSTO.index(emocao) if emocao in EMOCOES_ROSTO else 0
    # Campo legado conservado no protocolo, sem transportar estado de voz.
    return indice, nivel if indice else 1, 0


def _abrir_serial(porta: str) -> Any:
    import serial  # Opcional: instalação sem corpo continua iniciando normalmente.
    # Configurar antes de open: o padrão True/True do pyserial altera as linhas
    # de controle do USB-JTAG e pode resetar a placa numa simples reconexão.
    dispositivo=serial.Serial(port=None,baudrate=115200,timeout=0.1,write_timeout=0.5)
    dispositivo.dtr=False
    dispositivo.rts=False
    dispositivo.port=porta
    dispositivo.open()
    return dispositivo


def _listar_portas_rosto() -> tuple[str, ...]:
    """USB nativa da Espressif é candidata, nunca prova de firmware de rosto."""
    from serial.tools.list_ports import comports
    return tuple(sorted({
        p.device for p in comports()
        if p.vid == 0x303A and p.pid == 0x1001 and p.device
    }))


class RostoOledRuntime:
    def __init__(
        self, *, estado_getter: Callable[[], Mapping[str, Any]], porta: str = "",
        atividade_getter: Callable[[], Mapping[str, Any]] | None = None,
        interacao_getter: Callable[[], bool] | None = None,
        companhia_getter: Callable[[], Mapping[str, Any]] | None = None,
        busca_obstaculos_getter: Callable[[str], bool] | None = None,
        autodetectar: bool = False,
        listar_portas: Callable[[], tuple[str, ...]] = _listar_portas_rosto,
        abrir_serial: Callable[[str], Any] = _abrir_serial,
        config_ble_path: Path | str | None = None,
        abrir_ble: Callable[[str], Any] = abrir_corpo_ble,
        config_wifi_path: Path | str | None = None,
        wifi_alternativo_path: Path | str | None = None,
        rede_local: Any = None,
        abrir_tcp: Callable[[ConfiguracaoCorpoWifi], Any] = abrir_corpo_tcp,
        identidade_usb_getter: Callable[[], Mapping[str, str]] | None = None,
        pwm_maximo_motor: int = 255,
        pwm_minimo_motor: int = 0,
        publicar_diagnostico: Callable[[dict[str, Any]], Any] | None = None,
        relatar_falha: Callable[..., Any] | None = None,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        if type(pwm_maximo_motor) is not int or not 1 <= pwm_maximo_motor <= 255:
            raise ValueError("pwm_maximo_motor_invalido")
        if type(pwm_minimo_motor) is not int or not 0 <= pwm_minimo_motor <= pwm_maximo_motor:
            raise ValueError("pwm_minimo_motor_invalido")
        self._pwm_maximo_motor = pwm_maximo_motor
        self._pwm_minimo_motor = pwm_minimo_motor
        self.estado_getter = estado_getter
        self.atividade_getter = atividade_getter or (lambda: {})
        self.interacao_getter = interacao_getter or (lambda: False)
        self.companhia_getter = companhia_getter or (lambda: {})
        self.busca_obstaculos_getter = busca_obstaculos_getter or (lambda _: False)
        self._vigia_suportada = self._vigia_ativa = False
        self._seq_vigia = 0
        self._expressao_suportada = False
        self._seq_expressao = 0
        self._ultimo_ack_expressao = float("-inf")
        self._erro_expressao = "nao_negociado"
        self._ultima_expressao: tuple[int, int, int] = (0, 0, 0)
        self._duracao_expressao_ms = 0
        self._atencao_anterior = False
        self._intencao_visual: tuple[str, str, int] | None = None
        self.porta = porta.strip()
        self.autodetectar = bool(autodetectar and not self.porta)
        self.listar_portas = listar_portas
        self._porta_ativa = ""
        self.abrir_serial = abrir_serial
        self._config_ble_path = Path(config_ble_path) if config_ble_path is not None else None
        self.abrir_ble = abrir_ble
        self.abrir_tcp = abrir_tcp
        self.rede_local = rede_local
        self.identidade_usb_getter = identidade_usb_getter or (lambda: {})
        self._pareamento_usb: dict[str, str] = {}
        self._identidade_usb_verificada = False
        self._config_wifi_path = Path(config_wifi_path) if config_wifi_path is not None else None
        self._wifi_alternativo_path = Path(wifi_alternativo_path) if wifi_alternativo_path is not None else None
        self._config_wifi: ConfiguracaoCorpoWifi | None = None
        self._erro_wifi = ""
        if self._config_wifi_path is not None:
            self.autodetectar = False
            self.porta = ""
            self._ler_config_wifi()
        self.publicar_diagnostico = publicar_diagnostico
        self.relatar_falha = relatar_falha
        self.monotonic = monotonic
        self._lock = threading.RLock()
        self._serial: Any = None
        self._rx = bytearray()
        self._sessao = ""
        self._seq = 0
        self._ultimo_ack = float("-inf")
        self._confirmado: tuple[int, int, int] | None = None
        self._hack_suportado = False
        self._seq_atividade = 0
        self._ultimo_ack_hack = float("-inf")
        self._hack_confirmado = False
        self._erro_hack = "nao_negociado"
        self._glitch_suportado = False
        self._seq_glitch = 0
        self._ultimo_ack_glitch = float("-inf")
        self._ultima_falha_consumida = 0  # Não reexecuta eventos numa nova conexão.
        self._erro_glitch = "nao_negociado"
        self._som_suportado = False
        self._som_envio_suportado = False
        self._seq_som = 0
        self._acordar_som_pendente = True
        self._ultima_emocao_sonora: tuple[int, int] = (0, 1)
        self._eventos_som_consumidos = {"sucesso": 0, "falha": 0, "envio": 0}
        self._resultados_som_pendentes: dict[str, tuple[int, float]] = {}
        self._ultimo_envio_som = float("-inf")
        self._ultimo_ack_som = float("-inf")
        self._erro_som = "nao_negociado"
        self._motor_suportado = False
        self._limite_motor_ms = 500
        self._rampa_suportada = False
        self._rota_viva_suportada = False
        self._rota_viva_longa = False
        self._rota_curiosa = False
        self._rota_continua = False
        self._seq_motor = self._seq_parada = 0
        self._motor_cancelar: threading.Event | None = None
        # O executor da marcha possui o canal durante o lease. O supervisor
        # nao disputa o lock com lotes longos de efeitos/consultas.
        self._rota_loop_ativo = False
        self._motor_em_pulso = self._motor_parada_solicitada = False
        self._motor_pwm_confirmado = self._motor_parada_confirmada = False
        self._erro_motor = "nao_negociado"
        self._sensores_suportados = False
        self._seq_sensores = 0
        self._sensores: dict[str, Any] = {}
        self._protecao: dict[str, Any] = {}
        self._sensores_em = float("-inf")
        self._imu_suportada = False
        self._imu: dict[str, Any] = {}
        self._imu_em = float("-inf")
        self._seq_imu = 0
        self._giro_resultado: dict[str, Any] = {}
        self._risco_motor = ""
        self._saude: dict[str, Any] = {}
        self._saude_em = float("-inf")
        self._saude_suportada: bool | None = None
        self._seq_saude = self._reinicios_observados = 0
        self._ultimo_boot = ""
        self._ultimo_dispositivo = ""
        self._erro = "aguardando_esp32" if self.autodetectar else (
            "porta_nao_configurada" if not self.porta else "aguardando_conexao"
        )
        if self._config_wifi_path is not None:
            self._erro = self._erro_wifi or "aguardando_conexao"
        self._ultima_falha_relatada = ""
        self._falha_publicacao_relatada = False
        self._deve_parar: Callable[[], bool] = lambda: False

    def _ler_config_wifi(self) -> None:
        try:
            self._config_wifi = carregar_configuracao_corpo_wifi(self._config_wifi_path)
            self._erro_wifi = "" if self._config_wifi is not None else "configuracao_wifi_inativa"
        except ConfiguracaoCorpoWifiInvalida:
            self._config_wifi = None
            self._erro_wifi = "configuracao_wifi_invalida"

    def diagnostico(self) -> dict[str, Any]:
        with self._lock:
            recente = self.monotonic() - self._ultimo_ack < 2.5
            hack_recente = self.monotonic() - self._ultimo_ack_hack < 1.2
            virtual = self.porta == "CORPO_VIRTUAL"
            return {
                "configurado": bool(self.porta or self.autodetectar or self._config_wifi_path is not None or self._config_ble_path),
                "conectado": self._serial is not None,
                "sessao": self._sessao,
                "transporte": "simulado" if virtual else "ble" if self._config_ble_path else "tcp" if self._config_wifi_path is not None else "serial",
                "canal_autenticado": self._serial is not None and bool(virtual or self._config_ble_path or self._config_wifi_path),
                "modo_conexao": "bancada_virtual" if virtual else "bluetooth" if self._config_ble_path else "rede" if self._config_wifi_path is not None else "automatico" if self.autodetectar else "manual",
                "selecao_automatica_usb_wifi": self._wifi_alternativo_path is not None,
                "endpoint": (getattr(self._serial, "endpoint", "") or self._config_wifi.endpoint
                             if self._config_wifi is not None else ""),
                "porta_ativa": self._porta_ativa,
                "identidade_usb": {**self._pareamento_usb,
                    "verificada": self._serial is not None and self._identidade_usb_verificada,
                    "autoriza_execucao": False, "prova_autenticidade_criptografica": False},
                "evidencia_recente": recente, "aplicacao_confirmada": recente and not self._erro,
                "estado": "disponivel" if recente and not self._erro else "indisponivel",
                "motivo": self._erro or ("frame_confirmado_pelo_esp" if recente else "ack_expirado"),
                "confirmado": list(self._confirmado) if recente and not self._erro else [],
                "evidencia": "ack_apos_renderizacao", "prova_optica": False,
                "autoriza_execucao": False,
                "sensores": self._diagnostico_sensores(),
                "imu": self._diagnostico_imu(),
                "saude": {**self._saude,"suportado":self._saude_suportada is True,
                    "recente":self._serial is not None and self.monotonic()-self._saude_em<3,
                    "reinicios_observados":self._reinicios_observados},
                "expressao": {
                    "suportado": self._expressao_suportada,
                    "confirmada": recente and not self._erro_expressao and self.monotonic() - self._ultimo_ack_expressao < self._duracao_expressao_ms / 1000,
                    "motivo": self._erro_expressao,
                    "fase": list(self._ultima_expressao),
                    "evidencia": "eack_apos_render", "prova_visual_humana": False,
                    "autoriza_execucao": False,
                },
                "som": {
                    "resultados_pendentes": sorted(self._resultados_som_pendentes),
                    "suportado": self._som_suportado,
                    "envio_suportado": self._som_envio_suportado,
                    "solicitacao_confirmada": recente and not self._erro and not self._erro_som
                        and self.monotonic() - self._ultimo_ack_som < 3,
                    "motivo": self._erro_som or "sequencia_aceita_pelo_firmware",
                    "prova_auditiva": False, "autoriza_execucao": False,
                    "confirma_efeito_da_acao": False,
                },
                "hack": {
                    "suportado": self._hack_suportado,
                    "aplicacao_confirmada": hack_recente and not self._erro_hack and not self._erro,
                    "ativo": self._hack_confirmado if hack_recente and not self._erro_hack and not self._erro else False,
                    "motivo": self._erro_hack or ("overlay_confirmado_pelo_esp" if hack_recente else "ack_expirado"),
                    "evidencia": "ack_apos_renderizacao", "prova_optica": False,
                    "autoriza_execucao": False, "confirma_efeito_da_acao": False,
                },
                "glitch": {
                    "suportado": self._glitch_suportado,
                    "aplicacao_confirmada": self.monotonic() - self._ultimo_ack_glitch < 0.9 and not self._erro_glitch and not self._erro,
                    "motivo": self._erro_glitch or "glitch_confirmado_pelo_esp",
                    "evidencia": "ack_apos_renderizacao", "prova_optica": False,
                    "autoriza_execucao": False, "confirma_efeito_da_acao": False,
                },
                "motor": {
                    "rampa_suportada": self._rampa_suportada,
                    "rota_viva_suportada": self._rota_viva_suportada,
                    "rota_viva_longa": self._rota_viva_longa,
                    "rota_curiosa": self._rota_curiosa,
                    "rota_continua": self._rota_continua,
                    "pwm_maximo": self._pwm_maximo_motor,
                    "pwm_minimo": self._pwm_minimo_motor,
                    "duracao_maxima_ms": self._limite_motor_ms,
                    "suportado": self._motor_suportado,
                    "disponivel": self._motor_suportado and recente and not self._erro,
                    "aplicacao_pwm_confirmada": self._motor_pwm_confirmado,
                    "parada_confirmada": self._motor_parada_confirmada,
                    "em_andamento": self._motor_cancelar is not None or (
                        self.monotonic()-self._sensores_em<.5 and self._protecao.get("reflexo_ativo") is True),
                    "motivo": self._erro_motor,
                    "evidencia": "negociacao_firmware_e_receipts_correlacionados",
                    "prova_rotacao": False, "prova_parada_fisica": False,
                    "autoriza_execucao": False,
                },
            }

    def _publicar(self) -> None:
        try:
            if self.publicar_diagnostico:
                self.publicar_diagnostico(self.diagnostico())
            self._falha_publicacao_relatada = False
        except Exception as erro:
            # Observabilidade não substitui o receipt nem interrompe o corpo.
            if not self._falha_publicacao_relatada and self.relatar_falha:
                try:
                    self.relatar_falha("rosto_oled", "publicacao_diagnostico", erro=erro)
                except Exception:
                    pass
            self._falha_publicacao_relatada = True

    def _escrever(self, linha: str) -> None:
        dados = (linha + "\n").encode("ascii")
        if self._serial.write(dados) != len(dados):
            raise ConnectionError("escrita_serial_parcial")

    def _esperar(self, esperado: str, timeout: float, *, reenviar: str = "", opcional: bool = False,
                 cancelar: Callable[[], bool] | None = None, durante_encerramento: bool = False,
                 capturar: Callable[[str], bool] | None = None) -> bool:
        prazo = self.monotonic() + timeout
        proximo_envio = self.monotonic() + 0.5
        while self.monotonic() < prazo:
            if cancelar is not None and cancelar():
                return False
            if self._deve_parar() and not durante_encerramento:
                raise InterruptedError("encerramento_solicitado")
            if reenviar and self.monotonic() >= proximo_envio:
                self._escrever(reenviar)
                proximo_envio = self.monotonic() + 0.5
            # pySerial espera completar a quantidade pedida ou vencer o
            # timeout. Um receipt curto já disponível deve ser lido inteiro
            # sem esperar pelos bytes que não fazem parte dele.
            disponiveis = getattr(self._serial, "in_waiting", None)
            quantidade = min(128, max(1, disponiveis)) if isinstance(disponiveis, int) else 128
            self._rx.extend(self._serial.read(quantidade))
            if len(self._rx) > 2048:
                raise ConnectionError("recepcao_serial_excessiva")
            while b"\n" in self._rx:
                linha, _, resto = self._rx.partition(b"\n")
                self._rx = bytearray(resto)
                recebida = linha.rstrip(b"\r").decode("ascii", errors="replace")
                if recebida.startswith("TURNEND "):
                    p = recebida.split()
                    if (len(p) == 6 and p[:3] == ["TURNEND", "1", self._sessao]
                            and p[3] == str(self._seq_motor) and self._motor_em_pulso
                            and p[4] in {"ALVO", "INTERROMPIDO", "IMU_OU_SESSAO", "PROTECAO", "SENTIDO_DIVERGENTE",
                                         "TEMPO_LIMITE", "SEM_ROTACAO", "SATURACAO", "ULTRAPASSOU"}):
                        try:
                            centesimos = int(p[5])
                            if abs(centesimos) <= 360000:
                                self._giro_resultado = {"resultado": p[4], "rotacao_graus": centesimos / 100,
                                                       "sessao": p[2], "sequencia": int(p[3])}
                        except ValueError:
                            pass
                if (recebida=="BOOT 1 LAYLAY_ROSTO" and self._confirmado is not None
                    and not esperado.startswith("READY ")):
                    # O boot invalida imediatamente o receipt anterior, mesmo
                    # quando a porta USB continua aberta e o ACK era recente.
                    self._ultimo_ack=float("-inf")
                    self._vigia_ativa=False
                    if self._motor_cancelar is not None:
                        self._motor_cancelar.set()
                    raise ConnectionError("boot_observado_no_esp")
                if recebida.startswith("HAZARD "):
                    p = recebida.split()
                    if (len(p) == 6 and p[:3] == ["HAZARD", "1", self._sessao]
                        and p[3].isdecimal() and p[4].isdecimal()
                        and p[5] in RISCOS | {"AGUARDANDO_ESTABILIDADE"}
                        and int(p[3]) == self._seq_motor and self._motor_em_pulso):
                        self._risco_motor = p[5]
                        if esperado.startswith(("MACK ", "TURNACK ", "TURNPWM ")):
                            return False
                if capturar is not None and capturar(recebida):
                    return True
                if recebida == esperado:
                    return True
                if esperado.startswith("SOUNDACK ") and recebida.startswith("ERROR 1 SOM_"):
                    if opcional:
                        self._erro_som = recebida
                        return False
                    raise ConnectionError(recebida)
                if opcional and recebida == "ERROR 1 PACOTE_INVALIDO":
                    return False
        if opcional:
            return False
        raise TimeoutError("sem_confirmacao_do_esp")

    def _diagnostico_sensores(self) -> dict[str, Any]:
        idade = max(0, int((self.monotonic() - self._sensores_em) * 1000)) if self._sensores else 4294967295
        recente = self._serial is not None and idade <= 500
        leituras = {}
        for nome, s in self._sensores.items():
            idade_total = min(4294967295, s["idade_ms"] + idade)
            expirada = idade_total > 300 and s["estado"] != "DESATIVADA"
            leituras[nome] = {**s, "idade_ms": idade_total,
                "estado_esp": s["estado"], "idade_esp_ms": s["idade_ms"], "mm_esp": s["mm"],
                "estado": "EXPIRADA" if expirada else s["estado"],
                "mm": None if expirada else s["mm"]}
        return {"suportado": self._sensores_suportados, "recente": recente,
            "recebida_em_monotonic": self._sensores_em if self._sensores else None,
            "consulta_id": self._seq_sensores,
            "alerta_suportado": self._vigia_suportada, "busca_renovada": self._vigia_ativa,
            "leituras": leituras, "protecao": {**self._protecao, "recente": recente},
            "origem": "owner_usb_dist_guard", "autoriza_execucao": False}

    def _diagnostico_imu(self) -> dict[str, Any]:
        idade_host = max(0, int((self.monotonic() - self._imu_em) * 1000)) if self._imu else 4294967295
        recente = self._serial is not None and idade_host < 750 and self._imu.get("estado") == "PRONTA"
        return {**self._imu, "consulta_id": self._seq_imu, "suportado": self._imu_suportada, "recente": recente,
                "idade_host_ms": idade_host, "autoriza_execucao": False,
                "bloqueio_manuseio": self._imu_suportada and (not recente or self._imu.get("manuseio") != "ESTAVEL")}

    def _consultar_imu(self) -> None:
        if not self._imu_suportada:
            return
        self._seq_imu += 1
        seq = self._seq_imu
        dados: dict[str, Any] = {}
        def capturar(linha: str) -> bool:
            if not linha.startswith(f"IMU 1 {seq} "):
                return False
            dados.update(interpretar_imu(linha, seq))
            return True
        self._escrever(f"IMU 1 {seq}")
        self._esperar("", .25, capturar=capturar)
        self._imu, self._imu_em = dados, self.monotonic()

    def _consultar_sensores(self) -> None:
        if not self._sensores_suportados:
            return
        self._seq_sensores += 1
        seq = self._seq_sensores
        dados: dict[str, Any] = {}
        def distancia(linha: str) -> bool:
            if not linha.startswith(f"DIST 1 {seq} "):
                return False
            dados.update(interpretar_linha_distancia(linha, seq))
            return True
        self._escrever(f"DIST 1 {seq}")
        self._esperar("", .35, capturar=distancia)
        distancia_recebida_em = self.monotonic()
        protecao: dict[str, Any] = {}
        def guarda(linha: str) -> bool:
            if not linha.startswith(f"GUARD 1 {seq} "):
                return False
            protecao.update(interpretar_linha_protecao(linha, seq, self._sessao))
            return True
        self._escrever(f"GUARD 1 {seq}")
        self._esperar("", .35, capturar=guarda)
        self._sensores, self._protecao = dados, protecao
        self._sensores_em = distancia_recebida_em

    def _sincronizar_vigia(self) -> None:
        if not self._vigia_suportada:
            return
        try:
            ativa = (not self._deve_parar() and self.busca_obstaculos_getter(self._sessao) is True
                     and not self._diagnostico_imu()["bloqueio_manuseio"])
        except Exception:
            ativa = False
        self._seq_vigia += 1
        campos = f"{self._sessao} {self._seq_vigia} {int(ativa)}"
        self._escrever(f"SENTRY 1 {campos} 1200")
        self._vigia_ativa = self._esperar(f"SENTRYACK 1 {campos}",.3,opcional=True) and ativa

    def _ler_saude(self) -> dict[str, Any]:
        self._seq_saude += 1
        seq = self._seq_saude
        dados: dict[str, Any] = {}
        def receber(linha: str) -> bool:
            if not linha.startswith(f"HEALTH 1 {seq} "):
                return False
            dados.update(interpretar_saude(linha, seq))
            dados["consulta_id"] = seq
            return True
        self._escrever(f"HEALTH 1 {seq}")
        return dados if self._esperar("", .3, opcional=True, capturar=receber) else {}

    def _selecionar_usb_pareado(self) -> None:
        """Sonda só HEALTH. Uma identidade ambígua/ausente não recebe HELLO/FACE."""
        candidatas = (self.porta,) if self.porta else tuple(sorted(set(self.listar_portas())))
        if len(candidatas) > 16:
            raise ConnectionError("muitas_portas_esp32")
        escolhida = None
        try:
            for porta in candidatas:
                if self._deve_parar():
                    raise InterruptedError("encerramento_solicitado")
                self._rx.clear()
                try:
                    try:
                        self._serial = self.abrir_serial(porta)
                        dados = self._ler_saude()
                    except InterruptedError:
                        raise
                    except (OSError, TimeoutError, ValueError):
                        # Porta ocupada, firmware antigo ou receipt inválido não são outro corpo.
                        dados = {}
                    if dados.get("dispositivo") == self._pareamento_usb["dispositivo"]:
                        if escolhida is not None:
                            raise ConnectionError("identidade_usb_ambigua")
                        escolhida = (self._serial, porta)
                        self._serial = None
                finally:
                    if self._serial is not None:
                        self._serial.close()
                        self._serial = None
            if escolhida is None:
                raise ConnectionError("corpo_pareado_nao_encontrado")
            self._serial, self._porta_ativa = escolhida
            self._rx.clear()
            self._identidade_usb_verificada = True
        except Exception:
            if escolhida is not None:
                escolhida[0].close()
            raise

    def _consultar_saude(self) -> None:
        if ((not self._vigia_suportada and not self._pareamento_usb) or self._saude_suportada is False
            or self.monotonic()-self._saude_em<2):
            return
        dados = self._ler_saude()
        if dados:
            if self._pareamento_usb and dados["dispositivo"] != self._pareamento_usb["dispositivo"]:
                raise ConnectionError("identidade_usb_divergente")
            if (self._ultimo_boot and self._ultimo_dispositivo==dados["dispositivo"]
                and self._ultimo_boot!=dados["boot"]):
                self._reinicios_observados+=1
            self._ultimo_boot=dados["boot"]
            self._ultimo_dispositivo=dados["dispositivo"]
            self._saude,self._saude_em,self._saude_suportada=dados,self.monotonic(),True
        elif self._saude_suportada is None:
            if self._config_wifi_path is None and self._pareamento_usb:
                raise ConnectionError("identidade_usb_sem_confirmacao")
            self._saude_suportada=False

    def _sincronizar_atividade(self) -> None:
        if not self._hack_suportado:
            return
        # A saída só lê o owner observado; planos e textos não entram na serial.
        try:
            ativo = int(projetar_atividade_operacional(self.atividade_getter(), agora=self.monotonic()))
        except Exception:
            ativo = 0
        self._seq_atividade += 1
        campos = f"{self._sessao} {self._seq_atividade} {ativo}"
        self._escrever(f"ACTIVITY 1 {campos} 1200")
        if self._esperar(f"AACK 1 {campos}", 0.3, opcional=True):
            self._ultimo_ack_hack = self.monotonic()
            self._hack_confirmado = bool(ativo)
            self._erro_hack = ""
        else:
            # A falha deste overlay não invalida um FACE recém-confirmado.
            self._ultimo_ack_hack = float("-inf")
            self._erro_hack = "sem_confirmacao_da_atividade"

    def _sincronizar_falha(self) -> None:
        if not self._glitch_suportado:
            return
        try:
            falha = projetar_falha_operacional(self.atividade_getter(), agora=self.monotonic())
        except Exception:
            return
        if falha is None or falha[0] <= self._ultima_falha_consumida:
            return
        # Consome antes do envio: uma resposta perdida não autoriza replay.
        self._ultima_falha_consumida = falha[0]
        self._seq_glitch += 1
        campos = f"{self._sessao} {self._seq_glitch} 900"
        self._escrever(f"GLITCH 1 {campos}")
        if self._esperar(f"GACK 1 {campos}", 0.3, opcional=True):
            self._ultimo_ack_glitch = self.monotonic()
            self._erro_glitch = ""
        else:
            self._ultimo_ack_glitch = float("-inf")
            self._erro_glitch = "sem_confirmacao_glitch"

    def _descartar_resultados_som(self) -> None:
        for nome, (identidade, _) in self._resultados_som_pendentes.items():
            self._eventos_som_consumidos[nome] = max(self._eventos_som_consumidos.get(nome, 0), identidade)
        self._resultados_som_pendentes.clear()

    def _sincronizar_som(self, rosto: tuple[int, int, int], *, pela_coreografia: bool = False) -> None:
        """Resultados atuais aguardam o intervalo; nenhuma tentativa é repetida."""
        if not self._som_suportado:
            return
        agora = self.monotonic()
        tipo: int | None = None
        try:
            modo = self.companhia_getter()
            atividade = self.atividade_getter()
            falha_atual = projetar_falha_operacional(atividade, agora=agora)
            for nome, projetor, codigo in (("envio", projetar_envio_operacional, 8),
                                           ("sucesso", projetar_sucesso_operacional, 1),
                                           ("falha", projetar_falha_operacional, 2)):
                if nome == "envio" and not self._som_envio_suportado:
                    continue
                evento = projetor(atividade, agora=agora)
                if evento and evento[0] > self._eventos_som_consumidos.get(nome, 0):
                    pendente = self._resultados_som_pendentes.get(nome)
                    if pendente is None or evento[0] > pendente[0]:
                        # Apenas ocorrências admitidas ainda frescas pelo owner.
                        # Um por tipo, prazo fixo; amostrar não o renova.
                        self._resultados_som_pendentes[nome] = (evento[0], agora + 2.5)
                pendente = self._resultados_som_pendentes.get(nome)
                if pendente and (agora >= pendente[1] or atividade.get("origem") != "atividade_operacional_observada"):
                    self._eventos_som_consumidos[nome] = max(self._eventos_som_consumidos[nome], pendente[0])
                    del self._resultados_som_pendentes[nome]
                elif pendente:
                    tipo = codigo  # Falha prevalece no conjunto acumulado.
            if (tipo is None and not pela_coreografia and not self._acordar_som_pendente and self._expressao_suportada
                    and modo.get("ativa") is True and modo.get("perfil_corporal") == "rodas_suspensas"
                    and not falha_atual):
                return  # Só o detalhe emocional aguarda a fase expressiva.
            pose = rosto[:2]
            if tipo is None and pose != self._ultima_emocao_sonora and pose[0] and pose[1] >= 2:
                tipo = {1: 3, 2: 4, 3: 5, 4: 5, 5: 7, 6: 6, 7: 3}.get(pose[0])
            self._ultima_emocao_sonora = pose
            acordando = self._acordar_som_pendente
            if acordando:
                self._acordar_som_pendente = False
                tipo = 0
            if tipo is None or agora - self._ultimo_envio_som < 2:
                return
            if not acordando and tipo in {1, 2, 8}:
                self._descartar_resultados_som()
            self._ultimo_envio_som = agora  # Consome antes do envio; ACK perdido não toca de novo.
            self._seq_som += 1
            campos = f"{self._sessao} {self._seq_som} {tipo}"
            self._escrever(f"SOUND 1 {campos}")
            self._erro_som = "aguardando_confirmacao_som"
            if self._esperar(f"SOUNDACK 1 {campos}", .3, opcional=True):
                self._ultimo_ack_som = self.monotonic()
                self._erro_som = ""
            elif not self._erro_som.startswith("ERROR 1 SOM_"):
                self._erro_som = "sem_confirmacao_som"
        except Exception as erro:
            self._erro_som = type(erro).__name__
        # Expressão sonora degradada não muda o receipt da ação nem o FACE.

    def expressar_gesto(self, estilo: int, fase: int, lado: int, duracao_ms: int, *,
                       validar_inicio: Callable[[], bool] | None = None,
                       tocar_som: bool = False) -> dict[str, Any]:
        """Detalhe visual temporário, confirmado após render; nunca concede motor."""
        if (any(type(v) is not int for v in (estilo, fase, lado, duracao_ms))
                or not 0 <= estilo <= 10 or not 0 <= fase <= 3 or lado not in {-1, 0, 1}
                or not 50 <= duracao_ms <= 6000):
            return {"ok": False, "motivo": "expressao_invalida"}
        with self._lock:
            if (not self._expressao_suportada or not self.diagnostico()["aplicacao_confirmada"]
                    or (validar_inicio is not None and not validar_inicio())):
                return {"ok": False, "motivo": "expressao_sem_sessao_ou_causa"}
            self._seq_expressao += 1
            campos = f"{self._sessao} {self._seq_expressao} {estilo} {fase} {lado} {duracao_ms}"
            self._erro_expressao = "aguardando_render"
            try:
                self._escrever(f"EXPR 1 {campos}")
                ok = self._esperar(f"EACK 1 {campos}", .35, opcional=True)
                if ok:
                    self._ultimo_ack_expressao = self.monotonic()
                    self._ultima_expressao = (estilo, fase, lado)
                    self._duracao_expressao_ms = duracao_ms
                self._erro_expressao = "" if ok else "sem_confirmacao_expressao"
                if ok and tocar_som:
                    self._sincronizar_som(self._confirmado or (0, 1, 0), pela_coreografia=True)
                return {"ok": ok, "confirmado": ok, "evidencia": "eack_render" if ok else "",
                        "motivo": self._erro_expressao, "prova_visual_humana": False}
            except Exception as erro:
                self._erro_expressao = type(erro).__name__
                return {"ok": False, "motivo": self._erro_expressao}

    def _sincronizar_presenca(self) -> None:
        if not self._expressao_suportada:
            return
        from mente_laylay.integracao.politicas_composicao import construir_estado_visual
        try:
            c = self.estado_getter()
            visual = construir_estado_visual(conversa_get=lambda k, p=None: c.get(k, p), plano_get=lambda: {})
            atenta = not visual["speaking"] and (self.interacao_getter() is True
                or visual["activity"] in {"listening", "thinking", "executing"})
        except Exception:
            atenta = True
        if self._sincronizar_intencao_quieta(atenta):
            return
        if atenta:
            self.expressar_gesto(9, 3, 0, 1200)
        elif self._atencao_anterior and self._ultima_expressao[:2] == (9, 3):
            self.expressar_gesto(0, 2, 0, 900)
        self._atencao_anterior = atenta

    def _sincronizar_intencao_quieta(self, atenta: bool) -> bool:
        try:
            modo = self.companhia_getter()
        except Exception:
            self._intencao_visual = None
            return False
        intencao = modo.get("intencao") or {}
        if (modo.get("ativa") is not True or modo.get("perfil_corporal") != "exploracao_chao"
                or intencao.get("sessao") != self._sessao or intencao.get("fase") != "observando"):
            self._intencao_visual = None
            return False
        nome = "atenta" if atenta else intencao.get("nome")
        emocao = intencao.get("emocao")
        estilo_emocional = emocao if type(emocao) is int and 1 <= emocao <= 8 else 0
        gesto = {
            "curiosa": (10, 1, 1, 1400), "observar": (10, 1, -1, 1000),
            "atenta": (9, 3, 0, 1200), "recompor": (0, 2, 0, 900),
            "comemorar": (1, 1, 0, 1400), "reagir_falha": (4, 1, 0, 1100),
            "expressar": (estilo_emocional, 1, 0, 1200), "interagir": (0, 1, 0, 900),
        }.get(nome)
        if gesto is None:
            self._intencao_visual = None
            return False
        sensores = self._diagnostico_sensores()
        protecao = sensores.get("protecao") or {}
        if (protecao.get("reflexo_ativo") or protecao.get("risco", "NENHUM") != "NENHUM"
                or self._diagnostico_imu()["bloqueio_manuseio"]):
            self._intencao_visual = None
            return True
        chave = (self._sessao, nome, gesto[0])
        if chave != self._intencao_visual:
            self._intencao_visual = chave
            self.expressar_gesto(*gesto)
        self._atencao_anterior = atenta
        return True

    def _selecionar_canal_automatico(self) -> None:
        """Escolhe na reconexão; canal ativo não é trocado nem ganha replay."""
        self._config_wifi_path = None
        self._config_wifi = None
        self._pareamento_usb = validar_identidade_corpo_usb(self.identidade_usb_getter())
        if self._pareamento_usb:
            try:
                self._selecionar_usb_pareado()
            except ConnectionError as erro:
                if str(erro) != "corpo_pareado_nao_encontrado":
                    raise
        else:
            candidatas = self.listar_portas()
            if len(candidatas) > 1:
                raise ConnectionError("multiplos_esp32")
            if candidatas:
                self._serial = self.abrir_serial(candidatas[0])
                self._porta_ativa = candidatas[0]
        if self._serial is None:
            self._config_wifi_path = self._wifi_alternativo_path

    def _face_essencial_rota(self) -> None:
        # FACE mantem a sessao, mas nao renova autorizacao de tracao.
        rosto = projetar_rosto(self.estado_getter())
        self._seq += 1
        campos = f"{self._sessao} {self._seq} {rosto[0]} {rosto[1]} {rosto[2]}"
        self._escrever(f"FACE 1 {campos} 3500")
        self._esperar(f"ACK 1 {campos}", .7)
        self._confirmado = rosto
        self._ultimo_ack = self.monotonic()
        self._erro = ""

    def sincronizar(self) -> bool:
        """Uma amostra atual e um receipt correlacionado; nenhuma fila histórica."""
        if not (self.porta or self.autodetectar or self._config_wifi_path or self._config_ble_path):
            return False
        with self._lock:
            if self._rota_loop_ativo:
                # O owner da rota envia FACE/sensores/IMU/SENTRY em rodizio.
                # Nao acumular um lote de I/O atras de RKEEP.
                return self._serial is not None and not self._erro
            try:
                if self._serial is None:
                    if self._wifi_alternativo_path is not None:
                        self._selecionar_canal_automatico()
                    porta = self._porta_ativa or self.porta
                    if self._config_ble_path:
                        config = carregar_configuracao_corpo_wifi(self._config_ble_path)
                        if config is None:
                            raise ConnectionError("pareamento_ble_ausente")
                        porta = "BLE"
                        self._serial = self.abrir_ble(config.token)
                        pareamento = validar_identidade_corpo_usb(self.identidade_usb_getter())
                        if pareamento and self._ler_saude().get("dispositivo") != pareamento["dispositivo"]:
                            raise ConnectionError("identidade_ble_divergente")
                    elif self._config_wifi_path is not None:
                        self._ler_config_wifi()
                        if self._erro_wifi:
                            self._erro = self._erro_wifi
                            self._publicar()
                            return False
                        try:
                            self._serial = self.abrir_tcp(self._config_wifi)
                        except ConexaoCorpoIndisponivel:
                            if self.rede_local is None:
                                raise
                            self.rede_local.preparar(self._config_wifi)
                            self._serial = self.abrir_tcp(self._config_wifi)
                        self._pareamento_usb = validar_identidade_corpo_usb(self.identidade_usb_getter())
                        if self._pareamento_usb:
                            dados = self._ler_saude()
                            if dados.get("dispositivo") != self._pareamento_usb["dispositivo"]:
                                raise ConnectionError("identidade_tcp_divergente")
                        porta = getattr(self._serial, "endpoint", "") or self._config_wifi.endpoint
                    elif self._serial is None:
                        self._identidade_usb_verificada = False
                        self._pareamento_usb = validar_identidade_corpo_usb(self.identidade_usb_getter())
                        if self._pareamento_usb:
                            self._selecionar_usb_pareado()
                    if self._serial is None and self._config_wifi_path is None and self.autodetectar:
                        candidatas = self.listar_portas()
                        if len(candidatas) != 1:
                            self._erro = "multiplos_esp32" if candidatas else "aguardando_esp32"
                            self._publicar()
                            return False
                        porta = candidatas[0]
                    if self._config_wifi_path is None and self._serial is None:
                        self._serial = self.abrir_serial(porta)
                    if not self._identidade_usb_verificada:
                        self._porta_ativa = porta
                if self.monotonic() - self._ultimo_ack >= 2.5:
                    # A placa dorme e invalida a sessão após TTL. Uma pausa no
                    # supervisor precisa renovar antes de enviar a amostra atual.
                    if self._motor_em_pulso and self._motor_cancelar is not None:
                        self._motor_cancelar.set()
                    self._ultimo_ack = float("-inf")
                    self._sessao = secrets.token_hex(4)
                    self._descartar_resultados_som()
                    self._seq = 0
                    self._seq_atividade = 0
                    self._seq_glitch = self._seq_motor = self._seq_parada = 0
                    self._seq_som = 0
                    self._seq_expressao = 0
                    self._sensores_suportados = False
                    self._vigia_suportada = self._vigia_ativa = False
                    self._seq_vigia = 0
                    self._saude_suportada=None
                    self._saude_em=float("-inf")
                    self._sensores, self._protecao = {}, {}
                    self._sensores_em = float("-inf")
                    self._imu_suportada = False
                    self._imu, self._imu_em = {}, float("-inf")
                    self._atencao_anterior = False
                    self._ultimo_ack_hack = float("-inf")
                    self._hack_suportado = False
                    self._rx.clear()
                    hello = f"HELLO 1 {self._sessao}"
                    self._escrever(hello)
                    self._esperar(f"READY 1 {self._sessao} SSD1306 128 64", 3.0, reenviar=hello)
                    if self._config_wifi_path is None and self._pareamento_usb:
                        atual = self._ler_saude()
                        if atual.get("dispositivo") != self._pareamento_usb["dispositivo"]:
                            raise ConnectionError("identidade_usb_divergente")
                    self._escrever(f"CAPS 1 {self._sessao}")
                    self._hack_suportado = self._esperar(f"CAPS 1 {self._sessao} HACK1", 0.3, opcional=True)
                    self._erro_hack = "aguardando_ack" if self._hack_suportado else "firmware_sem_hack"
                    self._escrever(f"GCAPS 1 {self._sessao}")
                    self._glitch_suportado = self._esperar(f"GCAPS 1 {self._sessao} GLITCH1", 0.3, opcional=True)
                    self._erro_glitch = "aguardando_falha" if self._glitch_suportado else "firmware_sem_glitch"
                    self._escrever(f"MCAPS 1 {self._sessao}")
                    self._motor_suportado = self._esperar(f"MCAPS 1 {self._sessao} MOTOR1", 0.3, opcional=True)
                    self._erro_motor = "" if self._motor_suportado else "firmware_sem_motor"
                    self._escrever(f"LCAPS 1 {self._sessao}")
                    self._limite_motor_ms = 5000 if self._esperar(f"LCAPS 1 {self._sessao} LONGO1", .3, opcional=True) else 500
                    self._escrever(f"SCAPS 1 {self._sessao}")
                    self._som_suportado = self._esperar(f"SCAPS 1 {self._sessao} SOM1", .3, opcional=True)
                    if self._som_suportado:
                        self._escrever(f"SENCAPS 1 {self._sessao}")
                        self._som_envio_suportado = self._esperar(f"SENCAPS 1 {self._sessao} ENVIO1", .3, opcional=True)
                    self._erro_som = "aguardando_evento" if self._som_suportado else "firmware_sem_som"
                    self._escrever(f"ECAPS 1 {self._sessao}")
                    self._expressao_suportada = self._esperar(f"ECAPS 1 {self._sessao} OLHOS2", .3, opcional=True)
                    self._erro_expressao = "aguardando_evento" if self._expressao_suportada else "firmware_sem_expressao"
                    self._escrever(f"RCAPS 1 {self._sessao}")
                    self._rampa_suportada = self._esperar(f"RCAPS 1 {self._sessao} RAMPA1", .3, opcional=True)
                    self._escrever(f"ROCAPS 1 {self._sessao}")
                    self._rota_viva_suportada = self._esperar(f"ROCAPS 1 {self._sessao} ROTA1", .3, opcional=True)
                    if self._rota_viva_suportada:
                        self._escrever(f"RLCAPS 1 {self._sessao}")
                        self._rota_viva_longa = self._esperar(f"RLCAPS 1 {self._sessao} LONGAROTA1", .3, opcional=True)
                        if self._rota_viva_longa:
                            self._escrever(f"RVCAPS 1 {self._sessao}")
                            self._rota_curiosa = self._esperar(f"RVCAPS 1 {self._sessao} CURIOSA1", .3, opcional=True)
                            if self._rota_curiosa:
                                self._escrever(f"RCCAPS 1 {self._sessao}")
                                self._rota_continua = self._esperar(f"RCCAPS 1 {self._sessao} CONTINUA1", .3, opcional=True)
                    self._escrever(f"DCAPS 1 {self._sessao}")
                    self._sensores_suportados = self._esperar(f"DCAPS 1 {self._sessao} SENSORES2", .3, opcional=True)
                    if self._sensores_suportados:
                        self._escrever(f"PCAPS 1 {self._sessao}")
                        self._vigia_suportada = self._esperar(f"PCAPS 1 {self._sessao} VIGIA1",.3,opcional=True)
                    self._escrever(f"ICAPS 1 {self._sessao}")
                    self._imu_suportada = self._esperar(f"ICAPS 1 {self._sessao} IMU1",.3,opcional=True)
                # Amostra depois do handshake: a mente pode ter mudado durante o boot.
                rosto = projetar_rosto(self.estado_getter())
                self._seq += 1
                campos = f"{self._sessao} {self._seq} {rosto[0]} {rosto[1]} {rosto[2]}"
                self._erro = "aguardando_ack"
                self._escrever(f"FACE 1 {campos} 3500")
                self._esperar(f"ACK 1 {campos}", 1.0)
                self._confirmado = rosto
                self._ultimo_ack = self.monotonic()
                self._erro = ""
                self._consultar_saude()
                self._consultar_imu()
                self._consultar_sensores()
                # A concessão da vigia pode depender da distância válida
                # deste ciclo. No TCP a amostra anterior já pode ter vencido.
                self._sincronizar_vigia()
                self._sincronizar_atividade()
                self._sincronizar_falha()
                self._sincronizar_presenca()
                self._sincronizar_som(rosto)
                if self._sensores_consulta_rapida_ativos():
                    # O render e os overlays aguardam o OLED físico. Atualizar
                    # também depois deles evita somar essa espera ao próximo FACE.
                    self._consultar_sensores()
                self._ultima_falha_relatada = ""
            except Exception as erro:
                if isinstance(erro, InterruptedError) and self._deve_parar():
                    # O shutdown pode chegar dentro de FACE/ACTIVITY. Preservar
                    # a porta até STOP e GOODNIGHT, sem abrir outra sessão.
                    self.encerrar()
                    return False
                self._erro = type(erro).__name__ + ":" + str(erro)[:100]
                self._ultimo_ack = float("-inf")
                self._fechar()
                if self.relatar_falha and not self._deve_parar() and self._erro != self._ultima_falha_relatada:
                    canal = "ble" if self._config_ble_path else "tcp" if self._config_wifi_path is not None else "serial"
                    self.relatar_falha("rosto_oled", "sincronizacao_" + canal, erro=erro,
                                       classe="degradacao", impacto="rosto", fallback="rosto_local_dormindo")
                    self._ultima_falha_relatada = self._erro
                self._publicar()
                return False
            self._publicar()
            return True

    def _fechar(self) -> None:
        self._descartar_resultados_som()
        if self._motor_cancelar is not None:
            self._motor_cancelar.set()
            if self._serial is not None:
                try:
                    self._escrever("STOP")  # Corte adicional; sem promover envio a receipt.
                except Exception:
                    pass
        dispositivo, self._serial = self._serial, None
        self._identidade_usb_verificada = False
        self._sessao = ""
        self._ultimo_ack = float("-inf")
        self._confirmado = None
        self._porta_ativa = ""
        self._hack_suportado = False
        self._ultimo_ack_hack = float("-inf")
        self._hack_confirmado = False
        self._erro_hack = "desconectado"
        self._motor_suportado = self._glitch_suportado = False
        self._limite_motor_ms = 500
        self._rampa_suportada = False
        self._rota_viva_suportada = False
        self._rota_viva_longa = False
        self._rota_curiosa = False
        self._rota_continua = False
        self._sensores_suportados = False
        self._imu_suportada = False
        self._imu, self._imu_em = {}, float("-inf")
        self._vigia_suportada = self._vigia_ativa = False
        self._sensores, self._protecao = {}, {}
        self._sensores_em = float("-inf")
        self._ultimo_ack_glitch = float("-inf")
        self._motor_pwm_confirmado = self._motor_parada_confirmada = False
        self._erro_motor = self._erro_glitch = "desconectado"
        self._som_suportado = False
        self._som_envio_suportado = False
        self._expressao_suportada = False
        self._erro_expressao = "desconectado"
        self._ultimo_ack_som = float("-inf")
        self._erro_som = "desconectado"
        if dispositivo is not None:
            try:
                dispositivo.close()
            except Exception:
                pass

    def _receipt_motor(self, *, ok: bool, motivo: str, pwm: bool = False,
                       parada: bool = False, esquerdo: int = 0, direito: int = 0,
                       duracao: int = 0, cancelado: bool = False) -> dict[str, Any]:
        return {
            "ok": ok, "motivo": motivo, "aplicacao_pwm_confirmada": pwm,
            "transporte_simulado": self.porta == "CORPO_VIRTUAL",
            "parada_confirmada": parada, "pwm_esquerdo": esquerdo,
            "pwm_direito": direito, "duracao_ms": duracao,
            "evidencia": "mack_pwm_e_sack" if pwm and parada else "sack" if parada else "sem_receipt_completo",
            "prova_rotacao": False, "prova_parada_fisica": False,
            "leitura_rotacao_valida": False, "evidencia_leitura_rotacao": "",
            "cancelado": cancelado, "status": "cancelado" if cancelado else "sucesso" if ok else "falha_execucao",
            "interrompido_por_protecao": bool(self._risco_motor),
            "risco_detectado": self._risco_motor,
            "protecao": self._diagnostico_sensores() if self._sensores_suportados else {},
        }

    def _parar_corpo_conectado(self, *, durante_encerramento: bool = False) -> bool:
        if self._serial is None or not self._sessao:
            return False
        self._seq_parada += 1
        campos = f"{self._sessao} {self._seq_parada}"
        self._escrever(f"STOP 1 {campos}")
        return self._esperar(f"SACK 1 {campos}", 0.5, opcional=True, durante_encerramento=durante_encerramento)

    def parar_corpo(self) -> dict[str, Any]:
        """Parada prioritária: não precisa de autorização para iniciar tração."""
        cancelar = self._motor_cancelar
        if cancelar is not None:
            self._motor_parada_solicitada = True
            cancelar.set()
        with self._lock:
            # A operação pode ter mudado enquanto STOP aguardava o lock.
            if self._motor_cancelar is not None:
                self._motor_parada_solicitada = True
                self._motor_cancelar.set()
            try:
                if self._serial is None and not self.sincronizar():
                    return self._receipt_motor(ok=False, motivo="corpo_indisponivel")
                parada = self._parar_corpo_conectado()
                self._motor_parada_confirmada = parada
                self._erro_motor = "" if parada else "sem_confirmacao_parada"
                try:
                    self._publicar()
                except Exception:
                    pass
                return self._receipt_motor(ok=parada, motivo=self._erro_motor, parada=parada)
            except Exception as erro:
                self._fechar()
                return self._receipt_motor(ok=False, motivo=type(erro).__name__ + ":" + str(erro)[:100])

    def mover_corpo(self, pwm_esquerdo: int, pwm_direito: int, duracao_ms: int,
                    *, validar_inicio: Callable[[], bool] | None = None, suave: bool = False,
                    angulo_graus: int | None = None, rota_viva: bool = False, rota_continua: bool = False,
                    validar_continuidade: Callable[[], bool] | None = None,
                    limite_rota_continua_s: int | None = None) -> dict[str, Any]:
        """Movimento finito ou lease renovavel; jamais reenvia MOTOR apos falha."""
        if limite_rota_continua_s is not None and (not rota_continua
                or type(limite_rota_continua_s) is not int or not 8<=limite_rota_continua_s<=20):
            return self._receipt_motor(ok=False,motivo="janela_rota_continua_invalida")
        if validar_continuidade is not None and (not rota_viva or not callable(validar_continuidade)):
            return self._receipt_motor(ok=False, motivo="autorizacao_continuidade_invalida")
        vigencia = validar_continuidade or validar_inicio
        if type(rota_continua) is not bool or (rota_continua and (
                rota_viva is not True or duracao_ms != 5000 or not callable(validar_inicio))):
            return self._receipt_motor(ok=False, motivo="rota_continua_invalida")
        if (type(rota_viva) is not bool or
                (rota_viva and (suave or angulo_graus is not None or
                    any(type(v) is not int for v in (pwm_esquerdo, pwm_direito, duracao_ms)) or
                    not (170 <= pwm_esquerdo <= 200 and 170 <= pwm_direito <= 200
                         and 350 <= duracao_ms <= 5000)))):
            return self._receipt_motor(ok=False, motivo="rota_viva_invalida")
        if (type(suave) is not bool or any(type(v) is not int for v in (pwm_esquerdo, pwm_direito, duracao_ms))
                or not -255 <= pwm_esquerdo <= 255 or not -255 <= pwm_direito <= 255
                or not 50 <= duracao_ms <= (5000 if angulo_graus is not None else self._limite_motor_ms)
                or (pwm_esquerdo == 0 and pwm_direito == 0)
                or (angulo_graus is not None and (type(angulo_graus) is not int or not 15 <= abs(angulo_graus) <= 360
                    or not 90 <= abs(pwm_esquerdo) <= 200 or pwm_direito != -pwm_esquerdo
                    or (pwm_esquerdo < 0) != (angulo_graus > 0)))):
            return self._receipt_motor(ok=False, motivo="parametros_invalidos")
        # Calibração única para comandos e gestos, antes de serializar e validar
        # o MACK. O teto reduz proporcionalmente; o piso nunca ativa uma roda
        # parada. A proporção pode mudar quando uma roda alcança o piso físico.
        pico = max(abs(pwm_esquerdo), abs(pwm_direito))
        if pico > self._pwm_maximo_motor:
            pwm_esquerdo = round(pwm_esquerdo * self._pwm_maximo_motor / pico)
            pwm_direito = round(pwm_direito * self._pwm_maximo_motor / pico)
        if pwm_esquerdo:
            pwm_esquerdo = (1 if pwm_esquerdo > 0 else -1) * max(abs(pwm_esquerdo), self._pwm_minimo_motor)
        if pwm_direito:
            pwm_direito = (1 if pwm_direito > 0 else -1) * max(abs(pwm_direito), self._pwm_minimo_motor)
        if angulo_graus is not None and abs(pwm_esquerdo) < 90:
            return self._receipt_motor(ok=False, motivo="limite_pwm_insuficiente_para_giro_medido")
        if angulo_graus is not None and abs(pwm_esquerdo) > 200:
            return self._receipt_motor(ok=False, motivo="piso_pwm_incompativel_com_giro_medido")
        cancelar = threading.Event()
        pwm = parada = False
        fim_programado = False
        motivo = ""
        sessao_operacao = ""
        serial_operacao: Any = None
        with self._lock:
            if self._motor_cancelar is not None:
                return self._receipt_motor(ok=False, motivo="motor_ocupado")
            self._motor_cancelar = cancelar
            self._motor_em_pulso = self._motor_parada_solicitada = False
            self._motor_pwm_confirmado = self._motor_parada_confirmada = False
            self._risco_motor = ""
            self._giro_resultado = {}
            try:
                if not self.sincronizar():
                    motivo = "corpo_indisponivel"
                elif not self._motor_suportado:
                    motivo = "firmware_sem_motor"
                elif rota_viva and (not self._rota_viva_suportada or
                        (duracao_ms > 1400 and not self._rota_viva_longa) or
                        (duracao_ms > 3200 and not self._rota_curiosa) or
                        (rota_continua and not self._rota_continua) or
                        not (170 <= pwm_esquerdo <= 200 and 170 <= pwm_direito <= 200)):
                    motivo = "firmware_sem_rota_viva_ou_pwm_incompativel"
                elif suave and not self._rampa_suportada:
                    motivo = "firmware_sem_rampa"
                elif duracao_ms > self._limite_motor_ms:
                    motivo = "firmware_sem_movimento_longo"
                elif angulo_graus is not None and (not self._imu_suportada or self._diagnostico_imu()["bloqueio_manuseio"]):
                    motivo = "imu_indisponivel_ou_manuseio"
                elif cancelar.is_set():
                    motivo = "movimento_cancelado"
                elif validar_inicio is not None and not validar_inicio():
                    motivo = "concessao_expirada_antes_do_motor"
                else:
                    self._seq_motor += 1
                    sessao_operacao, serial_operacao = self._sessao, self._serial
                    campos = f"{self._sessao} {self._seq_motor} {pwm_esquerdo} {pwm_direito} {duracao_ms}"
                    versao = 5 if rota_continua else 4 if rota_viva else 2 if suave else 1
                    self._motor_em_pulso = True
                    if angulo_graus is None:
                        self._escrever(f"MOTOR {versao} {campos}")
                    else:
                        self._escrever(f"TURN 1 {self._sessao} {self._seq_motor} {angulo_graus} {abs(pwm_esquerdo)} {duracao_ms}")
                    esperado = (f"MACK {versao} {campos}" if angulo_graus is None else
                                f"TURNPWM 1 {self._sessao} {self._seq_motor}")
                    pwm = self._esperar(esperado, 0.5, opcional=True,
                        cancelar=lambda: cancelar.is_set() or (vigencia is not None and not vigencia()))
                    motivo = ("" if pwm else "concessao_expirada_antes_do_motor"
                              if validar_inicio is not None and not validar_inicio() else "sem_confirmacao_pwm")
                    self._rota_loop_ativo = bool(rota_continua and (pwm or self._risco_motor))
            except Exception as erro:
                motivo = type(erro).__name__ + ":" + str(erro)[:100]
        try:
            if pwm or self._risco_motor:
                # Solta o lock serial: STOP e heartbeats podem passar durante o pulso.
                inicio_confirmado = time.monotonic()
                prazo_movimento = inicio_confirmado + duracao_ms / 1000 + .02
                prazo_rota=inicio_confirmado+limite_rota_continua_s if limite_rota_continua_s is not None else None
                proxima_renovacao = inicio_confirmado
                renovacao = 0
                renovacoes_ok = 0
                ultima_renovacao = inicio_confirmado
                maior_intervalo_lease = 0.0
                proxima_imu = inicio_confirmado
                proxima_vigia = inicio_confirmado + .15
                # O reflexo comeca na colisao, nao no inicio da caminhada.
                prazo_reflexo = None
                proxima_consulta = time.monotonic()
                proxima_face = time.monotonic() + .5
                while not cancelar.is_set():
                    if angulo_graus is not None:
                        with self._lock:
                            self._esperar("", .025, opcional=True)
                        if self._giro_resultado:
                            motivo = "" if self._giro_resultado["resultado"] == "ALVO" else "giro:" + self._giro_resultado["resultado"]
                            break
                    if self._deve_parar() or (vigencia is not None and not vigencia()):
                        motivo = "rota_continua_encerrada" if rota_continua else "concessao_expirada_antes_do_motor"
                        cancelar.set()
                        break
                    if prazo_rota is not None and not self._risco_motor and time.monotonic()>=prazo_rota:
                        # Termino planejado nao e falha de Wi-Fi nem revogacao.
                        # O finally ainda exige SACK, mesmo nesta conclusao.
                        fim_programado=True
                        break
                    if rota_continua and not self._risco_motor and time.monotonic() >= proxima_renovacao:
                        renovacao += 1
                        campos_lease = f"{sessao_operacao} {self._seq_motor}"
                        fim = []
                        def capturar_fim(linha):
                            prefixo = f"RSTOP 1 {campos_lease} "
                            if linha.startswith(prefixo):
                                fim.append(linha[len(prefixo):][:40])
                                return True
                            return False
                        with self._lock:
                            if cancelar.is_set() or not vigencia() or sessao_operacao != self._sessao:
                                motivo = "rota_continua_encerrada"
                                break
                            self._escrever(f"RKEEP 1 {campos_lease} {renovacao}")
                            renovou = self._esperar(f"RACK 1 {campos_lease} {renovacao}", .35,
                                opcional=True, capturar=capturar_fim,
                                cancelar=lambda: cancelar.is_set() or not vigencia())
                            # HAZARD pode chegar junto do RSTOP. GUARD
                            # correlacionado tambem recupera a notificacao.
                            if (fim or not renovou) and not self._risco_motor and self._sensores_suportados:
                                self._consultar_sensores()
                                g = self._protecao
                                if g.get("motor_origem_seq") == self._seq_motor and g.get("reflexo_ativo") is True:
                                    if g.get("risco") == "OBSTACULO" or (fim and fim[0] == "OBSTACULO"):
                                        self._risco_motor = "OBSTACULO"
                        if not self._risco_motor:
                            if fim:
                                motivo = "rota_fim:" + fim[0]
                                break
                            if not renovou:
                                motivo = "rota_continua_encerrada" if not vigencia() else "sem_confirmacao_renovacao_rota"
                                break
                        if renovou and not fim and not self._risco_motor:
                            agora_lease = time.monotonic()
                            maior_intervalo_lease = max(maior_intervalo_lease, agora_lease-ultima_renovacao)
                            ultima_renovacao = agora_lease
                            renovacoes_ok += 1
                        proxima_renovacao = time.monotonic() + .25
                    if rota_continua:
                        # Um unico trabalho por iteracao. Entre trabalhos o
                        # lease tem prioridade; nenhum efeito ornamental
                        # ou consulta de saude pode atrasar a tracao.
                        agora_io = time.monotonic()
                        with self._lock:
                            if cancelar.is_set() or not vigencia() or sessao_operacao != self._sessao:
                                motivo = "rota_continua_encerrada"
                                break
                            tarefas = [(proxima_face, "face")]
                            if self._sensores_suportados:
                                tarefas.append((proxima_consulta, "dist"))
                            if self._imu_suportada:
                                tarefas.append((proxima_imu, "imu"))
                            if self._vigia_suportada:
                                tarefas.append((proxima_vigia, "vigia"))
                            prazo_io, tarefa = min(tarefas)
                            # Nao deixa consultas lentas monopolizarem a fila.
                            if self._risco_motor and prazo_reflexo is None and self._sensores_suportados:
                                prazo_io, tarefa = agora_io, "dist"
                            elif agora_io - self._ultimo_ack >= 1.5:
                                prazo_io, tarefa = agora_io, "face"
                            if agora_io >= prazo_io:
                                if tarefa == "face":
                                    self._face_essencial_rota()
                                    proxima_face = time.monotonic() + .65
                                elif tarefa == "dist":
                                    self._consultar_sensores()
                                    proxima_consulta = time.monotonic() + (.08 if self._risco_motor else .20)
                                elif tarefa == "imu":
                                    self._consultar_imu()
                                    proxima_imu = time.monotonic() + .18
                                else:
                                    self._sincronizar_vigia()
                                    proxima_vigia = time.monotonic() + .35
                    elif (self._sensores_suportados or self._imu_suportada) and (time.monotonic() >= proxima_consulta
                            or self._risco_motor and prazo_reflexo is None):
                        with self._lock:
                            self._consultar_sensores()
                            self._consultar_imu()
                            if time.monotonic() >= proxima_face:
                                if not self.sincronizar():
                                    motivo = "corpo_indisponivel"
                                    break
                                proxima_face = time.monotonic() + .5
                        proxima_consulta = time.monotonic() + .05
                    if self._risco_motor:
                        motivo = "interrompido_por_protecao:" + self._risco_motor
                        if prazo_reflexo is None:
                            prazo_reflexo = time.monotonic() + 3.3
                            if rota_continua and self._sensores_suportados:
                                with self._lock:
                                    self._consultar_sensores()
                                proxima_consulta = time.monotonic() + .08
                        # Nao renova MOTOR; apenas acompanha o reflexo local.
                        # Uma falha eletrica, manuseio ou STOP continua cortando.
                        if (self._risco_motor not in {"OBSTACULO", "BORDA", "BORDA_SEM_RETORNO"}
                                or not self._protecao.get("reflexo_ativo")
                                or time.monotonic() >= prazo_reflexo):
                            break
                    elif not rota_continua and time.monotonic() >= prazo_movimento:
                        break
                    cancelar.wait(.02 if self._risco_motor else .05 if rota_continua else min(.05, max(0, prazo_movimento - time.monotonic())))
        except Exception as erro:
            motivo = type(erro).__name__ + ":" + str(erro)[:100]
        finally:
            with self._lock:
                cancelado = self._motor_parada_solicitada
                sessao_alterada = bool(sessao_operacao and (
                    sessao_operacao != self._sessao or serial_operacao is not self._serial))
                try:
                    if self._motor_suportado or pwm:
                        parada = self._parar_corpo_conectado()
                        if pwm and not parada:
                            motivo = "sem_confirmacao_parada"
                except Exception as erro:
                    motivo = motivo or type(erro).__name__ + ":" + str(erro)[:100]
                    self._fechar()
                self._rota_loop_ativo = False
                self._motor_cancelar = None
                self._motor_em_pulso = False
                if sessao_alterada:
                    motivo = "sessao_alterada"
                elif cancelado:
                    motivo = "movimento_cancelado"
                if fim_programado and self._risco_motor and not motivo:
                    motivo="interrompido_por_protecao:"+self._risco_motor
                self._motor_pwm_confirmado, self._motor_parada_confirmada = pwm, parada
                self._erro_motor = motivo
                try:
                    self._publicar()
                except Exception:
                    pass  # Publicação diagnóstica não muda o receipt observado.
        receipt = self._receipt_motor(ok=pwm and parada and not sessao_alterada and not cancelado and not motivo,
                                   motivo=motivo, pwm=pwm, parada=parada, cancelado=cancelado,
                                   esquerdo=pwm_esquerdo, direito=pwm_direito, duracao=duracao_ms)
        if rota_continua:
            receipt["rota_continua"] = True
            receipt["fim_programado"] = bool(fim_programado and receipt["ok"])
            receipt["janela_passeio_s"] = limite_rota_continua_s
            receipt["renovacoes_confirmadas"] = locals().get("renovacoes_ok", 0)
            receipt["maior_intervalo_lease_ms"] = round(locals().get("maior_intervalo_lease", 0.0)*1000)
            receipt["duracao_sessao_observada_ms"] = int(max(0, time.monotonic()-locals().get("inicio_confirmado", time.monotonic()))*1000)
            try:
                destino = Path(__file__).resolve().parents[2] / "artifacts" / "rosto_oled" / "rota_diagnostico.jsonl"
                destino.parent.mkdir(parents=True, exist_ok=True)
                if destino.exists() and destino.stat().st_size > 65536:
                    destino.replace(destino.with_suffix(".anterior.jsonl"))
                frente = self._sensores.get("frente", {})
                dado = {"hora": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "motivo": motivo or ("fim_programado" if receipt["fim_programado"] else ""),
                    "janela_passeio_s":limite_rota_continua_s,
                    "duracao_ms": receipt["duracao_sessao_observada_ms"],
                    "renovacoes": receipt["renovacoes_confirmadas"], "parada": parada,
                    "maior_intervalo_lease_ms": receipt["maior_intervalo_lease_ms"],
                    "risco": self._risco_motor, "fase_protecao": self._protecao.get("fase"),
                    "tentativa_busca": self._protecao.get("tentativa_busca"),
                    "frontal": {k: frente.get(k) for k in ("estado","mm","status","idade_ms")}}
                with destino.open("a", encoding="utf-8") as arq:
                    arq.write(json.dumps(dado, ensure_ascii=True) + "\n")
            except OSError:
                pass
        if angulo_graus is not None:
            resultado = dict(self._giro_resultado)
            medido = resultado.get("rotacao_graus")
            correlacionado = resultado.get("sessao") == sessao_operacao and resultado.get("sequencia") == self._seq_motor
            # Estes encerramentos passam pelas guardas de IMU/calibração e
            # saturação em atualizarGiroMedido. Os demais podem carregar um
            # número antigo/reiniciado e não comprovam uma leitura válida.
            leitura_valida = bool(correlacionado and not sessao_alterada
                and resultado.get("resultado") in {"ALVO", "TEMPO_LIMITE", "SEM_ROTACAO",
                    "SENTIDO_DIVERGENTE", "ULTRAPASSOU"}
                and type(medido) in (int, float) and math.isfinite(medido))
            confirmado = (correlacionado and resultado.get("resultado") == "ALVO" and isinstance(medido, (int, float))
                          and abs(medido - angulo_graus) <= 12 and receipt["ok"])
            receipt.update(ok=bool(confirmado), prova_rotacao=bool(confirmado),
                           leitura_rotacao_valida=leitura_valida,
                           evidencia_leitura_rotacao="turnend_correlacionado_imu_valida" if leitura_valida else "",
                           angulo_solicitado_graus=angulo_graus, rotacao_medida_graus=medido if correlacionado else None,
                           resultado_giro=resultado.get("resultado", "SEM_RECEIPT"),
                           evidencia="imu_relativa_turnend_e_sack" if confirmado else receipt["evidencia"])
            if not confirmado:
                receipt.update(status="falha_execucao", motivo=motivo or "giro_sem_alvo_confirmado")
            if not leitura_valida:
                # Publica a decisão deste owner; outro pacote/código não passa
                # a explicar a ocorrência atual nem comprova uma causa física.
                criterio, codigo = "criterio_da_fonte_nao_atendido", resultado.get("resultado", "")
                if not correlacionado:
                    criterio, codigo = "fonte_nao_correlacionada", ""
                elif sessao_alterada:
                    criterio, codigo = "contexto_alterado", ""
                elif type(medido) not in (int, float) or not math.isfinite(medido):
                    criterio, codigo = "valor_nao_admitido", ""
                receipt["nao_qualificacao_rotacao"] = {
                    "fonte": "qualificacao_turnend_owner_usb_v1", "criterio": criterio, "codigo": codigo,
                    "autoriza_execucao": False, "confirma_efeito": False}
        return receipt

    def girar_corpo(self, angulo_graus: int, *, pwm: int = 160) -> dict[str, Any]:
        if type(angulo_graus) is not int or type(pwm) is not int:
            return self._receipt_motor(ok=False, motivo="parametros_invalidos")
        e = -pwm if angulo_graus > 0 else pwm
        return self.mover_corpo(e, -e, 5000, angulo_graus=angulo_graus)

    def _sensores_consulta_rapida_ativos(self) -> bool:
        # USB e TCP precisam publicar amostras recentes; BLE e simulador
        # preservam o comportamento anterior.
        return (self._sensores_suportados and self.porta != "CORPO_VIRTUAL"
                and self._config_ble_path is None)

    def executar(self, *, deve_parar: Callable[[], bool], aguardar_fn: Callable[[float], Any]) -> None:
        self._deve_parar = deve_parar
        if not self.porta and not self.autodetectar and self._config_wifi_path is None:
            self._publicar()
            return
        try:
            caminho_wifi = self._config_wifi_path or self._wifi_alternativo_path
            if caminho_wifi is not None and self.rede_local is not None and not deve_parar():
                try:
                    configuracao = carregar_configuracao_corpo_wifi(caminho_wifi)
                    if configuracao is not None:
                        self.rede_local.preparar(configuracao)
                except (OSError, ValueError) as erro:
                    # O hotspot é uma facilidade de partida. O laço mantém a
                    # rota USB e o retry Wi-Fi já definidos para esta sessão.
                    if self.relatar_falha:
                        self.relatar_falha("rosto_oled", "preparacao_rede_local", erro=erro)
            while not deve_parar():
                if self._rota_loop_ativo:
                    # Publica a telemetria do owner sem transmitir comandos.
                    self._publicar()
                    if aguardar_fn(.25):
                        break
                    continue
                ok = self.sincronizar()
                pausa = (0.02 if self._sensores_consulta_rapida_ativos() else 0.25) if ok else 3.0
                if aguardar_fn(pausa):
                    break
        finally:
            self.encerrar()

    def encerrar(self) -> None:
        # A animação de adormecer não adia o corte dos motores.
        if self._motor_cancelar is not None:
            self._motor_parada_solicitada = True
            self._motor_cancelar.set()
        with self._lock:
            if self._serial is not None:
                try:
                    self._parar_corpo_conectado(durante_encerramento=True)
                except Exception:
                    pass
            if self._serial is not None and self._expressao_suportada and self._sessao:
                self._seq_expressao += 1
                campos = f"{self._sessao} {self._seq_expressao}"
                try:
                    self._escrever(f"GOODNIGHT 1 {campos}")
                    self._esperar(f"NACK 1 {campos}", .3, opcional=True, durante_encerramento=True)
                except Exception:
                    pass  # Perda da sessão/TTL também conduz ao sono.
            self._fechar()
            self._ultimo_ack = float("-inf")
            self._erro = "encerrado"
        self._publicar()
        if self.rede_local is not None:
            self.rede_local.encerrar()


def criar_rosto_oled_runtime(**kwargs: Any) -> RostoOledRuntime:
    if "pwm_minimo_motor" not in kwargs:
        kwargs["pwm_minimo_motor"] = int(os.environ.get("LAYLAY_CORPO_PWM_MINIMO", "0"))
    if "pwm_maximo_motor" not in kwargs:
        kwargs["pwm_maximo_motor"] = int(os.environ.get("LAYLAY_CORPO_PWM_MAXIMO", "255"))
    kwargs.pop("preferir_usb", False)  # Compatibilidade: AUTO agora considera os dois canais.
    porta = str(kwargs.pop("porta", os.environ.get("LAYLAY_ROSTO_PORTA", "AUTO"))).strip()
    automatico = porta.casefold() in {"", "auto"}
    desligado = porta.casefold() in {"off", "0", "desligado"}
    rede_explicita = porta.casefold() == "wifi"
    ble_explicito = porta.casefold() in {"ble", "bluetooth"}
    caminho_wifi = kwargs.pop("config_wifi_path", os.environ.get("LAYLAY_CORPO_WIFI_CONFIG", CAMINHO_CONFIGURACAO_WIFI))
    if ble_explicito:
        kwargs["config_ble_path"] = caminho_wifi
    elif rede_explicita:
        # Escolha humana de transporte prevalece sobre preferência automática;
        # arquivo ausente/inválido não permite procurar outro alvo pela USB.
        kwargs["config_wifi_path"] = caminho_wifi
    elif automatico:
        try:
            config_wifi = carregar_configuracao_corpo_wifi(caminho_wifi)
        except ConfiguracaoCorpoWifiInvalida:
            # Nunca substituir configuração inválida por outra porta/owner.
            config_wifi = True
        if config_wifi is not None:
            if config_wifi is True:  # Configuração inválida: não procurar outro alvo.
                kwargs["config_wifi_path"] = caminho_wifi
            else:
                kwargs["wifi_alternativo_path"] = caminho_wifi
    kwargs["porta"] = "" if automatico or desligado or rede_explicita or ble_explicito else porta
    kwargs.setdefault("autodetectar", automatico and "config_wifi_path" not in kwargs)
    if ("config_wifi_path" in kwargs or "wifi_alternativo_path" in kwargs) and "rede_local" not in kwargs:
        raiz_hotspot = os.environ.get("LAYLAY_CORPO_HOTSPOT_RAIZ", "").strip()
        kwargs["rede_local"] = RedeLocalCorpoWindows(
            raiz=Path(raiz_hotspot).expanduser().resolve() if raiz_hotspot else None)
    return RostoOledRuntime(**kwargs)
