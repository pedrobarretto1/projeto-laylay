"""Serve somente a página local da demonstração, na interface de loopback."""

from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
from urllib.parse import urlsplit


HOST_APRESENTACAO = "127.0.0.1"
PORTA_APRESENTACAO = 8878
URL_APRESENTACAO = f"http://{HOST_APRESENTACAO}:{PORTA_APRESENTACAO}/"


class PaginaApresentacao:
    def __init__(self, arquivo: Path) -> None:
        self.arquivo = arquivo
        self._lock = Lock()
        self._servidor: ThreadingHTTPServer | None = None

    def preparar(self) -> bool:
        with self._lock:
            try:
                conteudo = self.arquivo.read_bytes()
            except OSError:
                return False
            if self._confirma_pagina(conteudo):
                return True
            if self._servidor is not None:
                return False

            class ApresentacaoHandler(BaseHTTPRequestHandler):
                def do_GET(self) -> None:
                    if urlsplit(self.path).path not in {"/", "/index.html"}:
                        self.send_error(404)
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(conteudo)))
                    self.end_headers()
                    self.wfile.write(conteudo)

                def log_message(self, *_args) -> None:
                    pass

            try:
                servidor = ThreadingHTTPServer((HOST_APRESENTACAO, PORTA_APRESENTACAO), ApresentacaoHandler)
            except OSError:
                # A porta pode pertencer ao lançador manual. Confirme o conteúdo
                # antes de permitir que a Laylay abra esse endereço.
                return self._confirma_pagina(conteudo)
            self._servidor = servidor
            Thread(target=servidor.serve_forever, daemon=True, name="Laylay-TCC-HTTP").start()
            return self._confirma_pagina(conteudo)

    @staticmethod
    def _confirma_pagina(conteudo: bytes) -> bool:
        cliente = HTTPConnection(HOST_APRESENTACAO, PORTA_APRESENTACAO, timeout=0.75)
        try:
            cliente.request("GET", "/")
            resposta = cliente.getresponse()
            return resposta.status == 200 and resposta.read(len(conteudo) + 1) == conteudo
        except OSError:
            return False
        finally:
            cliente.close()
