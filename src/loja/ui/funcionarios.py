"""Cadastro de funcionários disponível apenas para a dona."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from loja.services.auth import AuthService, FuncionarioResumo


class DialogoFuncionario(QDialog):
    def __init__(
        self,
        servico: AuthService,
        ator_id: int,
        funcionario: FuncionarioResumo | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.servico = servico
        self.ator_id = ator_id
        self.funcionario = funcionario
        self.setWindowTitle("Editar funcionário" if funcionario else "Novo funcionário")
        layout = QVBoxLayout(self)
        campos = QFormLayout()
        self.nome = QLineEdit(funcionario.nome if funcionario else "")
        self.login = QLineEdit(funcionario.login if funcionario else "")
        self.login.setReadOnly(funcionario is not None)
        self.senha = QLineEdit()
        self.senha.setEchoMode(QLineEdit.EchoMode.Password)
        self.senha.setPlaceholderText(
            "Deixe vazio para manter a senha" if funcionario else "Mínimo de 8 caracteres"
        )
        campos.addRow("Nome", self.nome)
        campos.addRow("Usuário", self.login)
        campos.addRow("Nova senha" if funcionario else "Senha", self.senha)
        mostrar_senha = QCheckBox("Mostrar senha")
        mostrar_senha.toggled.connect(
            lambda visivel: self.senha.setEchoMode(
                QLineEdit.EchoMode.Normal if visivel else QLineEdit.EchoMode.Password
            )
        )
        campos.addRow("", mostrar_senha)
        layout.addLayout(campos)
        acoes = QHBoxLayout()
        cancelar = QPushButton("Cancelar")
        cancelar.clicked.connect(self.reject)
        salvar = QPushButton("Salvar")
        salvar.setProperty("role", "primary")
        salvar.clicked.connect(self.salvar)
        acoes.addStretch()
        acoes.addWidget(cancelar)
        acoes.addWidget(salvar)
        layout.addLayout(acoes)
        self.resize(420, 220)

    def salvar(self) -> None:
        try:
            if self.funcionario:
                self.servico.atualizar_funcionario(
                    self.ator_id,
                    self.funcionario.id,
                    nome=self.nome.text(),
                    senha=self.senha.text() or None,
                )
            else:
                self.servico.criar_usuario(
                    self.login.text(),
                    self.nome.text(),
                    self.senha.text(),
                    "funcionario",
                    self.ator_id,
                )
        except (ValueError, PermissionError) as erro:
            QMessageBox.warning(self, "Funcionário", str(erro))
            return
        self.accept()


class PainelFuncionarios(QWidget):
    def __init__(self, servico: AuthService, ator_id: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.servico = servico
        self.ator_id = ator_id
        self.itens: dict[int, FuncionarioResumo] = {}
        layout = QVBoxLayout(self)
        self.tabela = QTableWidget(0, 3)
        self.tabela.setHorizontalHeaderLabels(["Nome", "Usuário", "Situação"])
        self.tabela.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabela.setSortingEnabled(True)
        self.tabela.setAlternatingRowColors(True)
        self.tabela.horizontalHeader().setStretchLastSection(True)
        self.tabela.doubleClicked.connect(self.editar)
        self.tabela.itemSelectionChanged.connect(self.atualizar_botoes)
        layout.addWidget(self.tabela)
        acoes = QHBoxLayout()
        novo = QPushButton("Novo funcionário")
        novo.setProperty("role", "primary")
        novo.clicked.connect(self.novo)
        acoes.addWidget(novo)
        self.editar_botao = QPushButton("Editar / redefinir senha")
        self.editar_botao.clicked.connect(self.editar)
        acoes.addWidget(self.editar_botao)
        self.ativo_botao = QPushButton("Desativar")
        self.ativo_botao.setProperty("role", "danger")
        self.ativo_botao.clicked.connect(self.alternar_ativo)
        acoes.addWidget(self.ativo_botao)
        acoes.addStretch()
        layout.addLayout(acoes)
        self.atualizar()

    def selecionado(self) -> FuncionarioResumo | None:
        item = self.tabela.item(self.tabela.currentRow(), 0)
        return self.itens.get(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def atualizar_botoes(self) -> None:
        funcionario = self.selecionado()
        self.editar_botao.setEnabled(funcionario is not None)
        self.ativo_botao.setEnabled(funcionario is not None)
        if funcionario:
            self.ativo_botao.setText("Reativar" if not funcionario.ativo else "Desativar")

    def atualizar(self) -> None:
        funcionarios = self.servico.listar_funcionarios(self.ator_id)
        self.itens = {item.id: item for item in funcionarios}
        self.tabela.setSortingEnabled(False)
        self.tabela.setRowCount(len(funcionarios))
        for linha, funcionario in enumerate(funcionarios):
            for coluna, valor in enumerate(
                (funcionario.nome, funcionario.login, "Ativo" if funcionario.ativo else "Inativo")
            ):
                celula = QTableWidgetItem(valor)
                if coluna == 0:
                    celula.setData(Qt.ItemDataRole.UserRole, funcionario.id)
                self.tabela.setItem(linha, coluna, celula)
        self.tabela.setSortingEnabled(True)
        self.atualizar_botoes()

    def novo(self) -> None:
        if (
            DialogoFuncionario(self.servico, self.ator_id, parent=self).exec()
            == QDialog.DialogCode.Accepted
        ):
            self.atualizar()

    def editar(self) -> None:
        funcionario = self.selecionado()
        if (
            funcionario
            and DialogoFuncionario(self.servico, self.ator_id, funcionario, self).exec()
            == QDialog.DialogCode.Accepted
        ):
            self.atualizar()

    def alternar_ativo(self) -> None:
        funcionario = self.selecionado()
        if funcionario is None:
            return
        acao = "reativar" if not funcionario.ativo else "desativar"
        if (
            QMessageBox.question(self, "Funcionário", f"Deseja {acao} {funcionario.nome}?")
            != QMessageBox.StandardButton.Yes
        ):
            return
        try:
            self.servico.atualizar_funcionario(
                self.ator_id, funcionario.id, ativo=not funcionario.ativo
            )
        except (ValueError, PermissionError) as erro:
            QMessageBox.warning(self, "Funcionário", str(erro))
            return
        self.atualizar()
