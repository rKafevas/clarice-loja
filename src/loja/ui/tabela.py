"""Célula que ordena valores monetários e quantidades como números."""

from PySide6.QtWidgets import QTableWidgetItem


class ItemOrdenavel(QTableWidgetItem):
    def __init__(self, texto: str, numero: int | None = None) -> None:
        super().__init__(texto)
        self.numero = numero

    def __lt__(self, outro: QTableWidgetItem) -> bool:
        if (
            isinstance(outro, ItemOrdenavel)
            and self.numero is not None
            and outro.numero is not None
        ):
            return self.numero < outro.numero
        return self.text().casefold() < outro.text().casefold()
