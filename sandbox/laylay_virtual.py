"""Inicia a Laylay com a partitura de passeio da bancada."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
import os
from pathlib import Path
import runpy
from typing import Any

PAUSAS_EXPLORACAO_S = (2.2, 2.3, 2.5, 2.2)
ORCAMENTO_EXPLORACAO_MS_60S = 36000


def _espaco_medido_para_passear(diagnostico: Mapping[str, Any]) -> bool:
    sensores = diagnostico.get("sensores") or {}
    protecao = sensores.get("protecao") or {}
    frente = (sensores.get("leituras") or {}).get("frente") or {}
    imu = diagnostico.get("imu") or {}
    return (
        sensores.get("recente") is True and protecao.get("risco") == "NENHUM"
        and protecao.get("fase") in {"PRONTA", "CONCLUIDA"}
        and frente.get("estado") == "VALIDA" and type(frente.get("mm")) is int and frente["mm"] >= 220
        and type(frente.get("idade_ms")) is int and frente["idade_ms"] <= 150
        and imu.get("recente") is True and imu.get("manuseio") == "ESTAVEL"
        and imu.get("bloqueio_manuseio") is False
    )


@contextmanager
def perfil_passeio_virtual(ambiente: Mapping[str, str]) -> Iterator[None]:
    """Seleciona o perfil e os gestos no processo filho da bancada."""
    porta = ambiente.get("LAYLAY_CORPO_SIMULADOR_PORTA", "")
    chave = ambiente.get("LAYLAY_CORPO_SIMULADOR_SESSAO", "")
    if (ambiente.get("LAYLAY_ROSTO_PORTA") != "CORPO_VIRTUAL" or not porta.isdecimal()
            or not 0 < int(porta) <= 65535 or len(bytes.fromhex(chave)) != 32):
        raise ValueError("O perfil de passeio exige o canal virtual da bancada.")

    from mente_laylay.autonomia import companhia_corporal
    from mente_laylay.cognicao import decisao_corporal
    from mente_laylay.integracao.configuracao_aplicacao import ConfiguracaoAplicacaoRuntime

    passeios_anteriores = companhia_corporal.PASSEIOS
    pausas_anteriores = companhia_corporal.PAUSAS_PASSEIO_S
    perfil_anterior = ConfiguracaoAplicacaoRuntime.perfil_corporal
    companhia = companhia_corporal.CompanhiaCorporalRuntime
    ritmo_anterior = companhia._ritmo_corporal
    decisao_anterior = decisao_corporal._decidir_ritmo

    def perfil_da_bancada(_configuracao: ConfiguracaoAplicacaoRuntime) -> str:
        return "bancada"

    def ritmo_da_bancada(self, concessao, diagnostico, *, passeio_chao, bloqueio_passeio):
        ritmo = ritmo_anterior(self, concessao, diagnostico,
                              passeio_chao=passeio_chao, bloqueio_passeio=bloqueio_passeio)
        if diagnostico.get("transporte") == "simulado" and self._canal_permitido(diagnostico):
            ritmo["espaco_medido_na_bancada"] = _espaco_medido_para_passear(diagnostico)
            passeios = companhia_corporal.PASSEIOS
            proximo = passeios[self._passeios % len(passeios)]
            ritmo["duracao_proximo_passeio_ms"] = sum(ms for _, _, ms in proximo.movimentos)
            if not ritmo["primeira_iniciativa"]:
                ritmo["pausa_original_s"] = pausas_anteriores[self._passeios % len(pausas_anteriores)]
        return ritmo

    def decidir_ritmo_da_bancada(ritmo, emocao, nivel, agora):
        # A cognição só chega aqui depois de avaliar o turno, as proteções e
        # o repouso agendado. O executor ainda exige a concessão e os receipts.
        if ritmo.get("espaco_medido_na_bancada") is True:
            carga = ritmo["motor_ms_60s"] + ritmo["duracao_proximo_passeio_ms"]
            if carga <= ORCAMENTO_EXPLORACAO_MS_60S:
                return decisao_corporal.IntencaoCorporal("explorar", "passeio_virtual_com_espaco", 30,
                                                         emocao, nivel, True)
            return decisao_corporal.IntencaoCorporal("descansar", "orcamento_de_movimento_virtual", 30,
                                                     emocao, nivel)
        if (ritmo.get("motor_ms_60s", 0) < 20000
                and ritmo.get("tempo_sem_gesto_s", 0) < ritmo.get("pausa_original_s", 0)):
            return decisao_corporal.IntencaoCorporal("descansar", "intervalo_normal_de_passeio", 30,
                                                     emocao, nivel)
        return decisao_anterior(ritmo, emocao, nivel, agora)

    ConfiguracaoAplicacaoRuntime.perfil_corporal = perfil_da_bancada
    companhia._ritmo_corporal = ritmo_da_bancada
    decisao_corporal._decidir_ritmo = decidir_ritmo_da_bancada
    companhia_corporal.PAUSAS_PASSEIO_S = PAUSAS_EXPLORACAO_S
    companhia_corporal.PASSEIOS = companhia_corporal.PASSEIOS_EXPLORACAO
    try:
        yield
    finally:
        ConfiguracaoAplicacaoRuntime.perfil_corporal = perfil_anterior
        companhia._ritmo_corporal = ritmo_anterior
        decisao_corporal._decidir_ritmo = decisao_anterior
        companhia_corporal.PAUSAS_PASSEIO_S = pausas_anteriores
        companhia_corporal.PASSEIOS = passeios_anteriores


if __name__ == "__main__":
    with perfil_passeio_virtual(os.environ):
        runpy.run_path(str(Path(__file__).resolve().parents[1] / "laylay.py"), run_name="__main__")
