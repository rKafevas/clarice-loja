"""Executa trabalho demorado fora da thread da interface."""

from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, Signal


class SinaisTarefa(QObject):
    concluida = Signal(object)
    erro = Signal(str)


class Tarefa(QRunnable):
    def __init__(self, executar: Callable[[], object]) -> None:
        super().__init__()
        self.executar = executar
        self.sinais = SinaisTarefa()

    def run(self) -> None:
        try:
            resultado = self.executar()
        except Exception as erro:
            self.sinais.erro.emit(str(erro))
        else:
            self.sinais.concluida.emit(resultado)
