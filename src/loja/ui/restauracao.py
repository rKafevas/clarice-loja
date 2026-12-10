"""Seleção e confirmação de restauração de backup pela dona."""

import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from loja.services.restauracao import RestauracaoService
from loja.ui.tarefas import Tarefa


class PainelRestauracao(QWidget):
    def __init__(
        self,
        servico: RestauracaoService,
        ator_id: int,
        ao_restaurar: Callable[[Path], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.servico = servico
        self.ator_id = ator_id
        self.ao_restaurar = ao_restaurar
        self.origem: Path | None = None
        self.tarefa: Tarefa | None = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Backups disponíveis na pasta da loja:"))
        self.lista = QListWidget()
        self.lista.itemSelectionChanged.connect(self._selecionar)
        layout.addWidget(self.lista)
        acoes = QHBoxLayout()
        atualizar = QPushButton("Atualizar lista")
        atualizar.clicked.connect(self.atualizar)
        acoes.addWidget(atualizar)
        procurar = QPushButton("Procurar outro arquivo…")
        procurar.clicked.connect(self.procurar)
        acoes.addWidget(procurar)
        acoes.addStretch()
        layout.addLayout(acoes)
        self.selecionado = QLabel("Nenhum backup selecionado.")
        self.selecionado.setProperty("role", "subtle")
        self.selecionado.setWordWrap(True)
        layout.addWidget(self.selecionado)
        self.restaurar_botao = QPushButton("Verificar e restaurar")
        self.restaurar_botao.setProperty("role", "danger")
        self.restaurar_botao.setEnabled(False)
        self.restaurar_botao.clicked.connect(self.restaurar)
        layout.addWidget(self.restaurar_botao)
        self.estado = QLabel("A restauração substitui os dados atuais após fechar o aplicativo.")
        self.estado.setProperty("role", "status")
        self.estado.setProperty("tone", "warning")
        self.estado.setWordWrap(True)
        layout.addWidget(self.estado)
        self.atualizar()

    def atualizar(self) -> None:
        self.origem = None
        self.selecionado.setText("Nenhum backup selecionado.")
        self.restaurar_botao.setEnabled(False)
        self.estado.setText("A restauração substitui os dados atuais após fechar o aplicativo.")
        self.lista.clear()
        for caminho in self.servico.listar(self.ator_id):
            item = QListWidgetItem(self._descricao_backup(caminho))
            item.setToolTip(str(caminho))
            item.setData(Qt.ItemDataRole.UserRole, str(caminho))
            self.lista.addItem(item)
        if self.lista.count() == 0:
            self.estado.setText("Nenhum backup encontrado na pasta da loja. Você pode procurar outro arquivo.")

    @staticmethod
    def _descricao_backup(caminho: Path) -> str:
        partes = re.fullmatch(r"([a-z_]+)_(\d{8})T(\d{6})\d*Z\.db", caminho.name)
        if partes is None:
            return caminho.name
        tipos = {
            "diario": "Diário",
            "fechamento": "Fechamento",
            "pre_migracao": "Antes da migração",
            "pre_restauracao": "Antes da restauração",
        }
        data = datetime.strptime(partes[2] + partes[3], "%Y%m%d%H%M%S")
        try:
            tamanho = f" · {caminho.stat().st_size / 1024 / 1024:.1f} MB"
        except OSError:
            tamanho = ""
        return f"{tipos.get(partes[1], partes[1].replace('_', ' ').title())} · {data:%d/%m/%Y %H:%M:%S} UTC{tamanho}"

    def _selecionar(self) -> None:
        item = self.lista.currentItem()
        if item is not None:
            self._definir_origem(Path(item.data(Qt.ItemDataRole.UserRole)))

    def _definir_origem(self, caminho: Path) -> None:
        self.origem = caminho
        self.selecionado.setText(str(caminho))
        self.restaurar_botao.setEnabled(True)

    def procurar(self) -> None:
        caminho, _ = QFileDialog.getOpenFileName(
            self,
            "Escolher backup da Beauty Makeup",
            str(self.servico.pasta_backup(self.ator_id)),
            "Banco da Beauty Makeup (*.db);;Todos os arquivos (*)",
        )
        if caminho:
            self.lista.clearSelection()
            self._definir_origem(Path(caminho))

    def restaurar(self) -> None:
        if self.origem is None:
            return
        origem = self.origem
        self.restaurar_botao.setEnabled(False)
        self.estado.setText("Verificando a integridade e a versão do backup…")
        self.tarefa = Tarefa(lambda: self.servico.preparar(self.ator_id, origem))
        self.tarefa.sinais.concluida.connect(lambda _: self._confirmar(origem))
        self.tarefa.sinais.erro.connect(self._erro)
        QThreadPool.globalInstance().start(self.tarefa)

    def _erro(self, mensagem: str) -> None:
        self.tarefa = None
        self.restaurar_botao.setEnabled(True)
        self.estado.setText("Não foi possível validar o backup.")
        QMessageBox.warning(self, "Restaurar backup", mensagem)

    def _confirmar(self, origem: Path) -> None:
        self.tarefa = None
        self.restaurar_botao.setEnabled(True)
        resposta = QMessageBox.question(
            self,
            "Confirmar restauração",
            f"Restaurar {origem.name}?\n\n"
            "O aplicativo será fechado. Antes da troca, uma cópia dos dados atuais "
            "será salva como pre_restauracao na pasta de backups. "
            "Depois, abra o aplicativo novamente para entrar com os dados restaurados.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if resposta == QMessageBox.StandardButton.Yes:
            self.estado.setText("Fechando o aplicativo para restaurar o backup…")
            self.ao_restaurar(origem)
        else:
            self.estado.setText("Restauração cancelada.")
