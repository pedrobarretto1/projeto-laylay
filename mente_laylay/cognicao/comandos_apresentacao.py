"""Reconhece a admissão explícita do roteiro local de apresentação."""

import re

from mente_laylay.cognicao.normalizacao_linguagem import normalizar_texto_basico


def detectar_comando_apresentacao(texto: str) -> str:
    frase = normalizar_texto_basico(texto).strip(" .!?")
    frase = re.sub(r"^(?:laylay|lay)[, ]+", "", frase)
    pedido = re.fullmatch(
        r"(?:pode |por favor )?(comeca|comece|comecar|inicia|inicie|iniciar|"
        r"para|pare|parar|encerra|encerre|encerrar) a apresentacao"
        r"(?: (?:da laylay|do tcc))?",
        frase,
    )
    if not pedido:
        return ""
    return "parar" if pedido[1].startswith(("par", "encerr")) else "iniciar"
