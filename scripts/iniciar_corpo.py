"""Inicializacao explicita do corpo fisico a partir de uma copia do Git."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile

from mente_laylay.especialistas.corpo_wifi_transporte import (
    carregar_configuracao_corpo_wifi, ConfiguracaoCorpoWifiInvalida,
)
from scripts.preparar_perfil_corpo import preparar

RAIZ = Path(__file__).resolve().parents[1]


def arquivo_cache() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "Laylay" / "corpo" / "corpo_wifi.json"


def copiar_pareamento(origem: Path, destino: Path) -> None:
    """Copia explicita de um pareamento valido, nunca sobre outro token."""
    cfg = carregar_configuracao_corpo_wifi(origem)
    if cfg is None:
        raise ValueError("O arquivo de origem nao tem pareamento ativo.")
    atual = carregar_configuracao_corpo_wifi(destino)
    if atual is not None:
        if atual != cfg:
            raise ValueError("Ja existe outro pareamento ativo no destino. Preserve-o antes de trocar.")
        return
    if destino.exists():
        raise ValueError("O destino ja tem configuracao desativada. Preserve-a antes de importar.")
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destino.parent, prefix=".pareamento-", suffix=".tmp", delete=False) as f:
        tmp = Path(f.name)
        f.write(origem.read_bytes())
    try:
        if carregar_configuracao_corpo_wifi(tmp) != cfg:
            raise ValueError("O arquivo de origem mudou durante a copia.")
        os.replace(tmp, destino)
    finally:
        tmp.unlink(missing_ok=True)


def escolher_pareamento(raiz: Path, cache: Path) -> Path:
    local = raiz / "memoria/corpo_wifi.json"
    if carregar_configuracao_corpo_wifi(local) is not None:
        return local
    if local.exists():
        raise ValueError("Pareamento local desativado. Reconfigure-o no menu Hardware.")
    if carregar_configuracao_corpo_wifi(cache) is not None:
        if input("Usar o pareamento privado salvo neste usuario do Windows? [S/N] ").strip().lower() == "s":
            copiar_pareamento(cache, local)
            return local
    print("Primeiro uso do corpo nesta copia.")
    print("1 - Importar corpo_wifi.json de um pendrive ou outra pasta privada")
    print("2 - Parear pela USB e configurar a rede de 2,4 GHz")
    print("0 - Sair")
    escolha = input("Opcao: ").strip()
    if escolha == "1":
        origem = Path(input("Caminho do arquivo corpo_wifi.json: ").strip().strip('"')).expanduser()
        copiar_pareamento(origem, local)
    elif escolha == "2":
        print("Um novo pareamento troca a chave do corpo; as outras instalacoes precisam da nova chave.")
        if input("Confirma a troca? [S/N] ").strip().lower() != "s":
            raise ValueError("Pareamento cancelado.")
        print("Conecte o ESP32 pela USB e feche a Laylay e o monitor serial.")
        subprocess.run([sys.executable, "-m", "scripts.configurar_corpo_wifi"], cwd=raiz, check=True)
    else:
        raise ValueError("Inicializacao cancelada.")
    if carregar_configuracao_corpo_wifi(local) is None:
        raise ValueError("Pareamento nao confirmado. Nenhum motor foi iniciado.")
    return local


def main() -> int:
    try:
        cache = arquivo_cache()
        local = escolher_pareamento(RAIZ, cache)
        if not cache.exists():
            if input("Guardar pareamento privado neste usuario para futuras copias do Git? [S/N] ").strip().lower() == "s":
                copiar_pareamento(local, cache)
        elif carregar_configuracao_corpo_wifi(cache) != carregar_configuracao_corpo_wifi(local):
            print("Existe outro pareamento no cache. Ele foi preservado.")
        print("Pareamento local disponivel; a conexao Wi-Fi sera verificada pela Laylay. Sensor inferior desativado.")
        print("Coloque o robo em piso plano, longe de bordas, e desconecte a USB.")
        if input("Autoriza companhia e exploracao automatica? [S/N] ").strip().lower() != "s":
            print("Exploracao nao autorizada. Nenhum motor foi iniciado.")
            return 0
        if input("A rede do ESP32 mudou e precisa ser configurada pela USB? [S/N] ").strip().lower() == "s":
            print("Conecte o ESP32 pela USB. O configurador vai reutilizar a chave local.")
            subprocess.run([sys.executable, "-m", "scripts.configurar_corpo_wifi"], cwd=RAIZ, check=True)
            if carregar_configuracao_corpo_wifi(local) is None:
                raise ValueError("Pareamento nao confirmado.")
            print("Retire a USB e coloque o robo em piso plano, longe de bordas.")
            if input("Pronto para iniciar? [S/N] ").strip().lower() != "s":
                return 0
        preparar(RAIZ, explorar=True, porta="WIFI")
        # Overrides inherited hardware settings only for this child process.
        env = {**os.environ, "LAYLAY_ROSTO_PORTA": "WIFI",
            "LAYLAY_CORPO_WIFI_CONFIG": str(local),
            "LAYLAY_CORPO_PERFIL": "exploracao_chao",
            "LAYLAY_CORPO_COMPANHIA_BANCADA_AO_INICIAR": "1",
            "LAYLAY_CORPO_PASSEIO_BANCADA_AO_INICIAR": "1",
            "LAYLAY_CORPO_PWM_MINIMO": "170", "LAYLAY_CORPO_PWM_MAXIMO": "255"}
        print("Abrindo a Laylay com perfil exploracao_chao e pareamento local.")
        return subprocess.call([sys.executable, str(RAIZ / "laylay.py")], cwd=RAIZ, env=env)
    except (ConfiguracaoCorpoWifiInvalida, ValueError, OSError, subprocess.SubprocessError, EOFError):
        # Never print a parser exception, config content, path with credential, or token.
        print("Nao foi possivel preparar o corpo. Confira o arquivo de pareamento e a rede; consulte o guia do firmware.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
