"""Configure somente a instalacao local, sem abrir portas ou mover o corpo."""
from __future__ import annotations
import argparse
from pathlib import Path
import os
import tempfile

PERFIL = {
    "LAYLAY_ROSTO_PORTA": "WIFI",
    "LAYLAY_CORPO_PERFIL": "exploracao_chao",
    "LAYLAY_CORPO_PWM_MINIMO": "170",
    "LAYLAY_CORPO_PWM_MAXIMO": "255",
}

def preparar(raiz: Path, *, explorar: bool = False, porta: str = "WIFI") -> None:
    raiz = raiz.resolve()
    destino = raiz / "configuracao.env"
    origem = destino if destino.exists() else raiz / "configuracao.codigo.example.env"
    linhas = origem.read_text(encoding="utf-8-sig").splitlines()
    opcoes = {**PERFIL, "LAYLAY_ROSTO_PORTA": porta,
        "LAYLAY_CORPO_COMPANHIA_BANCADA_AO_INICIAR": "1" if explorar else "0",
        "LAYLAY_CORPO_PASSEIO_BANCADA_AO_INICIAR": "1" if explorar else "0"}
    # Replace only hardware keys; preserve model, secrets and comments.
    resultado = []
    for linha in linhas:
        chave = linha.partition("=")[0].strip()
        if chave in opcoes and "=" in linha:
            continue
        resultado.append(linha)
    resultado += ["", "# Perfil corporal desta instalacao", *(f"{k}={v}" for k,v in opcoes.items())]
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=raiz,
        prefix=".corpo-config-", suffix=".tmp", delete=False) as f:
        temporario = Path(f.name)
        f.write("\n".join(resultado) + "\n")
    try:
        os.replace(temporario, destino)
    finally:
        temporario.unlink(missing_ok=True)

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--explorar", action="store_true", help="Autoriza companhia e passeio ao iniciar")
    parser.add_argument("--porta", choices=["WIFI","AUTO","BLE"], default="WIFI")
    args = parser.parse_args()
    raiz = Path(__file__).resolve().parents[1]
    preparar(raiz, explorar=args.explorar, porta=args.porta)
    print("Perfil exploracao_chao; passeio ao iniciar:", "SIM" if args.explorar else "NAO")
    print("Transporte:",args.porta)
    if args.porta in {"WIFI","BLE"} and not (raiz/"memoria/corpo_wifi.json").is_file():
        print("Pareamento ausente: configure o corpo pela USB antes de abrir.")
    print("Sem sensor inferior: use somente piso plano longe de bordas. Reinicie a Laylay.")

if __name__ == "__main__":
    main()
