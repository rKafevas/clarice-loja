"""Campos de entrada compartilhados pelos formulários da loja."""

import re

from PySide6.QtGui import QFocusEvent, QValidator
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from loja.utils.dinheiro import ler_centavos


class ValidadorReais(QValidator):
    """Aceita apenas reais não negativos com até duas casas decimais."""

    def __init__(self, limite_centavos: int = 2**63 - 1, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.limite_centavos = limite_centavos

    def validate(self, texto: str, posicao: int) -> tuple[QValidator.State, str, int]:
        if not texto:
            return QValidator.State.Intermediate, texto, posicao
        if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:,[0-9]{0,2})?", texto):
            return QValidator.State.Invalid, texto, posicao
        reais, _, centavos = texto.partition(",")
        if len(reais) > len(str(self.limite_centavos // 100)):
            return QValidator.State.Invalid, texto, posicao
        valor = int(reais) * 100 + int(centavos.ljust(2, "0") or "0")
        if valor > self.limite_centavos:
            return QValidator.State.Invalid, texto, posicao
        estado = QValidator.State.Intermediate if texto.endswith(",") else QValidator.State.Acceptable
        return estado, texto, posicao


class CampoValorReais(QLineEdit):
    def __init__(
        self,
        texto: str = "0,00",
        limite_centavos: int = 2**63 - 1,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(texto, parent)
        self.setValidator(ValidadorReais(limite_centavos, self))
        self.setMaxLength(20)
        self.setToolTip("Digite um valor em reais, como 12,50.")

    def normalizar(self) -> None:
        texto = self.text()
        if not texto:
            return
        if texto.endswith(","):
            texto += "00"
        try:
            valor = ler_centavos(texto)
        except ValueError:
            return
        normalizado = f"{valor // 100},{valor % 100:02d}"
        if self.text() != normalizado:
            self.setText(normalizado)

    def focusOutEvent(self, evento: QFocusEvent) -> None:
        self.normalizar()
        super().focusOutEvent(evento)


def pedir_valor_reais(
    parent: QWidget, titulo: str, rotulo: str, inicial_centavos: int = 0
) -> int | None:
    dialogo = QDialog(parent)
    dialogo.setWindowTitle(titulo)
    dialogo.setMinimumWidth(350)
    layout = QVBoxLayout(dialogo)
    layout.addWidget(QLabel(rotulo))
    campo = CampoValorReais(f"{inicial_centavos // 100},{inicial_centavos % 100:02d}")
    campo.selectAll()
    layout.addWidget(campo)
    botoes = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    botoes.button(QDialogButtonBox.StandardButton.Ok).setText("Confirmar")
    botoes.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")

    def confirmar() -> None:
        campo.normalizar()
        try:
            valor = ler_centavos(campo.text())
        except ValueError as erro:
            QMessageBox.warning(dialogo, titulo, str(erro))
            campo.setFocus()
            return
        dialogo.setProperty("valor_centavos", valor)
        dialogo.accept()

    botoes.accepted.connect(confirmar)
    botoes.rejected.connect(dialogo.reject)
    layout.addWidget(botoes)
    if dialogo.exec() != QDialog.DialogCode.Accepted:
        return None
    return int(dialogo.property("valor_centavos"))
