"""Relaciona a distância frontal com a postura observada no mesmo retrato."""
from __future__ import annotations

from typing import Any, Mapping

JANELA_PAREAMENTO_MS = 200


def combinar_frente_e_imu(diagnostico: Mapping[str, Any]) -> dict[str, Any]:
    """Qualifica o contexto da distância sem autorizar tração."""
    resultado = {"situacao": "leituras_sem_contexto_comum", "autoriza_execucao": False}
    if not diagnostico.get("sessao") or diagnostico.get("aplicacao_confirmada") is not True:
        return resultado
    sensores = diagnostico.get("sensores") or {}
    frente = (sensores.get("leituras") or {}).get("frente") or {}
    imu = diagnostico.get("imu") or {}
    protecao = sensores.get("protecao") or {}
    if (sensores.get("origem") != "owner_usb_dist_guard" or sensores.get("recente") is not True
            or sensores.get("suportado") is not True or imu.get("suportado") is not True
            or imu.get("origem") != "imu_esp" or imu.get("recente") is not True
            or imu.get("estado") != "PRONTA" or imu.get("calibrada") is not True):
        return resultado
    idade_frente, idade_imu, idade_host = frente.get("idade_ms"), imu.get("idade_ms"), imu.get("idade_host_ms")
    if (any(type(v) is not int or v < 0 for v in (idade_frente, idade_imu, idade_host))
            or idade_frente > 300 or idade_imu > 75 or idade_imu + idade_host > 300
            or abs(idade_frente - idade_imu - idade_host) > JANELA_PAREAMENTO_MS):
        return resultado

    fase = imu.get("fase_manuseio")
    idade_fase = imu.get("idade_fase_ms")
    # Uma distância anterior à última mudança de postura pode estar no cache.
    if type(idade_fase) is int and 0 <= idade_fase + idade_host < idade_frente:
        return resultado
    mm, limite = frente.get("mm"), protecao.get("limite_obstaculo_mm")
    retorno = frente.get("estado") == "VALIDA" and frente.get("status") == 0 and type(mm) is int and 0 < mm < 8190
    perto = (retorno and protecao.get("origem") == "executor_protecao_esp" and protecao.get("recente") is True
             and type(limite) is int and 0 < mm <= limite)
    postura_estavel = (imu.get("manuseio") == "ESTAVEL" and imu.get("bloqueio_manuseio") is False
                      and fase in {None, "TRANQUILA"})
    if not postura_estavel:
        situacao = "proximidade_em_manuseio" if perto else "postura_instavel"
    elif perto:
        situacao = "obstaculo_com_postura_estavel"
    elif retorno:
        situacao = "distancia_com_postura_estavel"
    elif frente.get("estado") == "INVALIDA" and frente.get("status") in {2, 4}:
        situacao = "sem_retorno_com_postura_estavel"
    else:
        return resultado
    return {**resultado, "situacao": situacao, "postura_estavel": postura_estavel,
            "distancia_frontal_mm": mm if retorno else None, "fase_manuseio": fase}
