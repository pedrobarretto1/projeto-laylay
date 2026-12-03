"""Classificação única da natureza de cada turno da Laylay."""

from __future__ import annotations

import re
import time
import unicodedata
from typing import Any, Callable, Dict, Mapping, TYPE_CHECKING

if TYPE_CHECKING:
    from mente_laylay.cognicao.contratos_turno import SnapshotComandoIA

from mente_laylay.memoria_mental.aprendizado_rotina_musica import (
    classificar_confirmacao_local,
)
from mente_laylay.cognicao.identidade_conversacional import separar_vocativo_inicial_laylay
from mente_laylay.cognicao.referencias_linguagem import (
    texto_pede_aba_anterior,
    moldura_narrativa_inicial,
)
from mente_laylay.cognicao.gramatica_operacional import (
    referencia_resposta_para_nota,
    recurso_inventario_pedido,
    texto_pede_avanco_midia_via_vai,
    texto_pede_restauracao_contextual,
    tipo_recurso_nucleo_operacional,
    operandos_nomeados_distintos,
)
from mente_laylay.arquivos.nome_natural import (
    aspas_globalmente_coerentes,
    marcador_negacao_em_filename_literal,
    mapear_pares_aspas_globais,
)

from mente_laylay.cognicao.normalizacao_linguagem import (
    PADRAO_COORDENACAO_OPERACIONAL,
    adiamento_de_assunto,
    corrigir_erros_portugues_operacionais,
    remover_conector_discursivo_inicial,
    separar_adjunto_pessoal_inicial,
    separar_adjunto_papel_inicial,
    separar_saudacao_inicial,
    texto_discute_evidencia_textual,
    texto_e_citacao_integral,
    texto_pede_opiniao,
    tipo_transformacao_conversacional,
)
from mente_laylay.cognicao.gramatica_musical import (
    analisar_gramatica_musical,
    texto_tem_relevancia_musical,
)


_MOLDURA_PROCEDIMENTO = re.compile(
    r"^(?:(?:s[oó]|apenas|somente)\s+)?"
    r"(?:(?:(?:me|pra\s+mim|para\s+mim)\s+)?"
    r"(?:explica|explique|ensina|ensine|mostra|mostre)\s+)?"
    r"como\s+(?:eu\s+)?"
    r"(?:(?:posso|poderia|consigo|conseguiria)\s+|"
    r"(?:fa[cç]o|faria|fazer)\s+(?:para|pra)\s+)?"
    r"[a-zà-öø-ÿ]+(?:ar|er|ir|or)\b",
    re.IGNORECASE,
)


def _condicoes_nao_verificadas(texto: str) -> tuple[re.Match[str], ...]:
    """Localiza dependência pessoal/restritiva, nunca dentro de um literal.

    Reconhecer a condição não prova que ela ocorreu. Seu vínculo com a
    consequência pertence ao owner dos atos, antes dos owners de domínio.
    Não substitui políticas observáveis tipadas nem cria agendamentos.
    """
    pares = mapear_pares_aspas_globais(texto) or {}
    condicoes: list[re.Match[str]] = []
    for m in re.finditer(
        r"(?<![\w-])(?:(?:s[oó]|apenas|somente)\s+)?"
        r"(?:quando|caso|se)\s+(?P<pessoa>eu|voc[eê]|a\s+gente|n[oó]s)\b|"
        r"(?<![\w-])(?:s[oó]|apenas|somente)\s+se\b",
        texto,
        flags=re.IGNORECASE,
    ):
        if re.match(r"se\b", m.group(0), flags=re.IGNORECASE):
            # "se" também introduz conteúdo interrogativo subordinado.
            # Sem posição de cláusula ou restritor, não presumir que seja
            # condição do comando matriz ("pesquisa se eu posso...").
            anterior = texto[:m.start()].rstrip()
            if anterior and not (
                anterior[-1] in ",;.!"
                or re.search(
                    rf"\b(?:{PADRAO_COORDENACAO_OPERACIONAL}|mas)$",
                    anterior, re.IGNORECASE,
                )
            ):
                continue
        if not any(inicio < m.start() < fim for inicio, fim in pares.items()):
            condicoes.append(m)
    return tuple(condicoes)


def _inicio_condicao_nao_verificada(texto: str) -> int | None:
    condicoes = _condicoes_nao_verificadas(texto)
    return condicoes[0].start() if condicoes else None


def _inicia_ato_condicionado(texto: str) -> bool:
    return _inicio_condicao_nao_verificada(texto) == 0


def _intervalo_objeto_consulta_significado(texto: str) -> tuple[int, int] | None:
    """O predicado consulta a expressão precedente, não pede seu efeito.

    A interrogação pode estar ausente. O marcador precisa ser externo aos
    argumentos citados e concluir o ato; palavras em nomes não são evidência.
    A segmentação continua dona das ordens independentes de outros atos.
    """
    pares = mapear_pares_aspas_globais(texto) or {}
    m = re.search(
        r"\s+(?:significa|quer\s+dizer)\s+(?:exatamente\s+)?"
        r"o\s+qu[eê]\s*[.!?]*\s*$",
        texto,
        flags=re.IGNORECASE,
    )
    if not m or any(i < m.start() < f for i, f in pares.items()):
        return None
    prefixo = texto[:m.start()]
    objeto = prefixo.strip(" ,;")
    if not objeto:
        return None
    inicio = len(prefixo) - len(prefixo.lstrip(" ,;"))
    return inicio, inicio + len(objeto)


def _consulta_significado_do_ato(texto: str) -> bool:
    return _intervalo_objeto_consulta_significado(texto) is not None


def _para_inicial_e_adjunto(texto: str) -> bool:
    """Distingue preposição de imperativo pela oração, antes do léxico.

    O infinitivo de finalidade ou uma oração com sujeito/futuro/pergunta
    após o complemento não são objetos do verbo parar. Não escolhe ação,
    alvo ou executor. Fronteiras independentes continuam na segmentação.
    """
    t = _normalizar_p0_ato_fala(texto)
    if not re.match(r"^para\s+", t):
        return False
    # O conteúdo de um nome literal não pode se tornar sujeito da oração.
    pares = mapear_pares_aspas_globais(t) or {}
    for inicio, fim in sorted(pares.items(), reverse=True):
        t = t[:inicio] + " " * (fim - inicio + 1) + t[fim + 1:]
    complemento = t[5:].strip()
    # ``devagar`` é advérbio; o sufixo isolado não o torna infinitivo.
    if re.match(
        r"(?!(?:devagar)\b)(?:[a-z]+(?:ar|er|ir)|"
        r"(?:re|com|de|dis|pro|su|trans|inter|ante|contra|justa|pos)?por)\b", complemento,
    ):
        return True
    # A oração principal pode vir após um adjunto nominal, com ou sem
    # vírgula. Causais/relativas pertencem ao complemento de uma ordem
    # ("para a música porque eu vou dormir"), não provam finalidade.
    matriz = re.search(
        r"\s+(?:(?:eu|voce|tu|ele|ela|nos|voces|eles|elas|a\s+gente)\s+|"
        r"(?:vou|vai|vamos|vao|irei|iremos)\s+[a-z]+(?:ar|er|ir|or)\b|"
        r"(?:qual|quais|como|quem|onde|quando|por\s+que)\b)",
        complemento,
    )
    if matriz is None:
        return False
    adjunto = complemento[:matriz.start()].strip(" ,")
    return bool(adjunto) and not re.search(
        r"[;.!?]|\b(?:porque|pois|que|se|senao|mas|e)\b", adjunto,
    )


def analisar_protecao_operacional(
    texto: str,
    *,
    normalizar_texto: Callable[[str], str] | None = None,
) -> Dict[str, Any]:
    """Lê negação, hipótese e pergunta antes de qualquer intenção prática."""
    texto = remover_conector_discursivo_inicial(texto)
    normalizar = normalizar_texto if callable(normalizar_texto) else (
        lambda valor: str(valor or "").casefold().strip()
    )
    t = re.sub(r"\s+", " ", str(normalizar(texto) or "")).strip()
    neutra = {
        "bloqueia_execucao": False,
        "modalidade": "",
        "natureza_acao": "nenhuma",
        "motivo": "",
    }
    if not t:
        return neutra
    if texto_e_citacao_integral(texto):
        return {
            "bloqueia_execucao": True,
            "modalidade": "conversa",
            "natureza_acao": "mencao_operacional",
            "motivo": "citação integral é conteúdo mencionado, não pedido de execução",
        }
    from mente_laylay.cognicao.qualificacao_intencao import qualificar_intencao_por_capacidades
    qualificacao = qualificar_intencao_por_capacidades(texto)
    if qualificacao is not None:
        return {
            "bloqueia_execucao": True,
            "modalidade": "conversa",
            "natureza_acao": "transformacao_conversacional",
            "motivo": "entrega textual qualificada pelo contrato da capacidade, sem destino externo",
            "qualificacao_intencao": qualificacao.como_dict(),
        }
    if tipo_transformacao_conversacional(texto):
        return {
            "bloqueia_execucao": True,
            "modalidade": "conversa",
            "natureza_acao": "transformacao_conversacional",
            "motivo": "pedido de transformação da conversa, não de efeito externo",
        }
    permissiva = re.match(
        r"^(?:(?:deixa|deixe)(?:\s+(?P<agente>eu)\b|[-\s]+me\b)|me\s+(?:deixa|deixe)\b)\s*(?P<complemento>.*)",
        re.sub(r"\s+", " ", unicodedata.normalize('NFC', texto).casefold()).strip())
    infinitivo = False
    if permissiva and not permissiva['agente']:
        from mente_laylay.cognicao.morfologia_oracao import consultar_morfologia
        for palavra in re.findall(r'[^\W\d_]+', permissiva['complemento'])[:3]:
            if palavra in {'me', 'te', 'se', 'nos', 'vos'}:
                # Clítico do infinitivo não troca seu agente pelo destinatário.
                continue
            tipo = consultar_morfologia(palavra)
            if tipo is None:
                infinitivo = True  # indisponibilidade não comprova delegação
                break
            if tipo&32 and re.fullmatch(r'[^\W\d_]*(?:ar|er|ir|or|ôr)', palavra):
                infinitivo = True
                break
            if not tipo&64:
                break
    if permissiva and (permissiva['agente'] or infinitivo):
        # A permissiva conserva o agente do complemento. Permitir que o
        # enunciador faça algo não delega essa ação ao executor da assistente.
        return {
            "bloqueia_execucao": True,
            "modalidade": "conversa",
            "natureza_acao": "permissiva_enunciador",
            "motivo": "ação do enunciador sob permissiva; não é delegação à assistente",
        }
    if _consulta_significado_do_ato(texto):
        return {
            "bloqueia_execucao": True,
            "modalidade": "pergunta",
            "natureza_acao": "mencao_operacional",
            "motivo": "consulta ao significado da expressão, não ao seu efeito",
        }
    if _inicio_condicao_nao_verificada(texto) is not None:
        return {
            "bloqueia_execucao": True,
            "modalidade": "deliberacao",
            "natureza_acao": "condicao_nao_verificada",
            "motivo": "a ação depende de condição não verificada neste pedido",
        }
    if _para_inicial_e_adjunto(texto):
        return {
            "bloqueia_execucao": True,
            "modalidade": "pergunta" if "?" in texto else "conversa",
            "natureza_acao": "adjunto_finalidade",
            "motivo": "preposição introduz finalidade; não é ordem de parar",
        }
    if re.search(
        r"^(?:nao|não)\s+\w+.*\b(?:(?:o\s+)?qu[eê]|qual|por que)\b",
        t,
    ):
        return {
            "bloqueia_execucao": True,
            "modalidade": "pergunta",
            "natureza_acao": "instrucao_ou_explicacao",
            "motivo": "pergunta negativa sobre ação",
        }
    if re.search(
        rf"^(?:nao|não)\s+(?:e|é|eh)\s+(?:para|pra)\s+"
        rf"(?:{_P0_VERBOS_INFINITIVO_OPERACIONAL})\b",
        t,
    ):
        if "?" in str(texto or ""):
            return {
                "bloqueia_execucao": True,
                "modalidade": "pergunta",
                "natureza_acao": "informativa_sobre_acao",
                "motivo": "pergunta sobre orientação operacional negada",
            }
        return {
            "bloqueia_execucao": True,
            "modalidade": "recusa",
            "natureza_acao": "cancelamento",
            "motivo": "negação declarativa de ação operacional",
        }
    if re.search(
        r"\b(?:acho que (?:eu )?vou|talvez|estou pensando em|to pensando em|"
        r"seria bom|seria legal|quem sabe|tenho vontade de|estou com vontade de|"
        r"to com vontade de|queria saber|se eu (?:pedir|quiser|mandar|falar|disser)|"
        r"quando (?:voce|você|eu|a gente)|caso (?:eu|voce|você|a gente))\b",
        t,
    ):
        return {
            "bloqueia_execucao": True,
            "modalidade": "deliberacao",
            "natureza_acao": "hipotetica",
            "motivo": "intenção hipotética ou reflexão",
        }
    moldura = _modalidade_moldura_pedido(t)
    if moldura in {"recusa", "pergunta"}:
        return {
            "bloqueia_execucao": True,
            "modalidade": moldura,
            "natureza_acao": "cancelamento" if moldura == "recusa" else "capacidade",
            "motivo": (
                "negação na oração pedida" if moldura == "recusa"
                else "pergunta sobre capacidade ou consequência; não é autorização"
            ),
        }
    if (
        re.search(
            r"^(?:voce|você|tu)\s+(?:pode|poderia|consegue|conseguiria|sabe)\s+(?:me\s+)?"
            r"(?:ver|olhar|olha|resume|resuma|resumir|mostrar|passar|criar|abrir|"
            r"fechar|apagar|tocar|ligar|desligar|mexer|organizar|procurar|"
            r"adicionar|acrescentar)\b",
            t,
        )
        and not re.search(r"\b(?:pra|para)\s+mim\b", t)
    ):
        return {
            "bloqueia_execucao": True,
            "modalidade": "pergunta",
            "natureza_acao": "capacidade",
            "motivo": "pergunta sobre capacidade; não é autorização",
        }
    if re.search(
        r"^(?:nao|não|nem)\s+(?:(?:e|é)\s+)?(?:precisa|precise|necessario|necessário)\s+"
        r"(?:me\s+)?(?:verificar|conferir|consultar|listar|olhar|ver|pesquisar|buscar)\b",
        t,
    ):
        return {
            "bloqueia_execucao": True,
            "modalidade": "recusa",
            "natureza_acao": "cancelamento",
            "motivo": "dispensa operacional explícita",
        }
    if re.search(
        r"^(?:nao|não|nunca|jamais)\s+(?:(?:pode|deve|vai)\s+)?(?:me\s+)?"
        # A mesma base lexical reconhece pedido e recusa. Preservam-se abaixo
        # as formas legadas adicionais, sem outra lista privada por domínio.
        rf"(?:{_P0_VERBOS_PEDIDO_DIRETO}|{_P0_VERBOS_INFINITIVO_OPERACIONAL}|"
        r"abre|abra|fecha|feche|liga|ligue|acende|desliga|desligue|toca|"
        r"toque|coloca|coloque|cria|crie|apaga|apague|remove|remova|deleta|"
        r"delete|move|mova|renomeia|renomeie|escreve|escreva|grava|grave|"
        r"adiciona|adicione|acrescenta|acrescente|"
        r"muda|ajusta|deixa|olha|olhe|veja|ver|captura|capture|mostra|"
        r"mostre|lista|liste|passa|passe|resume|resuma|explique|maximiza|maximize|"
        r"organiza|organize|pesquisa|pesquise|busca|busque|encontra|encontre|"
        r"leia|le|lê|ler|consulte|consulta|consultar|verifique|verifica|verificar)\b",
        t,
    ):
        return {
            "bloqueia_execucao": True,
            "modalidade": "recusa",
            "natureza_acao": "cancelamento",
            "motivo": "negação operacional",
        }
    # O pedido de procedimento é um ato discursivo, não uma capacidade do
    # executor. Reconhecer sua moldura + infinitivo não cadastra o verbo como
    # comando nem prova disponibilidade. O catálogo continua dono desta última.
    # Negação, hipótese e transformação acima conservam sua precedência.
    if _MOLDURA_PROCEDIMENTO.match(t):
        return {
            "bloqueia_execucao": True,
            "modalidade": "pergunta",
            "natureza_acao": "instrucao_ou_explicacao",
            "motivo": "pedido de procedimento; não é execução",
        }
    if re.search(
        r"^(?:como(?:\s+(?:eu\s+)?)?(?:faria|fa[cç]o|posso|poderia)?|"
        r"onde|quando|por\s+que|porque|qual\s+(?:a\s+)?forma\s+de|"
        r"o\s+que\s+(?:eu\s+)?(?:faria|fa[cç]o)|o\s+que\s+acontece\s+se)\b"
        r".*\b(?:abrir|fechar|ligar|desligar|tocar|colocar|criar|apagar|"
        r"remover|usar|fazer|resumir|explicar|ver|olhar|mostrar|passar|"
        r"adicionar|acrescentar)\b",
        t,
    ) or re.search(r"\b(?:queria|gostaria)\s+de\s+saber\s+como\b", t) or re.search(
        r"^como\s+(?:eu\s+)?(?:abriria|fecharia|criaria|apagaria|removeria|"
        r"tocaria|ligaria|desligaria|maximizaria|organizaria|usaria|faria|"
        r"adicionaria|acrescentaria)\b",
        t,
    ):
        return {
            "bloqueia_execucao": True,
            "modalidade": "pergunta",
            "natureza_acao": "instrucao_ou_explicacao",
            "motivo": "pergunta informativa sobre uma ação",
        }
    return neutra


def _eh_politica_condicional_abertura_observavel(
    texto: str,
    normalizar_texto: Callable[[str], str] | None = None,
) -> bool:
    """Reconhece a política atômica abrir-se-fechado/avisar-se-aberto.

    A condição negativa descreve o estado observado, não uma revogação da
    ordem. A moldura é deliberadamente estrita: exige as duas consequências,
    rejeita perguntas e não interpreta condicionais genéricos como autoridade.
    """
    bruto = re.sub(r"\s+", " ", str(texto or "")).strip()
    if not bruto or "?" in bruto:
        return False
    normalizar = normalizar_texto if callable(normalizar_texto) else (
        lambda valor: str(valor or "").casefold().strip()
    )
    t = re.sub(r"\s+", " ", str(normalizar(bruto) or "")).strip()
    return bool(re.fullmatch(
        r"se\s+(?:(?:o|a)\s+)?(?P<alvo>.+?)\s+(?:nao|não)\s+"
        r"estiver\s+abert[oa]\s*,?\s*(?:abre|abra)"
        r"(?:\s+(?:ele|ela|o\s+app|a\s+janela))?\s*"
        r"(?:[;,]\s*)?se\s+(?:ja|já)\s+estiver\s*,?\s*"
        r"(?:(?:so|só)\s+)?me\s+avisa[.!]*",
        t,
        flags=re.IGNORECASE,
    ))


def _classificar_modalidade_base(
    texto: str,
    *,
    normalizar_texto: Callable[[str], str] | None = None,
    texto_tem_comando_explicito: Callable[[str], bool] | None = None,
    confirmacao_contextual_valida: bool = False,
) -> Dict[str, Any]:
    bruto = str(texto or "").strip()
    normalizar = normalizar_texto if callable(normalizar_texto) else (lambda valor: str(valor or "").casefold().strip())
    t = re.sub(r"\s+", " ", str(normalizar(bruto) or "")).strip()
    resultado = {
        "id": time.time_ns(), "texto": bruto[:500], "normalizado": t[:500],
        "modalidade": "conversa", "confianca": 0.60,
        "motivo": "fala sem marcador operacional dominante", "ts": time.time(),
        "acao_explicita": False,
        "autoriza_execucao": False,
        "requer_esclarecimento": False,
        "depende_contexto": False,
        "natureza_acao": "nenhuma",
        "confirmacao_contextual_valida": bool(confirmacao_contextual_valida),
    }
    if not t:
        resultado.update(modalidade="vazio", confianca=1.0, motivo="entrada vazia")
        return resultado

    if _eh_politica_condicional_abertura_observavel(
        bruto,
        normalizar_texto=normalizar_texto,
    ):
        resultado.update(
            modalidade="comando",
            confianca=0.99,
            motivo="política condicional explícita de abertura e observação",
            acao_explicita=True,
            autoriza_execucao=True,
            natureza_acao="pedido_condicional",
        )
        return resultado

    # Adiamentos curtos encerram ou pausam a ação anterior. Embora comecem
    # por verbos no imperativo ("deixa", "vemos", "fazemos"), não autorizam
    # uma nova execução. Esta leitura precisa vir antes do detector geral de
    # imperativos para que "deixa para depois" não vire um comando sem alvo.
    if re.fullmatch(
        r"(?:melhor\s+)?(?:deixa|deixar|deixe|deixamos|vamos\s+deixar)"
        r"(?:\s+(?:isso|essa|esse|ela|ele))?\s+(?:pra|para)\s+depois|"
        r"(?:isso\s+)?(?:fica|pode\s+ficar)\s+(?:pra|para)\s+depois|"
        r"(?:a\s+gente\s+)?(?:ve|v[eê]|vemos|faz|fazemos)"
        r"(?:\s+isso)?\s+depois",
        t,
    ):
        resultado.update(
            modalidade="recusa",
            confianca=0.99,
            motivo="adiamento explícito sem autorização",
            natureza_acao="adiamento",
            depende_contexto=True,
            autoriza_execucao=False,
        )
        return resultado
    protecao = analisar_protecao_operacional(
        bruto,
        normalizar_texto=normalizar_texto,
    )
    if protecao["bloqueia_execucao"] and protecao["motivo"] == "pergunta negativa sobre ação":
        resultado.update(
            modalidade=protecao["modalidade"], confianca=0.99,
            motivo=protecao["motivo"], natureza_acao=protecao["natureza_acao"],
        )
        return resultado
    from mente_laylay.cognicao.referencias_linguagem import objeto_retificacao_assunto
    if objeto_retificacao_assunto(bruto) is not None or re.search(
        r"^(?:na verdade|eu quis dizer|quis dizer|nao lay|não lay|to falando de|estou falando de|"
        r"eu (?:nao|não) (?:pedi|perguntei|solicitei)|(?:nao|não) te pedi|"
        r"eu te perguntei|eu perguntei|como assim.+eu .*perguntei)\b",
        t,
    ):
        resultado.update(modalidade="correcao", confianca=0.99, motivo="reparação explícita", natureza_acao="correcao")
        return resultado
    if re.search(
        r"^(?:voce|você|tu)\s+(?:nao|não)\s+"
        r"(?:conseguiu|conseguil|consegue|conseguiu|pode|pôde)\b|"
        r"^(?:voce|você|tu)\s+(?:falhou|errou)\b",
        t,
    ):
        resultado.update(
            modalidade="reacao",
            confianca=0.99,
            motivo="observação sobre resultado anterior; não autoriza nova execução",
            natureza_acao="feedback_resultado",
            depende_contexto=True,
            autoriza_execucao=False,
        )
        return resultado
    if protecao["bloqueia_execucao"]:
        resultado.update(
            modalidade=protecao["modalidade"],
            confianca=0.98 if protecao["modalidade"] != "deliberacao" else 0.97,
            motivo=protecao["motivo"],
            natureza_acao=protecao["natureza_acao"],
            depende_contexto=protecao["modalidade"] == "recusa",
            requer_esclarecimento=protecao["natureza_acao"] == "capacidade",
        )
        if protecao.get('qualificacao_intencao'):
            resultado['qualificacao_intencao'] = protecao['qualificacao_intencao']
        return resultado

    # ROOT_AUTORIDADE_RESTAURACAO_V1_20260823
    # A fala atual fornece autoridade. O alvo continua dependendo de contexto
    # operacional válido no domínio proprietário; este classificador não
    # inventa alvo, não consulta lixeira e não contorna a P0.
    if texto_pede_restauracao_contextual(t):
        resultado.update(
            modalidade="comando",
            confianca=0.99,
            motivo="pedido explícito de restauração contextual",
            acao_explicita=True,
            autoriza_execucao=True,
            depende_contexto=True,
            natureza_acao="pedido_direto",
        )
        return resultado

    if re.match(
        r"^(?:eu\s+)?(?:achei|pensei|entendi)\s+que\s+(?:voc[eê]|tu)\s+ia\s+"
        r"(?:colocar|tocar|abrir|fechar|ligar|desligar|fazer|executar)\b",
        t,
    ):
        resultado.update(
            modalidade="reacao", confianca=0.99,
            motivo="expectativa sobre ação passada; não autoriza execução",
            natureza_acao="decepcao",
        )
        return resultado

    decisao_curta = classificar_confirmacao_local(t)
    # Verbos curtos podem confirmar uma pendência ("abre") ou iniciar um
    # comando que ainda carece de alvo. Sem pendência válida, deixamos o
    # classificador operacional decidir e pedir o alvo, em vez de convertê-los
    # em confirmação social.
    verbo_operacional_sem_contexto = bool(re.fullmatch(
        r"(?:abre|coloca|toca|play|da play|fecha|liga|desliga|apaga|remove)",
        t,
    ))
    if decisao_curta is True and (
        confirmacao_contextual_valida or not verbo_operacional_sem_contexto
    ):
        resultado.update(
            modalidade="confirmacao", confianca=0.98,
            motivo=("confirmação ligada a pendência ativa" if confirmacao_contextual_valida else "confirmação social sem pendência acionável"),
            natureza_acao="confirmacao_contextual",
            depende_contexto=True,
            autoriza_execucao=bool(confirmacao_contextual_valida),
        )
        return resultado
    if decisao_curta is False:
        resultado.update(modalidade="recusa", confianca=0.98, motivo="recusa curta explícita")
        return resultado
    if re.fullmatch(
        r"(?:h+m+|hum+|entendi|tendi|ta bom|tá bom|ah ta|ah tá|ata|nossa|"
        r"caramba|pois e|pois é|e ne|e né|ne|né)(?: entao| então)?",
        t,
    ):
        resultado.update(modalidade="reacao", confianca=0.92, motivo="reação curta à fala anterior")
        return resultado
    # Repetição curta no imperativo é uma ordem contextual completa. A camada
    # de continuidade ainda decide se o recibo anterior é reexecutável; esta
    # classificação fornece apenas a autoridade da fala atual. Expressões como
    # "obrigado de novo" não casam e continuam conversacionais.
    if re.fullmatch(
        r"(?:tenta|tente|repete|repita|faz|fa[cç]a)\s+"
        r"(?:de\s+novo|novamente|outra\s+vez)",
        t,
    ):
        resultado.update(
            modalidade="comando",
            confianca=0.99,
            motivo="pedido explícito de repetição contextual",
            acao_explicita=True,
            autoriza_execucao=True,
            depende_contexto=True,
            natureza_acao="pedido_direto",
        )
        return resultado
    if re.fullmatch(
        r"(?:essa|esse|esta|este|isso)\s+(?:tambem|também)",
        t,
    ):
        resultado.update(
            modalidade="comando",
            confianca=0.97,
            motivo="continuação aditiva contextual explícita",
            acao_explicita=True,
            autoriza_execucao=True,
            depende_contexto=True,
            natureza_acao="pedido_direto",
        )
        return resultado
    # O usuário pode mencionar o nome da playlist sem repetir a palavra
    # "playlist": "quais músicas eu tenho em Kamaitachi" ainda é uma
    # consulta ao catálogo local, não uma pergunta factual para a conversa.
    if re.search(r"\b(?:quais|quantas|lista|listar|liste|mostra|mostrar|mostre)\b", t) and re.search(
        r"\b(?:musicas|músicas|faixas)\b", t
    ) and re.search(
        r"\b(?:eu\s+tenho|tenho|tem|salvas?|guardadas?|em|na|no|da|do)\b", t
    ):
        resultado.update(
            modalidade="comando", confianca=0.98,
            motivo="consulta explícita às faixas de uma playlist local",
            acao_explicita=True, autoriza_execucao=True, natureza_acao="consulta",
        )
        return resultado

    # Inventários locais são consultas operacionais, mesmo quando formulados
    # como pergunta. Sem esta distinção, "quais minhas playlists" cai na
    # conversa generativa e a LLM pode inventar nomes em vez de ler o arquivo.
    inventario = recurso_inventario_pedido(t)
    if inventario == "playlist":
        resultado.update(
            modalidade="comando", confianca=0.99,
            motivo="consulta explícita ao inventário local de playlists",
            acao_explicita=True, autoriza_execucao=True, natureza_acao="consulta",
        )
        return resultado
    if inventario == "email":
        resultado.update(
            modalidade="comando", confianca=0.99,
            motivo="consulta explícita à caixa de e-mail",
            acao_explicita=True, autoriza_execucao=True, natureza_acao="consulta",
        )
        return resultado
    # Consultas a estado local são operações de leitura. Elas precisam chegar
    # ao especialista determinístico em vez de cair na conversa generativa.
    if (
        re.search(
            r"\b(?:como\s+(?:esta|está|ta|tá|ficou|se\s+encontra)|"
            r"qual\s+(?:e|é)\s+(?:o\s+)?(?:status|estado)|"
            r"mostra|mostrar|consulta|consultar|status|estado)\b",
            t,
        )
        and re.search(r"\b(?:lampada|lâmpada|luz|tomada|ventilador|dispositivo|aparelho|iot)\b", t)
    ) or re.search(
        r"\b(?:quais|que|lista|listar|mostra|mostrar)\b.*\b(?:programas|aplicativos|apps|janelas)\b.*\b(?:abert[oa]s?|rodando|execucao|execução)\b",
        t,
    ):
        resultado.update(
            modalidade="comando", confianca=0.99,
            motivo="consulta explícita a estado local",
            acao_explicita=True, autoriza_execucao=True, natureza_acao="consulta",
        )
        return resultado
    if texto_pede_aba_anterior(t, permitir_cadeia=True):
        resultado.update(
            modalidade="comando",
            confianca=0.99,
            motivo="navegação explícita para a aba anterior",
            acao_explicita=True,
            autoriza_execucao=True,
            natureza_acao="pedido_direto",
        )
        return resultado
    if texto_pede_avanco_midia_via_vai(t, permitir_cadeia=True):
        resultado.update(
            modalidade="comando", confianca=0.99,
            motivo="controle explícito da mídia atual",
            acao_explicita=True, autoriza_execucao=True, natureza_acao="pedido_direto",
        )
        return resultado
    if re.fullmatch(
        r"(?:(?:para|pare|pausa|pause)\s+(?:a\s+)?m[uú]sica|"
        r"(?:volta|retoma|continua)\s+(?:a\s+)?(?:tocar|m[uú]sica)|"
        r"(?:pr[oó]xima)(?:\s+(?:m[uú]sica|faixa))?|"
        r"volta\s+(?:para|pra)\s+(?:a\s+)?anterior|"
        r"(?:m[uú]sica|faixa)\s+anterior)"
        r"[.!?]*",
        t,
    ):
        resultado.update(
            modalidade="comando", confianca=0.99,
            motivo="controle explícito da mídia atual",
            acao_explicita=True, autoriza_execucao=True, natureza_acao="pedido_direto",
        )
        return resultado
    if re.search(
        r"^(?:(?:lay|laylay)[, ]+)?(?:por\s+favor\s+)?(?:"
        r"me\s+lembra(?:\s+(?:de|pra|para))?|"
        r"lembra(?:-me)?\s+(?:de|pra|para)|me\s+avisa|"
        r"cria\s+(?:um\s+)?lembrete|agende|agendar)\b",
        t,
    ):
        resultado.update(
            modalidade="comando", confianca=0.99, motivo="pedido explícito de agendamento",
            acao_explicita=True, autoriza_execucao=True, natureza_acao="pedido_direto",
        )
        return resultado
    if re.search(
        r"^(?:o\s+que\s+(?:essa|esta)\s+(?:pagina|página|site|video|vídeo|aba)\b|"
        r"(?:(?:me|pra\s+mim|para\s+mim)\s+)?"
        r"(?:resume|resuma|resumir|leia|ler|verifique|explica|explique)\b.*"
        r"\b(?:pagina|página|site|video|vídeo|aba)\b)",
        t,
    ):
        resultado.update(
            modalidade="comando", confianca=0.97,
            motivo="consulta explícita de conteúdo atual",
            acao_explicita=True, autoriza_execucao=True, natureza_acao="consulta",
        )
        return resultado
    if re.search(
        r"^(?:o\s+que\s+(?:tem|ha|há|aparece)\s+(?:na|em)\s+(?:minha\s+)?tela\b|"
        r"(?:olha|olhe|veja|ver|captura|capture)\b.*\b(?:minha\s+)?tela\b|"
        r"tira\s+(?:um\s+)?print\b)",
        t,
    ):
        resultado.update(
            modalidade="comando", confianca=0.99,
            motivo="consulta visual explícita da tela atual",
            acao_explicita=True, autoriza_execucao=True, natureza_acao="consulta",
        )
        return resultado
    if re.search(
        r"^(?:(?:me\s+)?(?:passa|passe|mostra|mostre|fala|fale|diz|diga|"
        r"repete|repita)\b.*\bbriefing\b|"
        r"qual\s+(?:(?:e|é)\s+)?(?:o\s+)?briefing\b)",
        t,
    ):
        resultado.update(
            modalidade="comando", confianca=0.99,
            motivo="consulta explícita ao briefing observado",
            acao_explicita=True, autoriza_execucao=True, natureza_acao="consulta",
        )
        return resultado
    if re.search(
        r"^(?:pesquisa|pesquisar|busca|buscar|procura|procurar|encontra|encontre|"
        r"acha|ache|localiza|localize)\b\s+.+|"
        r"^(?:pula|pule|passa|tira|remove)\b.*\b(?:anuncio|anúncio|propaganda)\b|"
        r"^(?:proxima|próxima)\s+(?:musica|música|faixa)|^(?:musica|música)\s+anterior|"
        r"^(?:olha|veja|ver|captura|capture)\b.*\b(?:minha\s+)?tela\b|^tira\s+(?:um\s+)?print\b|"
        r"^(?:trava|bloqueia)\b.*\b(?:pc|computador|tela)\b|"
        r"^(?:volume\s+(?:maximo|máximo|minimo|mínimo|mudo|\d{1,3})|mute|mudo|desmuta)\b",
        t,
    ):
        resultado.update(
            modalidade="comando", confianca=0.98,
            motivo="comando determinístico explícito",
            acao_explicita=True, autoriza_execucao=True, natureza_acao="pedido_direto",
        )
        return resultado

    # Um desejo formulado como estado imediato continua sendo um pedido
    # direto quando o usuário explicita que quer o alvo aberto ``agora``.
    # Sem esse marcador temporal, frases como "seria legal ter..." continuam
    # deliberativas e não concedem autorização.
    if re.fullmatch(
        r"(?:eu\s+)?(?:queria|gostaria)\s+que\s+(?:(?:o|a)\s+)?"
        r".+?\s+estivesse\s+abert[oa]\s+agora[.!?]*",
        t,
    ):
        resultado.update(
            modalidade="comando", confianca=0.96,
            motivo="estado operacional imediato pedido explicitamente",
            acao_explicita=True, autoriza_execucao=True,
            natureza_acao="pedido_direto",
        )
        return resultado
    if re.match(
        r"^(?:troca|troque|muda|mude|altera|altere|remarca|remarque)\b"
        r".*\b(?:amanh[ãa]|hoje|\d{1,2}(?::\d{2}|\s+horas?))\b",
        t,
    ):
        resultado.update(
            modalidade="comando", confianca=0.96,
            motivo="reagendamento contextual com novo horário explícito",
            acao_explicita=True, autoriza_execucao=True,
            depende_contexto=True, natureza_acao="pedido_direto",
        )
        return resultado

    # Perguntas de conhecimento ou capacidade são respondidas; não executadas.
    if re.search(
        r"\b(?:voce|você)\s+(?:viu|conhece|soube|sabe\s+(?:o\s+que|quem|como)|"
        r"tem\s+capacidade|e\s+capaz|é\s+capaz)|\b(?:ja|já)\s+ouviu\s+falar\b",
        t,
    ):
        resultado.update(modalidade="pergunta", confianca=0.98, motivo="pergunta sobre conhecimento ou capacidade", natureza_acao="capacidade")
        return resultado
    pedido_polido = _modalidade_moldura_pedido(t) == "comando"
    pedido_para_mim = bool(re.search(
        r"^(?:voce|você)\s+(?:pode|poderia|consegue|conseguiria)\s+.*\b(?:pra|para)\s+mim\b",
        t,
    ))
    # Pedido, fronteira entre atos e proteção P0 devem reconhecer a mesma
    # oração diretiva. Uma lista menor aqui perdia inclusive verbos que a
    # própria P0 já conhecia (ajuste, renomeie, minimize), e impedia separar
    # comandos conjuntos. O léxico não resolve capacidade, alvo ou efeito.
    imperativo_direto = (bool(_P0_PEDIDO_DIRETO_INICIAL.match(t))
                         or referencia_resposta_para_nota(t) is not None)
    # Verbos do corpo entram na mesma classificação de ato e nas mesmas
    # proteções P0. A gramática de domínio só fornece o alvo implícito (a
    # própria ponte), nunca uma segunda política de autorização.
    from mente_laylay.cognicao.gramatica_corpo import analisar_pedido_corporal
    from mente_laylay.cognicao.comandos_pagina import detectar_comando_pagina
    from mente_laylay.cognicao.comandos_apresentacao import detectar_comando_apresentacao
    pedido_corporal = analisar_pedido_corporal(t)
    imperativo_direto = imperativo_direto or bool(
        pedido_corporal or detectar_comando_pagina(bruto) or detectar_comando_apresentacao(bruto)
    )
    comando_detectado = False
    if callable(texto_tem_comando_explicito):
        try:
            comando_detectado = bool(texto_tem_comando_explicito(t))
        except Exception:
            comando_detectado = False
    capacidade_ambigua = bool(re.search(
        r"^(?:voce|você)\s+(?:pode|poderia|consegue|conseguiria)\s+(?:me\s+)?"
        r"(?:abrir|fechar|ligar|desligar|tocar|colocar|criar|apagar|ler|ver|olhar|mostrar|passar|verificar|resumir|"
        r"encontrar|achar|localizar)\b",
        t,
    )) and not pedido_para_mim
    if capacidade_ambigua:
        resultado.update(
            modalidade="pergunta", confianca=0.88,
            motivo="pedido de capacidade ambíguo; execução não presumida",
            natureza_acao="capacidade", requer_esclarecimento=True,
        )
        return resultado
    if imperativo_direto or pedido_polido or pedido_para_mim or comando_detectado:
        palavras = t.split()
        alvo_pronominal = bool(re.search(r"\b(?:ele|ela|isso|essa|esse|aquela|aquele)\b", t))
        alvo_ausente = len(palavras) <= 1
        # C1-B: em ``maximiza`` a ação mutante está explícita no turno atual.
        # O alvo continua pendente e só pode ser fornecido pelo contexto tipado;
        # esta exceção não transforma outros verbos sem alvo em autorização.
        acao_eliptica_contextual_autorizada = bool(
            alvo_ausente
            and (t == "maximiza" or pedido_corporal)
        )
        resultado.update(
            modalidade="comando",
            confianca=0.98 if (imperativo_direto or pedido_para_mim) and not alvo_ausente else 0.82,
            motivo="pedido prático explícito" if not alvo_ausente else "verbo operacional sem alvo",
            acao_explicita=True,
            autoriza_execucao=(
                not alvo_ausente
                or acao_eliptica_contextual_autorizada
            ),
            requer_esclarecimento=alvo_ausente,
            depende_contexto=alvo_pronominal or alvo_ausente,
            natureza_acao="pedido_direto",
        )
        return resultado

    # "Você consegue abrir X?" sem "para mim" é ambíguo: pode ser teste de
    # capacidade. A Laylay responde ou esclarece, mas não age por suposição.
    interrogativos = r"(?:como|qual|quais|quem|quando|onde|porque|por que|o que|que tal|vamos fazer o que)"
    from mente_laylay.cognicao.referencias_linguagem import texto_fora_de_citacoes

    if "?" in texto_fora_de_citacoes(bruto) or re.search(rf"^(?:e\s+|mas\s+|entao\s+)?{interrogativos}\b", t):
        resultado.update(modalidade="pergunta", confianca=0.94, motivo="pergunta nova")
        return resultado
    if re.search(r"\b(?:obrigado|obrigada|valeu|gostei|adorei|odeio|nao gosto|não gosto)\b", t):
        resultado.update(modalidade="reacao", confianca=0.88, motivo="reação ou preferência")
    return resultado


_PERGUNTA_RECIPROCA_FINAL = re.compile(
    r"(?:[,;]\s*|\s+)"
    r"(?P<sufixo>(?:(?:mas\s+)?e\s+)?(?:"
    r"(?:o|a)\s+(?:seu|sua|teu|tua)|"
    r"(?:voc[eê]|tu)|"
    r"(?:do|da)\s+(?:seu|teu)\s+lado|"
    r"por\s+a[ií]|"
    r"como\s+(?:foi|est[aá]|t[aá])\s+(?:(?:o|a)\s+)?(?:seu|sua|teu|tua)"
    r"))\?\s*$",
    flags=re.IGNORECASE,
)


def texto_tem_pergunta_reciproca_apos_resposta(texto: str) -> bool:
    """Reconhece respostas seguidas de pergunta elíptica: ``estou bem, e o seu?``."""
    t = re.sub(r"\s+", " ", str(texto or "").strip().casefold())
    if not t.endswith("?"):
        return False
    reciproca = _PERGUNTA_RECIPROCA_FINAL.search(t)
    if not reciproca:
        return False
    prefixo = t[:reciproca.start()].strip(" ,;")
    return len(prefixo.split()) >= 2


_CLASSES_MUSICA_OWNED = frozenset({
    "pedido_direto",
    "consulta_estado",
    "referencia_ambigua",
})

def _normalizar_operacional_ato(
    texto: str,
    normalizar_texto: Callable[[str], str] | None,
) -> str:
    normalizar = normalizar_texto if callable(normalizar_texto) else (
        lambda valor: str(valor or "").casefold().strip()
    )
    return re.sub(r"\s+", " ", str(normalizar(texto) or "")).strip()

def _detector_lexical_ancorado(
    texto: str,
    *,
    normalizar_texto: Callable[[str], str] | None,
    texto_tem_comando_explicito: Callable[[str], bool] | None,
) -> bool:
    """
    R9b: o detector amplo só complementa a gramática quando o verbo
    operacional está ancorado no começo do ATO atual.
    """
    if not callable(texto_tem_comando_explicito):
        return False

    t = _normalizar_operacional_ato(texto, normalizar_texto)
    t = re.sub(r"^(?:agora|entao)\s+", "", t).strip()
    if not t:
        return False

    try:
        if not bool(texto_tem_comando_explicito(t)):
            return False
    except Exception:
        return False

    return bool(_VERBOS_COMANDO.match(t))

def _compor_atomo_base(
    texto: str,
    *,
    normalizar_texto: Callable[[str], str] | None,
    texto_tem_comando_explicito: Callable[[str], bool] | None,
    confirmacao_contextual_valida: bool,
) -> Dict[str, Any]:
    """
    R9a: produz contrato atômico SEM reentrar na composição.
    """
    def detector_local(valor: str) -> bool:
        return _detector_lexical_ancorado(
            valor,
            normalizar_texto=normalizar_texto,
            texto_tem_comando_explicito=texto_tem_comando_explicito,
        )

    base = dict(
        _classificar_modalidade_base(
            texto,
            normalizar_texto=normalizar_texto,
            texto_tem_comando_explicito=detector_local,
            confirmacao_contextual_valida=confirmacao_contextual_valida,
        )
        or {}
    )

    modal = str(base.get("modalidade") or "conversa")
    normalizado = str(
        base.get("normalizado")
        or _normalizar_operacional_ato(texto, normalizar_texto)
        or ""
    ).strip()

    segmento = {
        "indice": 0,
        "texto": normalizado[:300],
        "modalidade": modal,
        "confianca": float(base.get("confianca") or 0.0),
        "motivo": str(base.get("motivo") or ""),
        "autoriza_execucao": bool(base.get("autoriza_execucao")),
        "acao_explicita": bool(base.get("acao_explicita")),
        "requer_esclarecimento": bool(
            base.get("requer_esclarecimento")
        ),
        "depende_contexto": bool(base.get("depende_contexto")),
        "natureza_acao": str(base.get("natureza_acao") or "nenhuma"),
    }

    base.update(
        modalidade=modal,
        modalidade_geral=modal,
        ato_principal=modal,
        atos=[modal],
        segmentos=[segmento],
        texto_operacional=normalizado[:500] if modal == "comando" else "",
        texto_conversacional="" if modal == "comando" else normalizado[:500],
        origem_modalidade="atomico_base",
    )
    return base

def _aplicar_p0_atomico(
    texto: str,
    resultado: Dict[str, Any],
    *,
    normalizar_texto: Callable[[str], str] | None,
    texto_tem_comando_explicito: Callable[[str], bool] | None,
) -> Dict[str, Any]:
    """
    Mantém a proteção soberana, mas no nível do ato.
    """
    resultado = dict(resultado or {})
    # Esta é a única condição negativa hoje representada como contrato
    # operacional próprio. ``não estiver aberta`` descreve a observação que
    # habilita ``abre``; não revoga a ordem. A gramática estrita já rejeitou
    # perguntas, hipóteses pessoais e qualquer consequência diferente.
    if (
        resultado.get("autoriza_execucao") is True
        and str(resultado.get("modalidade") or "").casefold() == "comando"
        and _eh_politica_condicional_abertura_observavel(
            texto,
            normalizar_texto=normalizar_texto,
        )
    ):
        return resultado
    protecao = _protecao_p0_ato_fala(
        texto,
        normalizar_texto=normalizar_texto,
    )
    if protecao:
        normalizado = _normalizar_p0_ato_fala(texto, normalizar_texto)
        modalidade = str(protecao.get("modalidade") or "conversa")
        natureza = str(protecao.get("natureza_acao") or "nenhuma")
        motivo = str(
            protecao.get("motivo")
            or "ato de fala sem autorização"
        )
        requer = bool(protecao.get("requer_esclarecimento"))

        resultado.update(
            modalidade=modalidade,
            modalidade_geral=modalidade,
            ato_principal=modalidade,
            atos=[modalidade],
            segmentos=[{
                "indice": 0,
                "texto": normalizado[:300],
                "modalidade": modalidade,
                "confianca": 0.99,
                "motivo": motivo,
                "autoriza_execucao": False,
                "acao_explicita": False,
                "requer_esclarecimento": requer,
                "depende_contexto": modalidade == "recusa",
                "natureza_acao": natureza,
            }],
            texto_operacional="",
            texto_conversacional=normalizado[:500],
            acao_explicita=False,
            autoriza_execucao=False,
            requer_esclarecimento=requer,
            depende_contexto=(
                bool(resultado.get("depende_contexto"))
                or modalidade == "recusa"
            ),
            natureza_acao=natureza,
            motivo=motivo,
            motivo_decisao=motivo,
            confianca=max(
                float(resultado.get("confianca") or 0.0), 0.99
            ),
        )

        if natureza.casefold() in _NATUREZAS_VETO_MONOTONICO:
            return aplicar_veto_canonico(
                resultado,
                texto=texto,
                modalidade=modalidade,
                natureza=natureza,
                motivo=motivo,
                requer_esclarecimento=requer,
                origem_veto="p0_ato_fala_atomico",
            )
        return resultado

    detector_ancorado = _detector_lexical_ancorado(
        texto,
        normalizar_texto=normalizar_texto,
        texto_tem_comando_explicito=texto_tem_comando_explicito,
    )
    if (
        resultado.get("autoriza_execucao") is not True
        and str(resultado.get("modalidade") or "").casefold() == "recusa"
        and detector_ancorado
    ):
        return aplicar_veto_canonico(
            resultado,
            texto=texto,
            modalidade="recusa",
            natureza=str(
                resultado.get("natureza_acao") or "cancelamento"
            ),
            motivo=str(
                resultado.get("motivo") or "recusa operacional"
            ),
            requer_esclarecimento=bool(
                resultado.get("requer_esclarecimento")
            ),
            origem_veto="recusa_operacional_historica_atomica",
        )

    if resultado.get("autoriza_execucao") is True:
        negacao = analisar_negacao_interna_conservadora(texto)
        if negacao.get("bloqueia"):
            return aplicar_veto_canonico(
                resultado,
                texto=texto,
                modalidade="recusa",
                natureza="ambiguidade_polaridade_interna",
                motivo=(
                    "negação interna sem decomposição operacional segura; "
                    "execução não presumida"
                ),
                requer_esclarecimento=True,
                origem_veto="negacao_interna_stt_atomica",
            )

    return resultado

def _classificar_atomo_geral(
    texto: str,
    *,
    normalizar_texto: Callable[[str], str] | None,
    texto_tem_comando_explicito: Callable[[str], bool] | None,
    confirmacao_contextual_valida: bool,
) -> Dict[str, Any]:
    base = _compor_atomo_base(
        texto,
        normalizar_texto=normalizar_texto,
        texto_tem_comando_explicito=texto_tem_comando_explicito,
        confirmacao_contextual_valida=confirmacao_contextual_valida,
    )
    return _aplicar_p0_atomico(
        texto,
        base,
        normalizar_texto=normalizar_texto,
        texto_tem_comando_explicito=texto_tem_comando_explicito,
    )

def _contrato_musical_direto(
    texto_estrutural: str,
    cand: Any,
) -> Dict[str, Any]:
    classe = str(getattr(cand, "classe", "") or "")
    operacao = str(getattr(cand, "operacao", "") or "")
    regra = str(getattr(cand, "regra", "") or "")
    motivo = str(getattr(cand, "motivo", "") or regra)

    if classe == "pedido_direto":
        modalidade = "comando"
        auth = bool(getattr(cand, "evidencia_diretiva", False))
        acao = auth
        natureza = "pedido_direto"
    elif classe == "consulta_estado":
        modalidade = "pergunta"
        auth = False
        acao = False
        natureza = "consulta_estado"
    elif classe == "referencia_ambigua":
        modalidade = "conversa"
        auth = False
        acao = False
        natureza = "nenhuma"
    else:
        raise ValueError(
            f"classe musical não-owned no contrato direto: {classe!r}"
        )

    depende = bool(getattr(cand, "depende_contexto", False))
    return {
        "texto": texto_estrutural[:500],
        "normalizado": str(
            getattr(cand, "normalizado", "")
            or texto_estrutural
        )[:500],
        "modalidade": modalidade,
        "modalidade_geral": modalidade,
        "ato_principal": modalidade,
        "atos": [modalidade],
        "confianca": 0.99,
        "motivo": f"gramatica_musical:{regra}:{motivo}",
        "motivo_decisao": f"gramatica_musical:{regra}:{motivo}",
        "acao_explicita": acao,
        "autoriza_execucao": auth,
        "requer_esclarecimento": False,
        "depende_contexto": depende,
        "natureza_acao": natureza,
        "operacao_candidata": operacao,
        "somente_leitura": bool(
            getattr(cand, "somente_leitura", False)
        ),
        "segmentos": [{
            "indice": 0,
            "texto": texto_estrutural[:300],
            "modalidade": modalidade,
            "confianca": 0.99,
            "motivo": f"gramatica_musical:{regra}",
            "autoriza_execucao": auth,
            "acao_explicita": acao,
            "requer_esclarecimento": False,
            "depende_contexto": depende,
            "natureza_acao": natureza,
        }],
        "texto_operacional": (
            texto_estrutural[:500] if modalidade == "comando" else ""
        ),
        "texto_conversacional": (
            "" if modalidade == "comando" else texto_estrutural[:500]
        ),
        "origem_modalidade": "gramatica_musical_estrutural",
    }

def _fallback_musical_protegido(
    texto_estrutural: str,
    cand: Any,
    *,
    normalizar_texto: Callable[[str], str] | None,
) -> Dict[str, Any]:
    regra = str(getattr(cand, "regra", "") or "")
    t = str(texto_estrutural or "").strip().casefold()

    if regra == "negacao_inicial" or t.startswith(
        ("nao ", "não ", "nunca ", "jamais ", "nem ")
    ):
        modalidade = "recusa"
    elif regra == "pergunta" or t.endswith("?"):
        modalidade = "pergunta"
    else:
        modalidade = "conversa"

    natureza = "protegida"
    motivo = str(
        getattr(cand, "motivo", "")
        or "proteção musical fail-closed"
    )
    normalizado = _normalizar_operacional_ato(
        texto_estrutural, normalizar_texto
    )
    depende = modalidade == "recusa"

    return {
        "texto": texto_estrutural[:500],
        "normalizado": normalizado[:500],
        "modalidade": modalidade,
        "modalidade_geral": modalidade,
        "ato_principal": modalidade,
        "atos": [modalidade],
        "segmentos": [{
            "indice": 0,
            "texto": texto_estrutural[:300],
            "modalidade": modalidade,
            "confianca": 0.99,
            "motivo": motivo,
            "autoriza_execucao": False,
            "acao_explicita": False,
            "requer_esclarecimento": False,
            "depende_contexto": depende,
            "natureza_acao": natureza,
            "veto_execucao_operacional": True,
        }],
        "texto_operacional": "",
        "texto_conversacional": texto_estrutural[:500],
        "acao_explicita": False,
        "autoriza_execucao": False,
        "requer_esclarecimento": False,
        "depende_contexto": depende,
        "natureza_acao": natureza,
        "motivo": motivo,
        "motivo_decisao": motivo,
        "origem_modalidade": "gramatica_musical_guard",
        "veto_execucao_operacional": True,
        "origem_veto_execucao_operacional": "gramatica_musical_guard",
    }

def _classificar_ato_estrutural(
    texto_estrutural: str,
    *,
    normalizar_texto: Callable[[str], str] | None,
    texto_tem_comando_explicito: Callable[[str], bool] | None,
    confirmacao_contextual_valida: bool,
) -> Dict[str, Any]:
    """
    B/B2/C: ownership na representação estrutural.
    Relevância nunca vira autoridade.
    """
    # O conector liga este ato ao discurso, não muda sua modalidade. O caller
    # conserva o trecho completo no segmento e no mapa de fontes originais.
    texto_estrutural = remover_conector_discursivo_inicial(texto_estrutural)
    _, texto_estrutural = separar_adjunto_pessoal_inicial(texto_estrutural)
    if moldura_narrativa_inicial(texto_estrutural):
        return aplicar_veto_canonico({}, texto=texto_estrutural,
            modalidade='conversa', natureza='mencao_ficcional',
            motivo='oração sob moldura narrativa explícita; não autoriza efeito externo',
            requer_esclarecimento=False, origem_veto='escopo_narrativo')
    if texto_e_citacao_integral(texto_estrutural):
        protecao=analisar_protecao_operacional(texto_estrutural)
        return aplicar_veto_canonico({},texto=texto_estrutural,
            modalidade=protecao['modalidade'],natureza=protecao['natureza_acao'],
            motivo=protecao['motivo'],requer_esclarecimento=False,origem_veto='citacao_integral')
    # O mesmo leitor de opinião já distingue "acha que/sobre" de "acha o
    # arquivo". Sua moldura governa este ato antes dos verbos operacionais;
    # atos independentes continuam sendo classificados separadamente.
    if texto_pede_opiniao(texto_estrutural):
        return aplicar_veto_canonico({}, texto=texto_estrutural, modalidade='pergunta',
            natureza='opiniao', motivo='consulta de opinião não autoriza busca ou efeito',
            origem_veto='ato_opiniao', requer_esclarecimento=False)
    # Nenhum owner de domínio pode converter a consequência em pedido direto
    # ignorando a condição que o owner geral preservou no mesmo átomo.
    if (
        _inicio_condicao_nao_verificada(texto_estrutural) is not None
        or _consulta_significado_do_ato(texto_estrutural)
    ):
        return _classificar_atomo_geral(
            texto_estrutural,
            normalizar_texto=normalizar_texto,
            texto_tem_comando_explicito=texto_tem_comando_explicito,
            confirmacao_contextual_valida=confirmacao_contextual_valida,
        )
    cand = analisar_gramatica_musical(texto_estrutural)
    classe = str(getattr(cand, "classe", "") or "")

    if classe in _CLASSES_MUSICA_OWNED:
        return _contrato_musical_direto(
            texto_estrutural, cand
        )

    if classe == "protegida":
        if (str(getattr(cand, 'regra', '')) == 'pergunta'
            and texto_tem_relevancia_musical(texto_estrutural)):
            geral = _classificar_atomo_geral(texto_estrutural,
                normalizar_texto=normalizar_texto,
                texto_tem_comando_explicito=texto_tem_comando_explicito,
                confirmacao_contextual_valida=confirmacao_contextual_valida)
            if geral.get('natureza_acao') == 'consulta' and not turno_tem_veto_execucao(geral):
                # O guard especializado veda a ordem musical, não a leitura
                # reconhecida pelo owner geral. Nenhuma permissão mutante é
                # herdada dessa consulta; o mapa ainda deve provar finalidade/alvo.
                return {**geral, 'modalidade': 'pergunta', 'modalidade_geral': 'pergunta',
                    'ato_principal': 'pergunta', 'atos': ['pergunta'],
                    'acao_explicita': False, 'autoriza_execucao': False,
                    'veto_execucao_operacional': False}
        protecao_real = dict(
            analisar_protecao_operacional(
                texto_estrutural,
                normalizar_texto=normalizar_texto,
            )
            or {}
        )
        protecao_p0 = dict(
            _protecao_p0_ato_fala(
                texto_estrutural,
                normalizar_texto=normalizar_texto,
            )
            or {}
        )
        if (
            bool(protecao_real.get("bloqueia_execucao"))
            or bool(protecao_p0)
            # A gramática especializada usa "?" como guarda conservadora.
            # A moldura diretiva pertence ao owner geral, que ainda aplica
            # todas as proteções do ato antes de conceder autoridade.
            or (
                str(getattr(cand, "regra", "")) == "pergunta"
                and _modalidade_moldura_pedido(texto_estrutural) == "comando"
            )
        ):
            return _classificar_atomo_geral(
                texto_estrutural,
                normalizar_texto=normalizar_texto,
                texto_tem_comando_explicito=texto_tem_comando_explicito,
                confirmacao_contextual_valida=(
                    confirmacao_contextual_valida
                ),
            )

        if texto_tem_relevancia_musical(texto_estrutural):
            return _fallback_musical_protegido(
                texto_estrutural,
                cand,
                normalizar_texto=normalizar_texto,
            )

        # B2: guard especializado não sequestra outro domínio.
        return _classificar_atomo_geral(
            texto_estrutural,
            normalizar_texto=normalizar_texto,
            texto_tem_comando_explicito=texto_tem_comando_explicito,
            confirmacao_contextual_valida=confirmacao_contextual_valida,
        )

    # classe=nenhuma, com ou sem relevância, delega ao owner geral.
    return _classificar_atomo_geral(
        texto_estrutural,
        normalizar_texto=normalizar_texto,
        texto_tem_comando_explicito=texto_tem_comando_explicito,
        confirmacao_contextual_valida=confirmacao_contextual_valida,
    )

def _limpar_ato_semantico(texto: str) -> str:
    """
    A3: remove apenas resíduos de boundary; preserva .?!
    que ainda pertencem ao ato.
    """
    return re.sub(r"\s+", " ", str(texto or "")).strip(" ,;")

def _evidencia_ato_operacional(
    texto: str,
    *,
    normalizar_texto: Callable[[str], str] | None,
) -> tuple[bool, str]:
    """
    A2: evidência de fronteira pela cláusula inteira, nunca por verbo interno.
    """
    t = remover_conector_discursivo_inicial(_limpar_ato_semantico(texto))
    if not t:
        return False, "vazio"
    if _consulta_significado_do_ato(t):
        return False, "CONSULTA_SIGNIFICADO"

    cand = analisar_gramatica_musical(t)
    if (
        str(getattr(cand, "classe", "") or "") == "pedido_direto"
        and bool(getattr(cand, "evidencia_diretiva", False))
    ):
        return True, "GRAMATICA_MUSICAL"

    base = dict(
        _classificar_modalidade_base(
            t,
            normalizar_texto=normalizar_texto,
            texto_tem_comando_explicito=lambda _texto: False,
            confirmacao_contextual_valida=False,
        )
        or {}
    )
    if (
        str(base.get("modalidade") or "") == "comando"
        and bool(base.get("acao_explicita"))
    ):
        return True, "BASE_ANCORADA"

    return False, "BASE:" + str(
        base.get("modalidade") or "conversa"
    )


def proibicao_operacional_independente(
    esquerda: str,
    direita: str,
    *,
    normalizar_texto: Callable[[str], str] | None,
) -> bool:
    """Fronteira negativa, não autoridade positiva.

    Exige pedido positivo à esquerda e proibição explícita à direita com
    tipos nominais distintos ou operandos nomeados explicitamente distintos.
    Alvo igual, elíptico ou referencial não prova independência: pode revogar
    o pedido anterior e fica fechado.
    O núcleo contrafactual serve apenas à estrutura; nunca é publicado como
    ato autorizado. A proibição original continua sob o veto P0 atômico.
    """
    protecao = analisar_protecao_operacional(direita, normalizar_texto=normalizar_texto)
    if protecao.get("natureza_acao") != "cancelamento":
        return False
    negacao = re.match(
        rf"^(?:nao|não|nunca|jamais)\s+(?:(?:pode|deve|vai)\s+)?(?:me\s+)?"
        rf"(?P<nucleo>(?:{_P0_VERBOS_PEDIDO_DIRETO}|{_P0_VERBOS_INFINITIVO_OPERACIONAL})\b.*)$",
        direita, flags=re.IGNORECASE,
    )
    if not negacao:
        return False
    nucleo = negacao.group("nucleo")
    for trecho in (esquerda, nucleo):
        ato = _classificar_ato_estrutural(
            trecho, normalizar_texto=normalizar_texto,
            texto_tem_comando_explicito=lambda _: False,
            confirmacao_contextual_valida=False,
        )
        base = _classificar_modalidade_base(
            trecho, normalizar_texto=normalizar_texto,
            texto_tem_comando_explicito=lambda _: False,
            confirmacao_contextual_valida=False,
        )
        if not autoriza_execucao_efetiva(ato) or base.get("depende_contexto"):
            return False
    tipo_esquerda = tipo_recurso_nucleo_operacional(
        extrair_nucleo_pedido_operacional(esquerda) or esquerda,
    )
    tipo_direita = tipo_recurso_nucleo_operacional(nucleo)
    return bool(tipo_esquerda and tipo_direita and tipo_esquerda != tipo_direita) or (
        operandos_nomeados_distintos(
            extrair_nucleo_pedido_operacional(esquerda) or esquerda, nucleo,
        )
    )


def _evidencia_pergunta_independente(
    texto: str,
    *,
    normalizar_texto: Callable[[str], str] | None,
) -> bool:
    """Reconhece uma pergunta como novo ato sem lhe conceder autoridade."""
    t = _limpar_ato_semantico(texto)
    if _consulta_significado_do_ato(t):
        return True
    # O pedido de dizer uma resposta pode introduzir uma interrogativa
    # indireta sem ponto de interrogação. Isto prova uma fronteira de ato,
    # não sua autoridade: inventários e destinos seguem na classificação.
    indireta = bool(re.match(
        r"^(?:(?:me\s+)?(?:diga|diz|fale|fala)|me\s+(?:conta|conte))\s+"
        r"(?:qual|quais|quem|onde|quando|como|quanto|quantos|quantas|o\s+que|por\s+que)\b",
        t, flags=re.IGNORECASE,
    ))
    if not t or ("?" not in t and not indireta):
        return False
    base = dict(
        _classificar_modalidade_base(
            t,
            normalizar_texto=normalizar_texto,
            texto_tem_comando_explicito=lambda _texto: False,
            confirmacao_contextual_valida=False,
        )
        or {}
    )
    modalidade = str(base.get("modalidade") or "")
    return modalidade == "pergunta" or (indireta and modalidade == "conversa")

def _tem_consequencia_condicional(
    texto: str, *, normalizar_texto: Callable[[str], str] | None,
) -> bool:
    """Exige consequência diretiva, não apenas verbo no antecedente."""
    pares = mapear_pares_aspas_globais(texto) or {}
    for m in re.finditer(",", texto):
        if any(i < m.start() < f for i, f in pares.items()):
            continue
        trecho = _limpar_ato_semantico(texto[m.end():])
        if (
            _inicio_condicao_nao_verificada(trecho) is None
            and _evidencia_ato_operacional(
                trecho, normalizar_texto=normalizar_texto,
            )[0]
        ):
            return True
    return False


def _separar_matriz_apos_adjunto(
    bloco: str,
    *,
    normalizar_texto: Callable[[str], str] | None,
):
    """A pausa escrita é opcional entre finalidade e pedido principal.

    Reusa a evidência do ato inteiro. Sujeito, futuro, pergunta, condição ou
    negação no prefixo impedem extrair como ordem um verbo subordinado.
    """
    nucleo = remover_conector_discursivo_inicial(bloco)
    if not re.match(r"^(?:para|pra)\s+", nucleo, flags=re.IGNORECASE):
        return None
    # Com pausa explícita, o infinitivo (inclusive pessoal) demonstra a
    # finalidade antes de classificar a matriz. O papel acompanha o segmento:
    # nem o 'para' nem o verbo subordinado adquirem autoridade operacional.
    projecao = list(nucleo)
    for inicio, fim in (mapear_pares_aspas_globais(nucleo) or {}).items():
        projecao[inicio + 1:fim] = ' ' * (fim - inicio - 1)
    finalidade = re.match(
        r"^(?:para|pra)\s+"
        r"(?:(?:eu|tu|voc[eê]s?|ele|ela|n[oó]s|eles|elas)\s+)?"
        r"(?:n[aã]o\s+)?(?:(?:me|te|se|nos|vos)\s+)?"
        r"(?:[a-zà-öø-ÿ]+(?:ar|er|ir)(?:mos|des|em)?|p[oô]r(?:mos|des|em)?)\b"
        r"[^,;.!?]*,\s*(?=\S)",
        ''.join(projecao), flags=re.IGNORECASE,
    )
    if finalidade:
        fim = bloco.index(nucleo) + finalidade.end()
        virgula = bloco.rfind(',', 0, fim)
        m = re.match(r",\s*", bloco[virgula:])
        return m, bloco[:virgula].strip(), bloco[fim:].strip(), "MATRIZ_APOS_ADJUNTO"
    if not re.match(r"^para\s+", bloco, flags=re.IGNORECASE):
        return None
    from mente_laylay.cognicao.gramatica_corpo import analisar_pedido_corporal
    pares = mapear_pares_aspas_globais(bloco) or {}
    for m in re.finditer(r"\s+", bloco):
        if any(i < m.start() < f for i, f in pares.items()):
            continue
        esquerda, direita = bloco[:m.start()].strip(), bloco[m.end():].strip()
        complemento = _normalizar_p0_ato_fala(esquerda)[5:]
        if not complemento or re.search(
            r"[,;.!?]|\b(?:eu|voce|tu|ele|ela|nos|voces|eles|elas|"
            r"vou|vai|vamos|vao|irei|iremos|qual|quais|como|quem|onde|quando|"
            r"porque|pois|que|se|senao|mas|e|nao|nunca|jamais|talvez)\b",
            complemento,
        ) or re.match(r"(?:de|com|agora|ja|ai|devagar)\b", complemento):
            continue
        infinitivo = re.match(r"^[a-z]+(?:ar|er|ir|or)\b(?P<resto>.*)", complemento)
        if infinitivo and (resto := infinitivo["resto"].strip()):
            # Um nome entre finalidade e verbo pode ser o sujeito deste
            # último ("para estudar o Leo abre..."). Não o descartar como
            # objeto. O grupo plural explícito abaixo não é sujeito de um
            # imperativo singular; casos nominais ambíguos ficam fechados.
            plural_sem_sujeito_compativel = re.fullmatch(
                r"(?:os|as|uns|umas|meus|minhas|seus|suas)\s+(?:\w+s\s+)*\w+s",
                resto,
            )
            # A flexão formal regular (abra/crie/organize) não é a forma
            # indicativa de um sujeito nominal. Derivá-la do léxico canônico
            # evita cadastrar outra lista de comandos neste leitor.
            primeira = re.match(r"(?:por\s+favor\s+)?(\w+)", _normalizar_p0_ato_fala(direita))
            forma_formal = bool(primeira) and any(
                primeira[1] == verbo[:-2] + ("e" if verbo.endswith("ar") else "a")
                for verbo in re.findall(r"[a-z]+", _P0_VERBOS_INFINITIVO_OPERACIONAL)
            )
            if not plural_sem_sujeito_compativel and not forma_formal:
                continue
        # Uma parada já reconhecida como ato completo não é um adjunto.
        musical = analisar_gramatica_musical(esquerda)
        if getattr(musical, "classe", "") == "pedido_direto" or analisar_pedido_corporal(esquerda):
            continue
        if _evidencia_ato_operacional(direita, normalizar_texto=normalizar_texto)[0]:
            return m, esquerda, direita, "MATRIZ_APOS_ADJUNTO"
    return None


def _coordenacao_preserva_sujeito(
    esquerda: str, direita: str, *, normalizar_texto: Callable[[str], str] | None,
) -> bool:
    """Um predicado homógrafo não demonstra troca de interlocutor.

    Na coordenação de um relato com sujeito de terceira pessoa, a forma
    indicativa pode coincidir com o imperativo informal. Conservar a oração
    inteira evita criar permissão ao remover seu sujeito. Cortesia, sujeito
    novo e imperativo formal continuam sendo evidências independentes;
    pontuação forte é examinada pelo chamador, não por este leitor.
    """
    if _evidencia_ato_operacional(esquerda, normalizar_texto=normalizar_texto)[0]:
        return False
    from mente_laylay.cognicao.referencias_linguagem import texto_fora_de_citacoes
    clausula = re.split(r"[.!?;:]", texto_fora_de_citacoes(esquerda))[-1].strip()
    saudacao, corpo = separar_saudacao_inicial(clausula)
    if saudacao and not corpo:
        return False
    inicio = re.match(r"^(\w+)\b", _normalizar_p0_ato_fala(direita))
    if not inicio or not re.fullmatch(_P0_VERBOS_PEDIDO_DIRETO, inicio[1]):
        return False
    from mente_laylay.cognicao.morfologia_oracao import continuacao_predicativa_possivel
    leitura = continuacao_predicativa_possivel(clausula,direita)
    return leitura is not False  # indisponibilidade não comprova independência


def _pergunta_com_adjunto_temporal(
    esquerda: str, direita: str, *, normalizar_texto: Callable[[str], str] | None,
) -> bool:
    """Vírgula entre adjunto temporal inicial e pergunta não cria dois atos.

    O sujeito pode estar elidido. A regra conserva só dependência textual;
    não decide agente, retrospectiva, fonte histórica ou autorização.
    Pontuação citada não encerra a cláusula, e fronteiras fortes externas
    permanecem responsabilidade do segmentador.
    """
    from mente_laylay.cognicao.referencias_linguagem import texto_fora_de_citacoes
    prefixo = texto_fora_de_citacoes(esquerda)
    return bool(
        re.match(r"^quando\s+\S", _normalizar_p0_ato_fala(prefixo))
        and not re.search(r"[,;.!?]", prefixo)
        and _evidencia_pergunta_independente(direita, normalizar_texto=normalizar_texto)
    )


def _fonte_literal_do_bloco(bloco: str, texto_original: str) -> str:
    """Fonte lexical do cabeçalho; não substitui a fonte integral do ato."""
    cabecalho = re.match(r'^como\s+[^,;.!?]{1,100},\s*\S+',
        remover_conector_discursivo_inicial(bloco), flags=re.I)
    if cabecalho is None or len(cabecalho[0]) >= 300:
        return ''
    normal = lambda s: re.sub(r'\s+', ' ', s.casefold()).strip()
    trecho = normal(cabecalho[0])
    quantidade = normal(texto_original).count(trecho)
    if not trecho or not 1 <= quantidade <= 32:
        return ''
    fontes = fontes_textuais_dos_segmentos(texto_original,
        [{'texto_estrutural': cabecalho[0]} for _ in range(quantidade)], limite_segmentos=32)
    literais = [f.como_dict()['texto_original'] for f in fontes]
    # Grafia compartilhada por todos os candidatos basta apenas para esta
    # leitura lexical; não seleciona ocorrência, intenção, fonte ou autoridade.
    papeis = {literal.split(',', 1)[0].split(maxsplit=1)[1] for literal in literais}
    return literais[0] if len(literais) == quantidade and len(papeis) == 1 else ''


def _separar_primeira_fronteira_forte(
    bloco: str,
    *,
    normalizar_texto: Callable[[str], str] | None,
    texto_original: str = '',
):
    matriz = _separar_matriz_apos_adjunto(bloco, normalizar_texto=normalizar_texto)
    if matriz is not None:
        return matriz
    pares_aspas = mapear_pares_aspas_globais(bloco) or {}
    adjunto_pessoal, _ = separar_adjunto_pessoal_inicial(bloco)
    virgula_adjunto = len(adjunto_pessoal.rstrip()) - 1 if adjunto_pessoal else -1
    adjunto_papel, _ = separar_adjunto_papel_inicial(bloco,
        fonte_literal=_fonte_literal_do_bloco(bloco, texto_original))
    virgula_papel = len(adjunto_papel.rstrip()) - 1 if adjunto_papel else -1
    marcas = tuple(re.finditer(
        r"(?P<sep>[,;!?]|\.+)\s*(?P<conj>(?:mas|e|entao)\s+)?",
        bloco,
        flags=re.IGNORECASE,
    ))
    # A consulta pode ser o antecedente da diretiva seguinte. Conferir o
    # prefixo completo antes de cortar na interrogação preserva a autoria
    # textual e ainda permite classificar o pedido independente à direita.
    if "?" in bloco:
        for m in marcas:
            separador = m.group("sep")
            fim = m.end("sep")
            if separador not in {".", "!", "?"} or "?" not in bloco[:m.start()]:
                continue
            if (fim < len(bloco) and not bloco[fim].isspace()) or any(
                abertura < m.start() < fechamento for abertura, fechamento in pares_aspas.items()
            ):
                continue
            esquerda, direita = bloco[:fim].strip(), _limpar_ato_semantico(bloco[m.end():])
            if direita and tipo_transformacao_conversacional(esquerda):
                return m, esquerda, direita, "TRANSFORMACAO_CONVERSACIONAL_COMPOSTA"
    for m in marcas:
        if any(inicio < m.start() < fim for inicio, fim in pares_aspas.items()):
            continue
        if m.group('sep') == ',' and m.start() == virgula_adjunto:
            continue  # O adjunto pertence à matriz; não é um ato de parada.
        if m.group('sep') == ',' and m.start() == virgula_papel:
            continue  # Enquadramento nominal pertence à matriz, não a outra pergunta.
        if m.group('sep') == ',' and _para_inicial_e_adjunto(bloco):
            # A leitura integral já distinguiu preposição de parada. Cortar
            # antes da matriz perderia a evidência que resolveu a homografia.
            continue
        if m.group('sep') == ',' and moldura_narrativa_inicial(bloco):
            # Vírgula e coordenação internas não retiram o adjunto da oração.
            # Pontuação forte continua podendo abrir uma ordem independente.
            continue
        if (m.group("sep") == ","
                and not remover_conector_discursivo_inicial(bloco[:m.end()])):
            continue  # A vírgula após o conector não cria um ato vazio anterior.
        if m.group("sep") == "," and _consulta_significado_do_ato(bloco):
            # A vírgula que liga expressão e predicado não torna a expressão
            # uma ordem autônoma: "pode A e B, significa o quê?".
            continue
        fim_sep = m.end("sep")
        # Um ponto colado ao próximo caractere pertence ao átomo lexical
        # (extensão, URL, número ou caminho). Não cria outro ato por causa
        # de uma interrogação distante. Reticências são uma única fronteira.
        if m.group("sep") == "." and fim_sep < len(bloco) and not bloco[fim_sep].isspace():
            continue
        direita = _limpar_ato_semantico(bloco[m.end():])
        if not direita:
            continue
        esquerda = _limpar_ato_semantico(
            bloco[:m.end("sep") if m.group("sep") == "?" else m.start()]
        )
        if (m.group('sep') == ',' and not m.group('conj')
            and _pergunta_com_adjunto_temporal(
                esquerda, direita, normalizar_texto=normalizar_texto,
            )):
            continue
        if m.group('sep') == ',' and _coordenacao_preserva_sujeito(
            esquerda, direita, normalizar_texto=normalizar_texto,
        ):
            continue
        condicao_esquerda = _inicio_condicao_nao_verificada(esquerda)
        if condicao_esquerda is not None:
            # Vírgula não libera a consequência. Uma fronteira forte só
            # encerra a dependência depois de existir uma consequência à
            # esquerda: "quando eu confirmar, pausa; abre agora".
            consequencia = (
                not _inicia_ato_condicionado(esquerda)
                or _tem_consequencia_condicional(
                    esquerda, normalizar_texto=normalizar_texto,
                )
            )
            if m.group("sep") == "," or not consequencia:
                continue

        inicio_condicao_direita = _inicio_condicao_nao_verificada(direita)
        if (condicao_esquerda is None and inicio_condicao_direita is not None
            and inicio_condicao_direita > 0 and m.group("sep") != ","):
            # A cláusula inteira continua vetada. Para reconhecer a fronteira
            # forte, examinar só sua consequência anterior à condição, sem
            # conceder autoridade a ela. Vírgula/coordenação e condição solta
            # não comprovam independência; essas proteções permanecem.
            consequencia_direita = _limpar_ato_semantico(direita[:inicio_condicao_direita])
            if (_evidencia_ato_operacional(consequencia_direita, normalizar_texto=normalizar_texto)[0]
                and _evidencia_ato_operacional(esquerda, normalizar_texto=normalizar_texto)[0]):
                return m, esquerda, direita, "ATO_CONDICIONADO_POSPOSTO"

        if _inicia_ato_condicionado(direita) and condicao_esquerda is None:
            # Uma nova cláusula condicionada é independente de uma ordem
            # anterior completa; não se deve anexar sua condição àquela ordem.
            if not _tem_consequencia_condicional(
                direita, normalizar_texto=normalizar_texto,
            ):
                continue
            esquerda = re.sub(r"\s+(?:e|mas|entao)$", "", esquerda).strip()
            if _evidencia_ato_operacional(
                esquerda, normalizar_texto=normalizar_texto,
            )[0]:
                return m, esquerda, direita, "ATO_CONDICIONADO"

        # O tema adiado termina no próprio complemento temporal, inclusive
        # quando a continuação é um relato e não outra diretiva ou pergunta.
        if adiamento_de_assunto(esquerda):
            return m, esquerda, direita, "ADIAMENTO_DE_ASSUNTO"

        # Uma transformação textual completa também é um ato independente.
        # Não a fundir à pergunta anterior só porque ela dispensa executor;
        # autoria e revisão precisam conservar o alvo discursivo explícito.
        if m.group('sep') != ',' and tipo_transformacao_conversacional(direita) and esquerda:
            return m, esquerda, direita, 'TRANSFORMACAO_CONVERSACIONAL'
        inicia, origem = _evidencia_ato_operacional(
            direita,
            normalizar_texto=normalizar_texto,
        )
        if not inicia and proibicao_operacional_independente(
            esquerda, direita, normalizar_texto=normalizar_texto,
        ):
            inicia, origem = True, "PROIBICAO_INDEPENDENTE"
        if not inicia and _evidencia_pergunta_independente(
            direita,
            normalizar_texto=normalizar_texto,
        ):
            inicia, origem = True, "PERGUNTA_INDEPENDENTE"
        if not inicia:
            continue

        if esquerda:
            return m, esquerda, direita, origem

    return None

def fontes_textuais_dos_segmentos(
    texto: str, segmentos: list[dict], *, limite_segmentos: int = 8, limite_trecho: int = 300,
) -> tuple[SnapshotComandoIA, ...]:
    """Vincula segmentos já decididos à fonte; não segmenta nem autoriza.

    Só desfaz normalização de caixa/espaços com coordenadas demonstráveis.
    Correções lexicais, fontes truncadas e texto ausente não recebem vínculo.
    O índice é textual, nunca identidade de autorização ou de execução.
    """
    from mente_laylay.cognicao.contratos_turno import SnapshotComandoIA
    # O limite padrão pertence aos contratos autorais de até oito atos.
    # Leitores de contexto podem conferir mais fontes sem ampliar autoria,
    # capacidade de execução ou o limite dos consumidores anteriores.
    if (type(limite_segmentos) is not int or not 1 <= limite_segmentos <= 32
        or type(limite_trecho) is not int or not 1 <= limite_trecho <= 4000
        or not isinstance(texto, str) or not isinstance(segmentos, (list, tuple))
        or not 1 <= len(segmentos) <= limite_segmentos):
        return ()
    caracteres, coordenadas = [], []
    anterior = 0
    for token in re.finditer(r"\S+", texto):
        if caracteres:
            caracteres.append(" ")
            coordenadas.append((anterior, token.start()))
        for posicao, caractere in enumerate(token.group()):
            for expandido in caractere.casefold():
                caracteres.append(expandido)
                coordenadas.append((token.start() + posicao, token.start() + posicao + 1))
        anterior = token.end()
    normalizado = "".join(caracteres)
    fontes, cursor = [], 0
    for indice, segmento in enumerate(segmentos):
        if not isinstance(segmento, dict):
            return ()
        trecho = segmento.get("texto_estrutural") or segmento.get("texto")
        if isinstance(trecho, str) and len(trecho)>=300 and limite_trecho>300:
            from mente_laylay.cognicao.contratos_turno import ContratoExplicativoAto
            ato = ContratoExplicativoAto.do_segmento(segmento)
            if ato is None:
                return ()
            trecho = ato.texto
        if not isinstance(trecho, str) or not trecho.strip() or len(trecho) >= limite_trecho:
            return ()
        trecho_normalizado = re.sub(r"\s+", " ", trecho.casefold()).strip()
        inicio = normalizado.find(trecho_normalizado, cursor)
        if inicio < 0:
            return ()
        fim = inicio + len(trecho_normalizado)
        bruto_inicio, bruto_fim = coordenadas[inicio][0], coordenadas[fim - 1][1]
        fontes.append(SnapshotComandoIA({"indice_segmento": indice,
            "texto_original": texto[bruto_inicio:bruto_fim], "intervalo": [bruto_inicio, bruto_fim],
            "origem": "segmentacao_canonica", "autoriza_execucao": False, "comprova_efeito": False}))
        cursor = fim
    return tuple(fontes)


def _segmento_estrutural(
    texto_estrutural: str,
    resultado: Dict[str, Any],
    indice: int,
) -> Dict[str, Any]:
    segmento = {
        "indice": indice,
        "texto": texto_estrutural[:300],
        "texto_estrutural": texto_estrutural[:300],
        "modalidade": str(
            resultado.get("ato_principal")
            or resultado.get("modalidade")
            or "conversa"
        ),
        "confianca": float(resultado.get("confianca") or 0.0),
        "motivo": str(
            resultado.get("motivo_decisao")
            or resultado.get("motivo")
            or ""
        ),
        "autoriza_execucao": bool(
            autoriza_execucao_efetiva(resultado)
        ),
        "acao_explicita": bool(resultado.get("acao_explicita")),
        "requer_esclarecimento": bool(
            resultado.get("requer_esclarecimento")
        ),
        "depende_contexto": bool(resultado.get("depende_contexto")),
        "natureza_acao": str(
            resultado.get("natureza_acao") or "nenhuma"
        ),
        "veto_execucao_operacional": bool(
            resultado.get("veto_execucao_operacional")
        ),
    }
    if resultado.get('qualificacao_intencao'):
        segmento['qualificacao_intencao'] = resultado['qualificacao_intencao']
    if not segmento["autoriza_execucao"]:
        # Publica a relação que este owner já aplicou, sem pedir outra
        # classificação ao consumidor. Offsets são do texto estrutural, não
        # da utterance bruta; não cortar a fonte e invalidar suas coordenadas.
        intervalo = _intervalo_objeto_consulta_significado(texto_estrutural)
        natureza = segmento["natureza_acao"]
        relacao = "resposta_conversacional"
        if natureza == "mencao_operacional" and intervalo is not None:
            relacao = "consulta_significado"
        elif natureza == "condicao_nao_verificada":
            relacao = "condicao_nao_verificada"
        else:
            intervalo = None
        pessoa_condicao = ""
        intervalo_pessoa = None
        if relacao == "condicao_nao_verificada":
            condicoes = _condicoes_nao_verificadas(texto_estrutural)
            # Mais de uma condição não recebe uma pessoa única sem vínculo
            # próprio para cada uma. Não perder o concorrente silenciosamente.
            condicao = condicoes[0] if len(condicoes) == 1 else None
            pessoa = condicao.group("pessoa") if condicao is not None else None
            pessoa_condicao = "indeterminada"
            if pessoa is not None:
                # Pessoa discursiva, não prova de condição satisfeita ou
                # autorização. Não decidir novamente no consumidor da fala.
                literal = pessoa.casefold()
                pessoa_condicao = ("enunciador" if literal == "eu" else
                                   "destinatario" if literal in {"voce", "você"} else "grupo")
                intervalo_pessoa = list(condicao.span("pessoa"))
        segmento["contrato_explicativo"] = {
            "fonte": "interpretador_canonico",
            "texto_ato": texto_estrutural,
            "relacao": relacao,
            "objeto_textual": texto_estrutural[slice(*intervalo)] if intervalo is not None else "",
            "intervalo_objeto": list(intervalo) if intervalo is not None else None,
            "pessoa_condicao": pessoa_condicao,
            "intervalo_pessoa_condicao": intervalo_pessoa,
            "autoriza_execucao": False,
        }
    return segmento

def _fontes_autoridade_turno(turno: Dict[str, Any]) -> list[str]:
    leitura = dict(turno or {})
    fontes = []
    for s in list(leitura.get("segmentos") or []):
        if not isinstance(s, dict):
            continue
        modalidade = str(s.get("modalidade") or "")
        auth = bool(s.get("autoriza_execucao"))
        if modalidade == "comando" and auth:
            fontes.append("comando")
        elif (
            modalidade == "confirmacao"
            and auth
            and str(
                leitura.get("ato_principal")
                or leitura.get("modalidade")
                or ""
            ) == "confirmacao"
            and str(
                leitura.get("natureza_acao") or ""
            ) == "confirmacao_contextual"
            and bool(leitura.get("depende_contexto"))
            and bool(leitura.get("confirmacao_contextual_valida"))
        ):
            fontes.append("confirmacao_contextual")
    return fontes

def _segmentar_turno_misto(
    texto_estrutural: str,
    *,
    normalizar_texto: Callable[[str], str] | None = None,
    papeis_segmentos: dict[int, str] | None = None,
    texto_original: str = '',
) -> list[str]:
    """
    A2+A3: boundary estrutural + pontuação semântica preservada.
    """
    t = re.sub(r"\s+", " ", str(texto_estrutural or "")).strip()
    if not t:
        return []
    from mente_laylay.cognicao.referencias_linguagem import consulta_escolha_justificada

    # Citações e a restrição de não executar pertencem ao ato discursivo.
    # Só um match integral pode preservar o bloco; pedidos mistos seguem
    # para a segmentação normal abaixo.
    if tipo_transformacao_conversacional(t) or consulta_escolha_justificada(t):
        return [t]

    # As duas cláusulas formam uma única política: a segunda não é um novo
    # comando independente, e a primeira contém o alvo da execução. Separá-las
    # faria o detector receber apenas ``abre; se já estiver...``.
    if _eh_politica_condicional_abertura_observavel(
        t,
        normalizar_texto=normalizar_texto,
    ):
        return [t]

    segmentos = [(t, "")]

    for _ in range(8):
        mudou = False
        novos = []

        for bloco, papel in segmentos:
            if papel:
                novos.append((bloco, papel))
                continue
            corte = _separar_primeira_fronteira_forte(
                bloco,
                normalizar_texto=normalizar_texto,
                texto_original=texto_original,
            )
            if corte is None:
                limpo = _limpar_ato_semantico(bloco)
                if limpo:
                    novos.append((limpo, ""))
                continue

            _m, esquerda, direita, _origem = corte
            papel_esquerda = {
                "MATRIZ_APOS_ADJUNTO": "adjunto_finalidade",
                "TRANSFORMACAO_CONVERSACIONAL_COMPOSTA": "transformacao_composta",
            }.get(_origem, "")
            novos.extend([(esquerda, papel_esquerda), (direita, "")])
            mudou = True

        segmentos = [(s, papel) for s, papel in novos if s]
        if not mudou:
            break

    finais = []
    for bloco, papel in segmentos:
        if papel:
            if papeis_segmentos is not None:
                papeis_segmentos[len(finais)] = papel
            finais.append(bloco)
            continue
        if _consulta_significado_do_ato(bloco):
            # Toda a coordenação é o objeto da consulta. Separá-la primeiro
            # concederia autoridade a uma operação apenas mencionada.
            finais.append(bloco)
            continue
        if moldura_narrativa_inicial(bloco):
            finais.append(bloco)
            continue
        if consulta_escolha_justificada(bloco):
            # «E por quê?» pede o critério da escolha, dentro do mesmo ato.
            finais.append(bloco)
            continue
        atual = bloco

        while True:
            corte = None
            pares_aspas = mapear_pares_aspas_globais(atual) or {}
            for m in re.finditer(
                rf"\s+(?P<conj>{PADRAO_COORDENACAO_OPERACIONAL}|mas)(?=\s)",
                atual,
                flags=re.IGNORECASE,
            ):
                if any(abertura < m.start() < fechamento
                       for abertura, fechamento in pares_aspas.items()):
                    continue
                esquerda = _limpar_ato_semantico(
                    atual[:m.start()]
                )
                direita = _limpar_ato_semantico(
                    atual[m.end():]
                )
                if not esquerda or not direita:
                    continue
                if m['conj'].casefold() == 'depois' and adiamento_de_assunto(atual[:m.end()]):
                    continue  # Neste ato, "depois" pertence a "para depois".

                condicao_atual = _inicio_condicao_nao_verificada(atual)
                if condicao_atual is not None:
                    if (
                        _inicia_ato_condicionado(direita)
                        and _tem_consequencia_condicional(
                            direita, normalizar_texto=normalizar_texto,
                        )
                        and _inicio_condicao_nao_verificada(esquerda) is None
                        and _evidencia_ato_operacional(
                            esquerda, normalizar_texto=normalizar_texto,
                        )[0]
                    ):
                        corte = (esquerda, direita)
                        break
                    # Sem fronteira de independência, uma coordenação não
                    # desliga a condição de nenhuma consequência do conjunto.
                    continue

                if adiamento_de_assunto(esquerda):
                    corte = (esquerda, direita)
                    break

                esq_ok, _ = _evidencia_ato_operacional(
                    esquerda,
                    normalizar_texto=normalizar_texto,
                )
                dir_ok, _ = _evidencia_ato_operacional(
                    direita,
                    normalizar_texto=normalizar_texto,
                )
                if (dir_ok and analisar_protecao_operacional(esquerda,
                    normalizar_texto=normalizar_texto).get('natureza_acao') == 'permissiva_enunciador'):
                    corte = (esquerda, direita)
                    break
                direita_proibicao = proibicao_operacional_independente(
                    esquerda, direita, normalizar_texto=normalizar_texto,
                )
                direita_pergunta = _evidencia_pergunta_independente(
                    direita,
                    normalizar_texto=normalizar_texto,
                )
                transformacao_esquerda = tipo_transformacao_conversacional(esquerda)
                if (
                    (esq_ok or transformacao_esquerda
                     or _consulta_significado_do_ato(esquerda)) and dir_ok
                ) or (
                    (esq_ok or transformacao_esquerda == "transicao_tematica")
                    and tipo_transformacao_conversacional(direita)
                ) or direita_pergunta or direita_proibicao:
                    corte = (esquerda, direita)
                    break

            if corte is None:
                limpo = _limpar_ato_semantico(atual)
                if limpo:
                    finais.append(limpo)
                break

            esquerda, direita = corte
            finais.append(esquerda)
            atual = direita

    return [s for s in finais if s]



def _classificar_modalidade_turno_composta_base(
    texto: str,
    *,
    normalizar_texto: Callable[[str], str] | None = None,
    texto_tem_comando_explicito: Callable[[str], bool] | None = None,
    confirmacao_contextual_valida: bool = False,
) -> Dict[str, Any]:
    """
    C REV2: fronteira e ownership antes da normalização operacional.
    """
    bruto = str(texto or "").strip()
    # A coerência das aspas é uma propriedade do turno inteiro. Verificá-la
    # somente depois da segmentação permite que um primeiro literal válido e
    # uma aspa órfã em outro ato pareçam seguros quando observados isoladamente.
    # Em entrada operacional malformada, falhamos fechados antes de qualquer
    # decomposição ou fonte positiva de autoridade.
    normalizado_p0 = _normalizar_p0_ato_fala(bruto, normalizar_texto)
    if (
        bruto
        and not aspas_globalmente_coerentes(bruto)
        and bool(_P0_GATILHOS_OPERACIONAIS.search(normalizado_p0))
    ):
        return aplicar_veto_canonico(
            {},
            texto=bruto,
            modalidade="recusa",
            natureza="entrada_operacional_malformada",
            motivo=(
                "aspas incoerentes em entrada operacional; execução não "
                "presumida"
            ),
            requer_esclarecimento=True,
            origem_veto="aspas_globais_operacionais",
        )
    # O retrato estrutural precisa conservar a grafia do usuário; remover
    # acentos aqui corrompe o texto que será entregue à conversa e aos
    # especialistas. Corrigimos somente deslizes operacionais auditáveis.
    # O vocativo indica a quem a oração se dirige e não ocupa um segmento.
    # A entrada integral continua disponível para memória e evidência textual.
    _, matriz = separar_vocativo_inicial_laylay(bruto)
    estrutural, _correcoes_estruturais = corrigir_erros_portugues_operacionais(
        matriz.casefold()
    )
    estrutural = re.sub(r"\s+", " ", str(estrutural or "")).strip()

    # Um literal integral é um só objeto mencionado. A projeção normal do
    # turno conserva identidade/texto; seus verbos internos não viram atos.
    papeis_segmentos: dict[int, str] = {}
    segmentos_texto = [matriz] if texto_e_citacao_integral(matriz) else _segmentar_turno_misto(
        estrutural,
        normalizar_texto=normalizar_texto,
        papeis_segmentos=papeis_segmentos,
        texto_original=bruto,
    )

    segmentos = []
    resultados = []
    for indice, trecho in enumerate(segmentos_texto):
        if papeis_segmentos.get(indice) == "adjunto_finalidade":
            # O papel foi demonstrado junto da matriz. Reclassificar o
            # prefixo nominal isolado perderia essa evidência e converteria
            # novamente a preposição em imperativo.
            res = {
                "modalidade": "conversa", "natureza_acao": "adjunto_finalidade",
                "confianca": 0.99, "autoriza_execucao": False,
                "acao_explicita": False, "requer_esclarecimento": False,
                "depende_contexto": False,
                "motivo": "adjunto da oração principal; não é ordem de parar",
            }
        else:
            _, matriz = separar_adjunto_papel_inicial(trecho,
                fonte_literal=_fonte_literal_do_bloco(trecho, bruto))
            res = _classificar_ato_estrutural(
                matriz,
                normalizar_texto=normalizar_texto,
                texto_tem_comando_explicito=texto_tem_comando_explicito,
                confirmacao_contextual_valida=(
                    confirmacao_contextual_valida
                ),
            )
        resultados.append(res)
        segmentos.append(
            _segmento_estrutural(trecho, res, indice)
        )

    normalizado_operacional = _normalizar_operacional_ato(
        bruto, normalizar_texto
    )

    if not segmentos:
        return {
            "id": time.time_ns(),
            "texto": bruto[:500],
            "normalizado": normalizado_operacional[:500],
            "modalidade": "vazio",
            "modalidade_geral": "vazio",
            "ato_principal": "vazio",
            "atos": [],
            "segmentos": [],
            "texto_operacional": "",
            "texto_conversacional": "",
            "acao_explicita": False,
            "autoriza_execucao": False,
            "requer_esclarecimento": False,
            "depende_contexto": False,
            "natureza_acao": "nenhuma",
            "confirmacao_contextual_valida": bool(
                confirmacao_contextual_valida
            ),
            "confianca": 1.0,
            "motivo": "entrada vazia",
            "motivo_decisao": "entrada vazia",
            "ts": time.time(),
        }

    # Uma fronteira intermediária não prova que a proibição posterior deixou
    # de revogar pedidos anteriores. Reusar o mesmo contrato de independência;
    # tipo igual/ausente fica fechado, sem inferir aliases ou alvo por recência.
    # Uma nova ordem posterior continua sendo uma fonte nova de autoridade.
    for indice, segmento in enumerate(segmentos):
        if (
            segmento.get("natureza_acao") != "cancelamento"
            or not _P0_NEGACAO_OPERACIONAL_INTERNA.match(
                _normalizar_p0_ato_fala(segmento["texto"], normalizar_texto)
            )
        ):
            continue
        for anterior in range(indice):
            pedido = segmentos[anterior]
            if not autoriza_execucao_efetiva(pedido) or proibicao_operacional_independente(
                pedido["texto"], segmento["texto"], normalizar_texto=normalizar_texto,
            ):
                continue
            resultados[anterior] = aplicar_veto_canonico(
                resultados[anterior], texto=pedido["texto"], modalidade="recusa",
                natureza="cancelamento", requer_esclarecimento=True,
                motivo="proibição posterior sem independência comprovada do pedido",
                origem_veto="escopo_proibicao_posterior",
            )
            segmentos[anterior] = _segmento_estrutural(
                pedido["texto_estrutural"], resultados[anterior], anterior,
            )

    modalidades = {
        str(s.get("modalidade") or "")
        for s in segmentos
        if str(s.get("modalidade") or "") != "vazio"
    }
    comandos = [
        s for s in segmentos
        if str(s.get("modalidade") or "") == "comando"
    ]

    prioridade = (
        "correcao", "comando", "pergunta", "confirmacao",
        "recusa", "deliberacao", "reacao", "conversa",
    )
    ato = next(
        (m for m in prioridade if m in modalidades),
        str(segmentos[0].get("modalidade") or "conversa"),
    )
    if comandos:
        ato = "comando"

    geral = (
        "misto"
        if len(segmentos) > 1 and len(modalidades) > 1
        else ato
    )

    auth = any(
        bool(s.get("autoriza_execucao")) for s in comandos
    )
    if ato == "confirmacao":
        auth = bool(confirmacao_contextual_valida)

    # H3: o veto sticky existe por ato/segmento. Ele sobe ao contrato do
    # turno apenas quando NÃO existe outra fonte independente de autoridade.
    # Como segmentos vetados usam autoriza_execucao_efetiva, um auth=True
    # agregado necessariamente veio de outro segmento não vetado.
    veto_execucao_operacional = (
        any(
            bool(s.get("veto_execucao_operacional"))
            for s in segmentos
        )
        and not auth
    )

    principal_seg = comandos[0] if comandos else segmentos[0]
    principal_res = None
    for seg, res in zip(segmentos, resultados):
        if seg is principal_seg:
            principal_res = res
            break
    if principal_res is None:
        principal_res = resultados[0]

    return {
        "id": time.time_ns(),
        "texto": bruto[:500],
        "normalizado": normalizado_operacional[:500],
        "normalizado_estrutural": estrutural[:500],
        "modalidade": ato,
        "modalidade_geral": geral,
        "ato_principal": ato,
        "atos": [str(s.get("modalidade") or "") for s in segmentos],
        "segmentos": segmentos,
        "texto_operacional": " ".join(
            str(s.get("texto") or "")
            for s in comandos
        ).strip()[:500],
        "texto_conversacional": " ".join(
            str(s.get("texto") or "")
            for s in segmentos
            if str(s.get("modalidade") or "") != "comando"
        ).strip()[:500],
        "acao_explicita": any(
            bool(s.get("acao_explicita")) for s in segmentos
        ),
        "autoriza_execucao": auth,
        "veto_execucao_operacional": bool(
            veto_execucao_operacional
        ),
        "requer_esclarecimento": any(
            bool(s.get("requer_esclarecimento"))
            for s in segmentos
        ),
        "depende_contexto": (
            any(bool(s.get("depende_contexto")) for s in segmentos)
            or ato in {"confirmacao", "recusa"}
        ),
        "natureza_acao": str(
            principal_seg.get("natureza_acao") or "nenhuma"
        ),
        "confirmacao_contextual_valida": bool(
            confirmacao_contextual_valida
        ),
        "confianca": max(
            float(r.get("confianca") or 0.0) for r in resultados
        ),
        "motivo": (
            "turno com múltiplos atos compatíveis"
            if geral == "misto"
            else str(
                principal_res.get("motivo_decisao")
                or principal_res.get("motivo")
                or ""
            )
        ),
        "motivo_decisao": str(
            principal_res.get("motivo_decisao")
            or principal_res.get("motivo")
            or ""
        ),
        "ts": time.time(),
    }

# P0_AUTORIZACAO_MODALIDADE_20260814
# A classificação composta histórica continua como fonte de contexto, mas o
# ato de fala INTEIRO ganha a palavra final sobre autorização. Assim uma
# citação/pergunta não recupera permissão por causa da segmentação interna.
_P0_GATILHOS_OPERACIONAIS = re.compile(
    r"\b(?:"
    r"abre|abrir|abra|abriria|"
    r"fecha|fechar|feche|fecharia|"
    r"liga|ligar|ligue|ligaria|"
    r"desliga|desligar|desligue|desligaria|"
    r"toca|tocar|toque|tocaria|"
    r"coloca|colocar|coloque|colocaria|"
    r"cria|criar|crie|criaria|"
    r"apaga|apagar|apague|apagaria|"
    r"remove|remover|remova|removeria|"
    r"deleta|deletar|delete|deletaria|"
    r"move|mover|mova|moveria|"
    r"renomeia|renomear|renomeie|renomearia|"
    r"maximiza|maximizar|maximize|maximizaria|"
    r"minimiza|minimizar|minimize|minimizaria|"
    r"pausa|pausar|pause|pausaria|"
    r"retoma|retomar|continue|continua|continuar|"
    r"organiza|organizar|organize|organizaria|"
    r"pesquisa|pesquisar|pesquise|"
    r"busca|buscar|busque|procura|procurar|procure|"
    r"encontra|encontrar|encontre|"
    r"escreve|escrever|escreva|escreveria|"
    r"grava|gravar|grave|gravaria|"
    r"adiciona|adicionar|adicione|adicionaria|"
    r"acrescenta|acrescentar|acrescente|acrescentaria|"
    r"restaura|restaurar|restaure|restauraria|"
    r"recupera|recuperar|recupere|recuperaria|"
    r"executa|executar|execute|executaria|"
    r"repete|repetir|repita|refaz|refazer|refaca|"
    r"tenta|tentar|tente|"
    r"prepara|preparar|prepare|prepararia|redige|redigir|redija|"
    r"responde|responder|responda|responderia|encaminha|encaminhar|encaminhe|"
    r"envia|enviar|envie|enviaria|manda|mandar|mande|mandaria|arquiva|arquivar|arquive|"
    r"edita|editar|edite|descarta|descartar|descarte|marca|marcar|marque|anexa|anexar|anexe"
    r")\b",
    re.IGNORECASE,
)


def _normalizar_p0_ato_fala(
    texto: str,
    normalizar_texto: Callable[[str], str] | None = None,
) -> str:
    normalizar = normalizar_texto if callable(normalizar_texto) else (
        lambda valor: str(valor or "").casefold().strip()
    )
    bruto = str(normalizar(texto) or "").casefold()
    base = unicodedata.normalize("NFKD", bruto)
    sem_acentos = "".join(ch for ch in base if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", sem_acentos).strip()



# P0_AUTORIZACAO_ATO_FALA_V2_20260815
# Um gatilho lexical prova apenas que uma acao foi mencionada. Ele NAO prova
# que o usuario autorizou a Laylay a executa-la.
_P0_VERBOS_PEDIDO_DIRETO = (
    r"(?:"
    r"abre|abra|fecha|feche|liga|ligue|desliga|desligue|"
    r"toca|toque|coloca|coloque|deixa|deixe|bota|poe|põe|cria|crie|"
    r"aumenta|aumente|sobe|suba|abaixa|abaixe|baixa|baixe|diminui|diminua|reduz|reduza|eleva|eleve|"
    r"apaga|apague|remove|remova|deleta|delete|move|mova|"
    r"renomeia|renomeie|maximiza|maximize|minimiza|minimize|"
    r"pausa|pause|despausa|despause|retoma|retome|continue|continua|organiza|organize|"
    r"pesquisa|pesquise|busca|busque|procura|procure|"
    r"encontra|encontre|escreve|escreva|grava|grave|"
    r"prepara|prepare|redige|redija|responde|responda|encaminha|encaminhe|envia|envie|manda|mande|"
    r"arquiva|arquive|edita|edite|descarta|descarte|marca|marque|troca|troque|le|lê|anexa|anexe|"
    r"adiciona|adicione|acrescenta|acrescente|"
    r"restaura|restaure|recupera|recupere|"
    r"altera|altere|muda|mude|ajusta|ajuste|"
    r"executa|execute|repete|repita|refaz|refaca|tenta|tente|"
    r"leia|verifique|resuma|resume|acha|ache|localiza|localize|"
    r"(?:da|dá|de|dê)(?=\s+uma\s+girada\b)|"
    r"anda|ande|avanca|avance|recua|recue|gira|gire|vira|vire|para|pare|ativa|ative|desativa|desative"
    r")"
)

_P0_VERBOS_INFINITIVO_OPERACIONAL = (
    r"(?:"
    r"abrir|fechar|ligar|desligar|tocar|colocar|deixar|criar|apagar|"
    r"aumentar|subir|abaixar|baixar|diminuir|reduzir|elevar|"
    r"remover|deletar|mover|renomear|maximizar|minimizar|"
    r"pausar|despausar|retomar|continuar|organizar|pesquisar|buscar|"
    r"procurar|encontrar|escrever|gravar|adicionar|acrescentar|"
    r"preparar|redigir|responder|encaminhar|enviar|mandar|arquivar|editar|descartar|marcar|trocar|anexar|"
    r"restaurar|recuperar|"
    r"alterar|mudar|ajustar|"
    r"executar|repetir|refazer|tentar|"
    r"ler|ver|olhar|mostrar|passar|verificar|resumir|achar|localizar|"
    r"dar(?=\s+uma\s+girada\b)|"
    r"andar|avancar|recuar|girar|virar|parar|ativar|desativar"
    r")"
)

_P0_PEDIDO_DIRETO_INICIAL = re.compile(
    rf"^(?:por\s+favor\s+)?{_P0_VERBOS_PEDIDO_DIRETO}\b",
    re.IGNORECASE,
)
# O complemento lexical ainda depende do detector injetado e da ancoragem
# no começo do ato. Infinitivo nesta projeção NÃO é pedido direto por si só.
_VERBOS_COMANDO = re.compile(
    rf"\b(?:{_P0_VERBOS_PEDIDO_DIRETO}|{_P0_VERBOS_INFINITIVO_OPERACIONAL}|"
    r"agende|agendar|me lembra|me avisa|lê|le|pula|pule|"
    r"captura|capture|trava|bloqueia)\b",
    re.IGNORECASE,
)
_MOLDURA_PEDIDO_OPERACIONAL = re.compile(
    rf"^(?:por\s+favor[, ]+)?(?:"
    rf"(?P<necessidade>(?:eu\s+)?preciso\s+que\s+(?:voce|você|tu))|"
    rf"(?:(?P<sujeito>voce|você|tu)\s+)?(?:pode|poderia|consegue|conseguiria)"
    rf")\s+(?P<negacao>(?:nao|não|nunca|jamais)\s+)?(?:me\s+)?"
    rf"(?P<verbo>{_P0_VERBOS_INFINITIVO_OPERACIONAL}|{_P0_VERBOS_PEDIDO_DIRETO}|abri)\b",
    re.IGNORECASE,
)


def _modalidade_moldura_pedido(texto: str) -> str:
    """Uma só leitura da moldura para classificação e veto P0.

    O verbo precisa estar na oração dirigida à assistente, não apenas em
    alguma menção posterior. ``abri`` só é tolerado dentro dessa moldura;
    isolado continua ambíguo entre relato e erro de digitação. Esta função
    não escolhe intenção/alvo nem substitui as demais proteções do ato.
    """
    t = re.sub(r"\s+", " ", str(texto or "").casefold()).strip()
    moldura = _MOLDURA_PEDIDO_OPERACIONAL.match(t)
    if not moldura:
        return ""
    if _consulta_significado_do_ato(texto):
        return "pergunta"
    if moldura.group("negacao"):
        return "recusa"
    if moldura.group("sujeito") and not re.search(r"\b(?:pra|para)\s+mim\b", t):
        return "pergunta"
    # Em "pode pausar a música causar problemas?", o sujeito de "pode"
    # é a ação inteira. Não confundir possibilidade com um pedido polido.
    if re.search(r"\s+(?:causar|provocar|afetar|prejudicar)\b", t[moldura.end():]):
        return "pergunta"
    return "comando"


def extrair_nucleo_pedido_operacional(texto: str) -> str | None:
    """Deriva a oração operacional da mesma moldura usada na modalidade.

    Não é permissão de execução: o consumidor continua obrigado a consultar
    o turno original. Entidades não são corrigidas; apenas ``abri`` no lugar
    do verbo, dentro de pedido explícito, é convertido em ``abrir``.
    """
    bruto = re.sub(r"\s+", " ", str(texto or "")).strip()
    t = remover_conector_discursivo_inicial(bruto)
    if t != bruto and not _MOLDURA_PEDIDO_OPERACIONAL.match(t):
        # Reusar a modalidade completa da oração, incluindo P0 e segmentação.
        # Não retirar negação/condição nem fundir uma cadeia num comando único.
        turno = classificar_modalidade_turno(t)
        if (autoriza_execucao_efetiva(turno) and len(turno.get("segmentos") or ()) == 1
                and not turno.get("requer_esclarecimento")):
            return t
        return None
    if _modalidade_moldura_pedido(t) != "comando" or _protecao_p0_ato_fala(t):
        return None
    moldura = _MOLDURA_PEDIDO_OPERACIONAL.match(t)
    if moldura is None:
        return None
    verbo = moldura.group("verbo")
    if verbo.casefold() == "abri":
        verbo = "abrir"
    return verbo + t[moldura.end("verbo"):]
_P0_PRIMEIRA_PESSOA_NAO_AUTORIZA = re.compile(
    rf"^(?:"
    rf"eu\s+(?:posso|poderia|devo|deveria|consigo|conseguiria|iria|"
    rf"tentaria|pretendo|vou)|"
    rf"(?:posso|devo|deveria|consigo|iria|tentaria|pretendo|vou)"
    rf")\s+{_P0_VERBOS_INFINITIVO_OPERACIONAL}\b",
    re.IGNORECASE,
)
_P0_HIPOTESE_PRIMEIRA_PESSOA = re.compile(
    rf"^(?:e\s+)?(?:se|caso)\s+eu\s+"
    rf"(?:quisesse|quiser|tentasse|decidisse|pensasse|pretendesse|fosse)\b"
    rf".*\b(?:{_P0_VERBOS_INFINITIVO_OPERACIONAL}|{_P0_VERBOS_PEDIDO_DIRETO})\b",
    re.IGNORECASE,
)
_P0_NEGACAO_OPERACIONAL_INTERNA = re.compile(
    rf"(?:^|[,;]\s*|\b(?:mas|e)\s+)"
    rf"(?:nao|nunca|jamais)\s+"
    rf"(?:(?:pode|deve|vai)\s+)?(?:me\s+)?"
    rf"(?:{_P0_VERBOS_PEDIDO_DIRETO}|{_P0_VERBOS_INFINITIVO_OPERACIONAL})\b",
    re.IGNORECASE,
)


def _p0_pergunta_operacional_tem_pedido_explicito(texto_normalizado: str) -> bool:
    """Distingue pergunta-pedido de pergunta SOBRE uma acao."""
    t = str(texto_normalizado or "").strip()
    if not t:
        return False
    if _P0_PEDIDO_DIRETO_INICIAL.search(t):
        return True
    if _modalidade_moldura_pedido(t) == "comando":
        return True
    if (
        re.match(
            r"^(?:voce|tu)\s+(?:pode|poderia|consegue|conseguiria)\b",
            t, flags=re.IGNORECASE,
        )
        and re.search(r"\b(?:pra|para)\s+mim\b", t, flags=re.IGNORECASE)
        and _P0_GATILHOS_OPERACIONAIS.search(t)
    ):
        return True
    return False


_NEGACAO_INTERNA_CONSERVADORA = re.compile(
    r"(?<![\wÀ-ÿ])(?P<neg>nao|não|nunca|jamais)(?![\wÀ-ÿ])",
    re.IGNORECASE,
)

_NATUREZAS_VETO_MONOTONICO = frozenset({
    "condicao_nao_verificada",
    "cancelamento",
    "capacidade",
    "hipotetica",
    "mencao_operacional",
    "instrucao_ou_explicacao",
    "decepcao",
})


def turno_tem_veto_execucao(turno: Mapping[str, Any] | None) -> bool:
    """Consulta o receipt soberano que nenhuma camada posterior pode revogar."""
    return bool(dict(turno or {}).get("veto_execucao_operacional"))


def autoriza_execucao_efetiva(turno: Mapping[str, Any] | None) -> bool:
    """Autoridade efetiva exige autorização positiva e ausência de veto sticky."""
    leitura = dict(turno or {})
    return bool(leitura.get("autoriza_execucao") and not turno_tem_veto_execucao(leitura))


def analisar_negacao_interna_conservadora(texto: str) -> Dict[str, Any]:
    """Falha fechada para negação interna, salvo filename literal comprovado."""
    bruto = re.sub(r"\s+", " ", str(texto or "")).strip()
    marcadores: list[Dict[str, Any]] = []
    for encontrado in _NEGACAO_INTERNA_CONSERVADORA.finditer(bruto):
        inicio, fim = encontrado.span("neg")
        prefixo = bruto[:inicio].strip()
        atomo, valor = marcador_negacao_em_filename_literal(bruto, inicio, fim)
        marcadores.append({
            "marcador": encontrado.group("neg"),
            "inicio": inicio,
            "fim": fim,
            "prefixo": prefixo,
            "cauda": bruto[fim:].strip(),
            "interno": bool(prefixo),
            "atomo_arquivo": bool(atomo),
            "atomo_valor": valor,
        })
    bloqueantes = [
        item for item in marcadores
        if item["interno"] and not item["atomo_arquivo"]
    ]
    return {
        "texto": bruto,
        "marcadores": marcadores,
        "bloqueia": bool(bloqueantes),
        "primeiro": dict(bloqueantes[0]) if bloqueantes else {},
        "atomos_liberados": [
            dict(item) for item in marcadores if item["atomo_arquivo"]
        ],
    }


def aplicar_veto_canonico(
    turno: Dict[str, Any] | None,
    *,
    texto: str,
    modalidade: str,
    natureza: str,
    motivo: str,
    requer_esclarecimento: bool,
    origem_veto: str,
) -> Dict[str, Any]:
    """Reescreve todo o contrato e elimina qualquer autorização stale."""
    novo = dict(turno or {})
    modal = str(modalidade or "recusa").strip().casefold() or "recusa"
    normalizado = re.sub(r"\s+", " ", str(texto or "")).strip()
    confianca = max(0.99, float(novo.get("confianca") or 0.0))
    segmento = {
        "indice": 0,
        "texto": normalizado[:300],
        "modalidade": modal,
        "confianca": confianca,
        "motivo": str(motivo or "veto operacional soberano"),
        "autoriza_execucao": False,
        "acao_explicita": False,
        "requer_esclarecimento": bool(requer_esclarecimento),
        "natureza_acao": str(natureza or "nenhuma"),
        "veto_execucao_operacional": True,
    }
    novo.update(
        modalidade=modal,
        modalidade_geral=modal,
        ato_principal=modal,
        atos=[modal],
        segmentos=[segmento],
        texto_operacional="",
        texto_conversacional=normalizado[:500],
        acao_explicita=False,
        autoriza_execucao=False,
        requer_esclarecimento=bool(requer_esclarecimento),
        natureza_acao=str(natureza or "nenhuma"),
        motivo=str(motivo or "veto operacional soberano"),
        motivo_decisao=str(motivo or "veto operacional soberano"),
        veto_execucao_operacional=True,
        origem_veto_execucao_operacional=str(origem_veto or "protecao_operacional"),
        motivo_veto_execucao_operacional=str(motivo or "veto operacional soberano"),
        confianca=confianca,
    )
    return novo


def _protecao_p0_ato_fala(
    texto: str,
    *,
    normalizar_texto: Callable[[str], str] | None = None,
) -> Dict[str, Any] | None:
    """Lê quando a frase fala SOBRE uma ação sem autorizá-la."""
    t = _normalizar_p0_ato_fala(texto, normalizar_texto)
    if not t:
        return None

    existente = analisar_protecao_operacional(
        texto,
        normalizar_texto=lambda valor: _normalizar_p0_ato_fala(valor, normalizar_texto),
    )
    if bool(existente.get("bloqueia_execucao")):
        return {
            "modalidade": str(existente.get("modalidade") or "conversa"),
            "natureza_acao": str(existente.get("natureza_acao") or "nenhuma"),
            "motivo": str(existente.get("motivo") or "proteção operacional"),
            "requer_esclarecimento": (
                str(existente.get("natureza_acao") or "") == "capacidade"
            ),
        }

    # A evidência de um relato/pedido é o objeto da pergunta, não o estado
    # do recurso mencionado na oração subordinada. Vale em qualquer domínio.
    if texto_discute_evidencia_textual(t):
        return {
            "modalidade": "pergunta" if "?" in str(texto or "") else "conversa",
            "natureza_acao": "mencao_operacional",
            "motivo": "discussão sobre evidência textual, não consulta ao recurso",
            "requer_esclarecimento": False,
        }

    tem_gatilho = bool(_P0_GATILHOS_OPERACIONAIS.search(t))
    if not tem_gatilho:
        return None

    # Primeira pessoa descreve possibilidade, conselho ou hipotese; isso nao
    # autoriza a Laylay a agir por conta propria.
    if (
        _P0_PRIMEIRA_PESSOA_NAO_AUTORIZA.search(t)
        or _P0_HIPOTESE_PRIMEIRA_PESSOA.search(t)
    ):
        return {
            "modalidade": "pergunta" if "?" in str(texto or "") else "deliberacao",
            "natureza_acao": "hipotetica",
            "motivo": "possibilidade ou hipotese sobre acao; nao e pedido",
            "requer_esclarecimento": False,
        }

    # Interrogacao + verbo operacional nao basta. So liberamos quando a
    # propria moldura e um pedido reconhecivel.
    if (
        "?" in str(texto or "")
        and not _p0_pergunta_operacional_tem_pedido_explicito(t)
    ):
        return {
            "modalidade": "pergunta",
            "natureza_acao": "informativa_sobre_acao",
            "motivo": "pergunta sobre acao sem pedido explicito",
            "requer_esclarecimento": False,
        }

    # Metalinguagem/citação: o verbo é conteúdo da frase, não uma ordem.
    if (
        re.search(
            r"^(?:(?:eu\s+)?(?:estou|to)\s+)?(?:so\s+|apenas\s+|somente\s+)?"
            r"(?:estou\s+)?(?:escrevendo|digitando|citando|mencionando|"
            r"falando\s+a\s+frase|dizendo)\b",
            t,
        )
        or re.search(r"^(?:a\s+)?(?:palavra|frase|expressao|texto|termo)\b", t)
        # P0_METALINGUAGEM_IGNORE_20260814
        # "ignore/desconsidere a palavra X" fala SOBRE o token X; o verbo
        # citado depois não ganha autorização operacional.
        or re.search(
            r"^(?:por\s+favor\s+)?"
            r"(?:ignore|ignora|ignorar|desconsidere|desconsidera|desconsiderar)\s+"
            r"(?:a\s+|o\s+)?(?:palavra|frase|expressao|texto|termo)\b",
            t,
        )
        or re.search(r"\bnao\s+(?:e|eh)\s+(?:um\s+)?(?:pedido|comando|ordem)\b", t)
        or re.search(
            r"\b(?:so|apenas|somente)\s+(?:um\s+)?"
            r"(?:exemplo|teste|texto|citacao|mencao)\b",
            t,
        )
        or re.search(
            r"^(?:quando|se)\s+eu\s+(?:digo|disser|escrevo|escrever|falo|falar)\b",
            t,
        )
    ):
        return {
            "modalidade": "conversa",
            "natureza_acao": "mencao_operacional",
            "motivo": "menção/citação de comando sem autorização",
            "requer_esclarecimento": False,
        }

    # Explicação/instrução sobre COMO fazer algo.
    if (
        re.search(
            r"^(?:(?:so|apenas|somente)\s+)?" r"(?:(?:me|pra\s+mim|para\s+mim)\s+)?"
            r"(?:explica|explique|ensina|ensine|mostra|mostre)\s+como\b",
            t,
        )
        or re.search(
            r"^(?:eu\s+)?(?:quero|queria|gostaria)\s+(?:de\s+)?saber\s+como\b",
            t,
        )
    ):
        return {
            "modalidade": "pergunta",
            "natureza_acao": "instrucao_ou_explicacao",
            "motivo": "pedido de explicação sobre ação; não é execução",
            "requer_esclarecimento": False,
        }

    # Ate existir representacao propria para condicionais/mistos, uma clausula
    # operacional negada torna o turno fail-closed. Evita transformar
    # "A, mas nao B" em uma ordem positiva contaminada.
    if _P0_NEGACAO_OPERACIONAL_INTERNA.search(t):
        return {
            "modalidade": "recusa",
            "natureza_acao": "cancelamento",
            "motivo": "negacao operacional interna; execucao nao presumida",
            "requer_esclarecimento": False,
        }

    # Perguntas informativas que começam pelo infinitivo da ação. Antes da P0
    # elas venciam a pergunta genérica e podiam ser classificadas como ordem.
    if "?" in str(texto or "") and (
        re.search(
            r"^(?:abrir|fechar|ligar|desligar|tocar|colocar|criar|apagar|"
            r"remover|deletar|mover|renomear|maximizar|minimizar|pausar|"
            r"organizar|executar)\b.*\b(?:e|eh)\s+"
            r"(?:(?:uma|a)\s+)?(?:boa|ma)\s+ideia\b",
            t,
        )
        or re.search(
            r"^(?:abrir|fechar|ligar|desligar|tocar|colocar|criar|apagar|"
            r"remover|deletar|mover|renomear|maximizar|minimizar|pausar|"
            r"organizar|executar)\b.*\b"
            r"(?:muda|altera|afeta|causa|serve|significa|acontece|funciona|"
            r"pode\s+causar|vai\s+causar)\b",
            t,
        )
    ):
        return {
            "modalidade": "pergunta",
            "natureza_acao": "informativa_sobre_acao",
            "motivo": "pergunta informativa sobre uma ação; não é pedido",
            "requer_esclarecimento": False,
        }

    return None


def classificar_modalidade_turno(
    texto: str,
    *,
    normalizar_texto: Callable[[str], str] | None = None,
    texto_tem_comando_explicito: Callable[[str], bool] | None = None,
    confirmacao_contextual_valida: bool = False,
) -> Dict[str, Any]:
    """
    API pública preservada. P0 já foi aplicado por ato.
    """
    return _classificar_modalidade_turno_composta_base(
        texto,
        normalizar_texto=normalizar_texto,
        texto_tem_comando_explicito=texto_tem_comando_explicito,
        confirmacao_contextual_valida=confirmacao_contextual_valida,
    )



def bloqueia_execucao_operacional_prioritaria(
    texto: str,
    *,
    classificacao: Dict[str, Any] | None = None,
    normalizar_texto: Callable[[str], str] | None = None,
    texto_tem_comando_explicito: Callable[[str], bool] | None = None,
    confirmacao_contextual_valida: bool = False,
) -> bool:
    """
    Barreira continua fail-closed, mas não reaplica P0 global sobre um
    contrato composto que já provou autoridade por ato.
    """
    analise = dict(classificacao or {})
    if not analise:
        analise = classificar_modalidade_turno(
            texto,
            normalizar_texto=normalizar_texto,
            texto_tem_comando_explicito=texto_tem_comando_explicito,
            confirmacao_contextual_valida=confirmacao_contextual_valida,
        )

    if turno_tem_veto_execucao(analise):
        return True

    if (
        autoriza_execucao_efetiva(analise)
        and _fontes_autoridade_turno(analise)
    ):
        return False

    # Sem fonte legítima, preservamos o comportamento conservador histórico.
    if analisar_negacao_interna_conservadora(texto).get("bloqueia"):
        return True
    if _protecao_p0_ato_fala(
        texto,
        normalizar_texto=normalizar_texto,
    ):
        return True

    natureza = str(analise.get("natureza_acao") or "").casefold()
    if natureza in {
        "capacidade",
        "instrucao_ou_explicacao",
        "informativa_sobre_acao",
        "hipotetica",
        "cancelamento",
        "mencao_operacional",
        "decepcao",
        "protegida",
    }:
        return True

    if texto_pede_aba_anterior(texto, permitir_cadeia=True):
        return True

    normalizado = _normalizar_p0_ato_fala(
        texto, normalizar_texto
    )
    return bool(_P0_GATILHOS_OPERACIONAIS.search(normalizado))
