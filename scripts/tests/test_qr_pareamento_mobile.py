from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QLineEdit, QWidget

from cliente.terminal_2 import interface_web_v1


@pytest.mark.parametrize(("codigo", "gerador_disponivel"), [
    ("Abcd0123-_" * 4 + "XYZ", True),
    ("Abcd0123-_" * 4 + "XYZ", False),
    (None, True),
])
def test_janela_de_pareamento_exibe_qr_e_preserva_copia_manual(
    monkeypatch, codigo, gerador_disponivel,
):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(interface_web_v1, "carregar_codigo_pareamento_mobile", lambda _: codigo)
    if not gerador_disponivel:
        monkeypatch.setattr(interface_web_v1, "_qr_pareamento_mobile", lambda _: None)
    janelas = []
    monkeypatch.setattr(QDialog, "exec", lambda janela: janelas.append(janela))
    pai = QWidget()
    pai.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    interface_web_v1.PonteInterfaceWebV1._abrir_pareamento_mobile(SimpleNamespace(janela=pai))
    janela, = janelas
    assert janela.parentWidget() is pai
    assert janela.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert janela.windowModality() == Qt.WindowModality.WindowModal
    campo = janela.findChild(QLineEdit)
    codigos_qr = [rotulo for rotulo in janela.findChildren(QLabel)
                  if rotulo.accessibleName() == "QR Code da chave móvel"]
    assert bool(codigos_qr) is bool(codigo and gerador_disponivel)
    if codigo:
        assert campo.isReadOnly() and campo.text() == codigo
    else:
        assert campo is None
    if codigos_qr:
        assert not codigos_qr[0].pixmap().isNull()
    janela.close()
    app.processEvents()
