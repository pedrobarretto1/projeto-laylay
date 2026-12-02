"""Prepara requisições do modelo antes da fronteira de transporte HTTP."""

from __future__ import annotations

from typing import Any, Callable

from mente_laylay.integracao.preparacao_llm import (
    preparar_payload_llm,
    texto_pede_resumo_diario,
    texto_pede_contexto_arquivos,
    texto_pede_contexto_pagina,
)
from mente_laylay.cognicao.fundamentacao_factual import classificar_atualidade_factual
from mente_laylay.cognicao.modelo_corporal import projetar_protocolo_corporal_para_schema_negociado
from mente_laylay.personalidade.prompt_voz_unica import (
    BASE_SYSTEM_PROMPT,
    projetar_base_para_schema_negociado,
)
from mente_laylay.integracao.registro_conversa_llm import (
    PedidoModelo,
    RequisicaoTransporteLLM,
)


def _separar_instrucao_composta_da_base(mensagens: list[dict[str, Any]]) -> None:
    if not mensagens or mensagens[0].get("role") != "system":
        return
    conteudo = mensagens[0].get("content")
    if not isinstance(conteudo, str) or not conteudo.startswith(
        "INSTRUÇÃO PRIORITÁRIA DO TURNO ATUAL: "
    ):
        return
    instrucao, separador, base = conteudo.partition("\n\n")
    if not base.startswith(BASE_SYSTEM_PROMPT):
        return
    indice_usuario = next((
        indice for indice in range(len(mensagens) - 1, 1, -1)
        if mensagens[indice].get("role") == "user"
    ), 0)
    if not indice_usuario or mensagens[indice_usuario - 1].get("role") != "system":
        return
    atual = mensagens[indice_usuario - 1]
    if not isinstance(atual.get("content"), str):
        return
    # O perfil já foi escolhido. O bloco do ato atual continua como system,
    # junto de suas fontes e limites, e a base fixa volta ao prefixo do cache.
    mensagens[0] = {**mensagens[0], "content": base}
    mensagens[indice_usuario - 1] = {**atual, "content": instrucao + separador + atual["content"]}


class PreparadorRequisicaoLLMRuntime:
    """Único componente autorizado a transformar contexto em payload de modelo."""

    def __init__(
        self,
        *,
        model: str,
        endpoint_local_getter: Callable[[], bool],
        resumo_do_dia_getter: Callable[[], str],
        data_atual_getter: Callable[[], str],
        normalizar_texto: Callable[[str], str],
        mapear_pastas: Callable[..., Any],
        contexto_logs_getter: Callable[[], Any],
        contexto_navegador_relevante: Callable[..., Any],
        contexto_sistema_getter: Callable[[], Any],
        obter_contexto_paginas: Callable[..., Any],
        resumo_mente_integrada: Callable[..., Any],
        registrar_orcamento_prompt: Callable[..., Any] | None = None,
        otimizacao_prompt_ativa: bool = True,
        log: Callable[..., Any] = print,
    ) -> None:
        self.model = str(model or "").strip()
        self.endpoint_local_getter = endpoint_local_getter
        self.resumo_do_dia_getter = resumo_do_dia_getter
        self.data_atual_getter = data_atual_getter
        self.normalizar_texto = normalizar_texto
        self.mapear_pastas = mapear_pastas
        self.contexto_logs_getter = contexto_logs_getter
        self.contexto_navegador_relevante = contexto_navegador_relevante
        self.contexto_sistema_getter = contexto_sistema_getter
        self.obter_contexto_paginas = obter_contexto_paginas
        self.resumo_mente_integrada = resumo_mente_integrada
        self.registrar_orcamento_prompt = registrar_orcamento_prompt
        self.otimizacao_prompt_ativa = bool(otimizacao_prompt_ativa)
        self.log = log

    def preparar(self, pedido: PedidoModelo) -> RequisicaoTransporteLLM:
        if not isinstance(pedido, PedidoModelo):
            raise TypeError("o preparador aceita somente PedidoModelo")
        endpoint_local = bool(self.endpoint_local_getter())
        ultimo_texto = next(
            (
                str(item.get("content") or "")
                for item in reversed(pedido.mensagens)
                if isinstance(item, dict)
                and str(item.get("role") or "").casefold() == "user"
            ),
            "",
        )
        precisa_navegador = False
        if pedido.contexto_fechado:
            # Decisão do preparador do turno, nunca inferida do texto da LLM.
            # Não consultar fontes só para descartar seus dados depois.
            precisa_navegador = False
        elif not self.otimizacao_prompt_ativa:
            precisa_navegador = True
        else:
            # O callback legado filtra URLs/logs privados; True significa
            # conteúdo exibível, não demanda do usuário por contexto visual.
            # A seleção pertence aos detectores canônicos de consulta atual.
            atualidade = classificar_atualidade_factual(ultimo_texto)
            precisa_navegador = texto_pede_contexto_pagina(ultimo_texto) or bool(
                atualidade.get("classe") == "estado_observavel"
                and atualidade.get("depende_atualidade")
            )
        payload = preparar_payload_llm(
            [dict(item) for item in pedido.mensagens],
            model=self.model,
            max_tokens=pedido.max_tokens,
            modo_rapido=pedido.modo_rapido,
            endpoint_local=endpoint_local,
            resumo_do_dia=(
                str(self.resumo_do_dia_getter() or "")
                if not pedido.contexto_fechado and (
                    not self.otimizacao_prompt_ativa
                    or texto_pede_resumo_diario(ultimo_texto)
                )
                else ""
            ),
            data_atual="" if pedido.contexto_fechado else str(self.data_atual_getter() or ""),
            texto_pede_contexto_arquivos=lambda texto: texto_pede_contexto_arquivos(
                texto, normalizar_texto=self.normalizar_texto,
            ),
            mapear_pastas=self.mapear_pastas,
            contexto_logs=(self.contexto_logs_getter() if precisa_navegador else ()),
            contexto_navegador_relevante=self.contexto_navegador_relevante,
            contexto_sistema=(self.contexto_sistema_getter() if precisa_navegador else {}),
            obter_contexto_paginas=self.obter_contexto_paginas,
            resumo_mente_integrada=self.resumo_mente_integrada,
            registrar_orcamento_prompt=self.registrar_orcamento_prompt,
            otimizacao_prompt_ativa=self.otimizacao_prompt_ativa,
            preservar_ultima_mensagem_sistema=(
                pedido.tipo_chamada == "presenca_evento"
            ),
            log=self.log,
            contexto_fechado=pedido.contexto_fechado,
        )
        if pedido.tipo_chamada == "presenca_evento":
            # Contrato tipado do host, nunca inferido de conteúdo user/página.
            payload["_laylay_preservar_evento_sistema"] = True
        if pedido.contrato_saida is not None:
            if (endpoint_local and self.otimizacao_prompt_ativa
                and pedido.tipo_chamada == "principal" and not pedido.contexto_fechado):
                _separar_instrucao_composta_da_base(payload["messages"])
            for indice, mensagem in enumerate(payload["messages"]):
                conteudo = mensagem.get("content")
                if mensagem.get("role") != "system" or not isinstance(conteudo, str):
                    continue
                projetado = projetar_protocolo_corporal_para_schema_negociado(conteudo)
                if indice == 0:
                    projetado = projetar_base_para_schema_negociado(projetado)
                if projetado != conteudo:
                    payload["messages"][indice] = {**mensagem, "content": projetado}
        if pedido.contexto_canal is not None:
            # A seleção histórica pode descartar sistemas auxiliares. O
            # enquadramento nativo do canal não é histórico, página ou fala.
            # Aplicá-lo depois da seleção; o prefixo acompanha também o
            # contrato principal nas compactações posteriores do transporte.
            contexto = pedido.contexto_canal
            instrucao = (
                f'CONTEXTO DO CANAL {contexto.canal}: interlocutor={contexto.interlocutor}. '
                'Este enquadramento não comprova fatos nem autoriza efeitos. '
                + contexto.instrucao + '\n\n')
            mensagens = [dict(m) for m in payload.get('messages',())]
            if mensagens and mensagens[0].get('role')=='system':
                mensagens[0]['content']=instrucao+str(mensagens[0].get('content') or '')
            else:
                mensagens.insert(0,{'role':'system','content':instrucao})
            payload['messages']=mensagens
        if pedido.contrato_saida is not None:
            # Negociação explícita do host. Texto/user não pode escolher schema.
            payload["response_format"] = pedido.contrato_saida.response_format
            payload["max_tokens"] = max(payload["max_tokens"], min(
                pedido.max_tokens, pedido.reserva_saida_tokens,
            ))
        return RequisicaoTransporteLLM(
            payload=payload,
            timeout=pedido.timeout,
            permitir_conversa_modo_jogo=pedido.permitir_conversa_modo_jogo,
            prioridade_interativa=pedido.prioridade_interativa,
            permitir_durante_interacao=pedido.permitir_durante_interacao,
            tipo_chamada=pedido.tipo_chamada,
            classe_timeout=pedido.classe_timeout,
            somente_texto=bool(pedido.contexto_canal and pedido.contexto_canal.somente_texto),
        )

    def diagnostico(self) -> dict[str, Any]:
        return {
            "disponivel": True,
            "memoria_exposta_ao_transporte": False,
            "autoriza_execucao": False,
            "otimizacao_prompt_ativa": self.otimizacao_prompt_ativa,
        }


def criar_preparador_requisicao_llm_runtime(**kwargs: Any) -> PreparadorRequisicaoLLMRuntime:
    return PreparadorRequisicaoLLMRuntime(**kwargs)
