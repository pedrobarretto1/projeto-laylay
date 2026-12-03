"""Materializa reações curtas a partir de um contrato cognitivo já decidido.

A seleção de oportunidade, os fatos e a direção social pertencem à cognição.
O compositor apenas varia a apresentação local; não interpreta pedidos nem
produz comandos, memória pessoal ou confirmação de efeitos.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

from mente_laylay.personalidade.higiene_fala import (
    remover_fragmento_final_incompleto,
    remover_residuos_operacionais,
)
from mente_laylay.personalidade.variacao_fala import escolher_variacao


_ABERTURAS_POR_OBJETIVO: dict[str, tuple[str, ...]] = {
    "reagir_brevemente": ("Olha só.", "Vi isso.", "Tô acompanhando."),
    "compartilhar_curiosidade": ("Olha esse detalhe.", "Isso chamou minha atenção.", "Reparei nisso."),
    "celebrar_junto": ("Boa!", "Gostei disso!", "Essa merece comemorar!"),
    "encorajar": ("Vai no seu ritmo.", "Tô contigo.", "Vamos com calma."),
    "acompanhar_sem_deboche": ("Tô contigo.", "Sem pressa.", "Vamos no seu ritmo."),
    "provocar_brincando": ("Olha a confiança sendo testada.", "Essa confiança teve trabalho.", "Deu trabalho para aquela confiança."),
}

_REACOES_DESCRITIVAS: dict[str, tuple[str, ...]] = {
    "reagir_brevemente": ("Olha isso! {fato}", "{fato} Chamou minha atenção.", "Caramba. {fato}"),
    "compartilhar_curiosidade": ("{fato} Esse detalhe é interessante.", "Olha só! {fato}", "{fato} Chamou minha atenção."),
    "celebrar_junto": ("Boa! {fato}", "{fato} Essa merece comemorar!", "Gostei disso! {fato}"),
    "encorajar": ("{fato} Vai no seu ritmo.", "Tô contigo. {fato}", "{fato} Vamos com calma."),
    "acompanhar_sem_deboche": ("Tô contigo. {fato}", "{fato} Sem pressa.", "{fato} Vamos no seu ritmo."),
    "provocar_brincando": ("{fato} Essa confiança teve trabalho.", "Olha a confiança sendo testada. {fato}", "{fato} Deu trabalho para aquela confiança."),
}

_REACOES_CORPORAIS = {
    # Fato que pode ser entregue à autoria, reação neutra e alternativa bem-humorada.
    "RECOMPONDO": ("Voltei a ficar firme.", "Ufa, fiquei firme de novo.", "Ufa, minha pose voltou."),
    "RESMUNGO": ("Balancei forte mais de uma vez ou por um tempo.",
                 "Nossa, eu balancei um bocado.", "Balancei tanto que perdi a pose."),
    "SUSTO": ("Meu corpo se mexeu de repente.", "Eita, levei um sustinho.", "Eita, até perdi a pose."),
    "DESCONFIADA": ("Fiquei inclinada por um tempo.", "Fiquei meio torta por um tempo.",
                   "Fiquei meio torta e a pose elegante ficou pra depois."),
    "DESORIENTADA": ("Meu corpo ficou desequilibrado.", "Nossa, fiquei toda desequilibrada.", "Eita, perdi a pose."),
    "LATERAL": ("Virei de lado.", "Fiquei de ladinho.", "Eita, fiquei de lado."),
    "EM_PE": ("Meu corpo ficou na vertical.", "Fiquei em pé por um instante.", "Olha só, fiquei em pé."),
    "INVERTIDA": ("Fiquei de ponta-cabeça.", "Nossa, fiquei de ponta-cabeça.", "Fiquei de ponta-cabeça, bem elegante."),
    "PROTESTO_LATERAL": ("Fiquei de lado por um tempo.", "Fiquei de ladinho um bom tempo.", "A pose de lado demorou, hein."),
    "PROTESTO_VERTICAL": ("Fiquei na vertical por um tempo.", "Fiquei em pé um bom tempo.", "Essa pose em pé demorou, hein."),
    "PROTESTO_INVERTIDA": ("Fiquei de ponta-cabeça por um tempo.", "Fiquei de ponta-cabeça um bom tempo.",
                          "A pose de ponta-cabeça já rendeu, hein."),
    "OBSTACULO": ("Havia algo perto na minha frente.", "Opa, tinha algo bem na minha frente.",
                  "Opa, aquilo ali tava perto demais pro meu gosto."),
    "BORDA": ("O chão pareceu mais distante.", "Eita, o chão pareceu mais longe.", ""),
    "BORDA_SEM_RETORNO": ("Não consegui perceber o chão direito.", "Opa, fiquei sem saber onde estava o chão.", ""),
    "NENHUM": ("O alerta que eu tinha percebido terminou.", "Ufa, aquele susto passou.", ""),
}
_DETALHE_INTERNO_CORPORAL = re.compile(
    r"\b(?=[a-z\d]{8,}\b)(?=[a-z\d]*\d)(?=[a-z\d]*[a-z])[a-z\d]+\b"
    r"|\b(?:[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12})\b"
    r"|\b(?:imu|sentry|pwm|sensor(?:es)?|telemetria|manuseio|inercial|protocolo|identificador|mediu|medid[oa]s?|"
    r"registrad[oa]s?)\b",
    re.IGNORECASE,
)


def fato_publico_da_reacao_corporal(observacao: Mapping[str, Any]) -> str:
    item = _dados_da_reacao_corporal(observacao)
    return item[0] if item else ""


def fala_corporal_expoe_detalhe_interno(fala: str) -> bool:
    return bool(_DETALHE_INTERNO_CORPORAL.search(fala))


def _dados_da_reacao_corporal(observacao: Mapping[str, Any]) -> tuple[str, str, str] | None:
    campo = "risco_medido" if observacao.get("tipo_observacao") == "protecao_sensorial" else "fase_manuseio"
    chave = observacao.get(campo)
    return _REACOES_CORPORAIS.get(chave) if isinstance(chave, str) else None


def compor_reacao_corporal_local(contrato: Mapping[str, Any]) -> str:
    observacao = contrato.get("observacao_corporal")
    if not isinstance(observacao, Mapping) or observacao.get("autoriza_execucao") is not False:
        return ""
    item = _dados_da_reacao_corporal(observacao)
    if not item:
        return ""
    _, neutra, humor = item
    if observacao.get("tipo_observacao") == "protesto_manuseio":
        neutra = {
            "RESMUNGO": "Tá, já balancei bastante. Quero ficar firme de novo.",
            "PROTESTO_LATERAL": "Já deu de ficar de lado. Quero ficar firme de novo.",
            "PROTESTO_VERTICAL": "Já deu de ficar nessa pose. Quero ficar firme de novo.",
            "PROTESTO_INVERTIDA": "Já deu de ficar de ponta-cabeça. Quero ficar firme de novo.",
        }.get(observacao.get("fase_manuseio"), "")
        if not neutra:
            return ""
        humor = "Tá, minha carreira de acrobata já deu. Quero ficar firme de novo."
    opcoes = [neutra]
    if humor and (contrato.get("direcao_social") or {}).get("permite_humor") is True:
        opcoes.append(humor)
    recentes = contrato.get("respostas_recentes_evitar") or ()
    opcoes = [opcao for opcao in opcoes if opcao not in recentes]
    return escolher_variacao(opcoes) if opcoes else ""


def compor_reacao_evento_local(contrato: Mapping[str, Any]) -> str:
    """Varia a moldura social preservando uma âncora literal inteira.

    Uma âncora longa ou incompleta não é cortada para caber nem substituída por
    fato inventado. A ausência de texto suficiente permanece ausência de fala.
    """
    dados = dict(contrato or {})
    if dados.get("motivo_supressao_reacao"):
        return ""
    if not (
        dados.get("funcao") == "reacao_evento"
        and dados.get("natureza_entrada") == "evento"
        and dados.get("autoriza_execucao") is False
        and not bool(dados.get("autoridade_usuario"))
        and not bool(dados.get("permissao_execucao"))
    ):
        return ""
    roteiro = dados.get("roteiro_concreto")
    if not isinstance(roteiro, Mapping) or roteiro.get("estrategia") != "reacao_evento":
        return ""
    direcao = dados.get("direcao_social")
    if not isinstance(direcao, Mapping) or any(
        direcao.get(chave) is not False
        for chave in ("autoridade_usuario", "permissao_execucao", "autoriza_execucao")
    ):
        return ""
    objetivo = str(direcao.get("objetivo") or "").strip()
    aberturas = _ABERTURAS_POR_OBJETIVO.get(objetivo)
    if not aberturas:
        return ""
    if objetivo == "provocar_brincando" and direcao.get("permite_humor") is not True:
        return ""

    reacao = dados.get("reacao_validada")
    if isinstance(reacao, Mapping) and reacao:
        if (reacao.get("autoriza_execucao") is not False
            or reacao.get("foco_evidencia") != dados.get("ancora_factual_completa")):
            return ""
        # A cognição validou a proposta da mesma chamada visual. O compositor
        # conserva autoria, sem confundir a tirada com a fonte factual.
        return str(reacao.get("fala") or "")

    fonte = (
        dados.get("ancora_factual_completa")
        if "ancora_factual_completa" in dados
        else roteiro.get("ancora_literal")
    )
    ancora = re.sub(r"\s+", " ", str(fonte or "")).strip()
    ancora = remover_fragmento_final_incompleto(remover_residuos_operacionais(ancora))
    # Rótulos iniciais do protocolo visual são metadados da fonte literal.
    # A remoção só afeta sua apresentação; ordens e primeira pessoa seguem
    # citadas e não ganham autoridade por terem aparecido na tela.
    ancora = re.sub(
        r"^(?:texto exato(?: vis[ií]vel)?|nome leg[ií]vel|artista leg[ií]vel)\s*:\s*",
        "", ancora, count=1, flags=re.IGNORECASE,
    ).strip()
    # Materializamos uma oração completa e curta, sem cortar palavras ou
    # acrescentar conclusão. O restante continua disponível no contrato.
    primeira = re.split(r"(?<=[.!?…])\s+", ancora, maxsplit=1)[0].strip()
    if not primeira or len(primeira) > 260 or not re.search(r"\w", primeira):
        return ""
    if primeira[-1] not in ".!?…":
        primeira += "."
    evitar = dados.get("respostas_recentes_evitar") or ()
    if dados.get("apresentacao_evidencia") == "descricao":
        if objetivo in {"reagir_brevemente", "compartilhar_curiosidade"}:
            # A própria observação pode ter sido formulada em linguagem de
            # conversa na chamada que viu a cena. Não anexar bordões, nem
            # substituir uma frase concreta pela fala livre da proposta.
            return primeira
        # O contrato decidiu o papel. A variação é compartilhada entre fatos
        # diferentes, evitando reiniciar o mesmo bordão a cada nova captura.
        padroes = _REACOES_DESCRITIVAS[objetivo]
        evitar_padroes = [p for p in padroes if p.format(fato=primeira) in evitar]
        return escolher_variacao(padroes, evitar=evitar_padroes).format(fato=primeira)
    # A atribuição explícita conserva texto observado em primeira pessoa ou
    # imperativo como evidência citada, nunca como promessa/receipt da Laylay.
    opcoes = [f'{abertura} Na tela: "{primeira}"' for abertura in aberturas]
    return escolher_variacao(opcoes, evitar=evitar)
