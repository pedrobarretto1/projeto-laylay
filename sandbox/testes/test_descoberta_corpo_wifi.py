import hmac
from queue import Queue
import socket
from threading import Thread

import pytest

from mente_laylay.especialistas import corpo_wifi_transporte as wifi


@pytest.mark.parametrize("prova", ["correta", "incorreta", "legado"])
def test_ip_descoberto_so_recebe_prova_apos_autenticar_o_corpo(monkeypatch, prova):
    token = "a" * 64
    recibos = Queue()
    com_erro = Queue()
    servidor_nonce = b"f" * 32
    with socket.socket() as servidor:
        servidor.bind(("127.0.0.1", 0))
        servidor.listen()
        servidor.settimeout(3)
        cfg = wifi.ConfiguracaoCorpoWifi("127.0.0.2", servidor.getsockname()[1], token)
        monkeypatch.setattr(wifi, "_descobrir_enderecos_corpo", lambda _: ["127.0.0.1"])

        def responder():
            try:
                conexao, _ = servidor.accept()
                with conexao, conexao.makefile("rb") as entrada:
                    conexao.settimeout(2)
                    inicio = entrada.readline()
                    recibos.put(inicio)
                    cliente = inicio.split()[2]
                    nonces = b":" + cliente + b":" + servidor_nonce
                    if prova == "legado":
                        desafio = b"ERROR 1 WIFI_HELLO\n"
                    else:
                        chave = token.encode() if prova == "correta" else b"b" * 64
                        mac = hmac.digest(chave, b"WIFI:S" + nonces, "sha256").hex().encode()
                        desafio = b"WIFI_CHALLENGE 1 " + servidor_nonce + b" " + mac + b"\n"
                    conexao.sendall(desafio)
                    recebido = entrada.readline()
                    recibos.put(recebido)
                    if prova == "correta":
                        mac = hmac.digest(token.encode(), b"WIFI:C" + nonces, "sha256").hex().encode()
                        assert recebido == b"WIFI_AUTH 1 " + mac + b"\n"
                        conexao.sendall(b"AUTH_OK 1\n")
            except Exception as erro:
                com_erro.put(erro)

        tarefa = Thread(target=responder, daemon=True)
        tarefa.start()
        if prova == "correta":
            fluxo = wifi.abrir_corpo_tcp(cfg)
            try:
                assert fluxo.endpoint == f"127.0.0.1:{cfg.porta}"
            finally:
                fluxo.close()
        else:
            with pytest.raises(wifi.ConexaoCorpoIndisponivel):
                wifi.abrir_corpo_tcp(cfg)
        tarefa.join(4)
        assert not tarefa.is_alive()
        if not com_erro.empty():
            raise com_erro.get()
        primeiro, segundo = recibos.get_nowait(), recibos.get_nowait()
        assert primeiro.startswith(b"WIFI_HELLO 1 ")
        assert token.encode() not in primeiro + segundo
        if prova != "correta":
            assert not segundo
