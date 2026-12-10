"""Janela mínima de login da Fase 0."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from loja.services.auth import AuthService, CredenciaisInvalidas
from loja.services.caixa import CaixaService
from loja.services.estoque import EstoqueService
from loja.services.financeiro import FinanceiroService
from loja.services.produtos import ProdutoService
from loja.services.relatorios import RelatorioService
from loja.services.restauracao import RestauracaoService
from loja.services.vendas import VendaService
from loja.ui.produtos import JanelaProdutos


class JanelaLogin(QMainWindow):
    def __init__(
        self,
        auth: AuthService,
        produtos: ProdutoService,
        estoque: EstoqueService,
        caixa: CaixaService,
        vendas: VendaService,
        financeiro: FinanceiroService,
        relatorios: RelatorioService,
        restauracao: RestauracaoService,
        ao_restaurar: Callable[[Path], None],
    ) -> None:
        super().__init__()
        self.auth = auth
        self.produtos = produtos
        self.estoque = estoque
        self.caixa = caixa
        self.vendas = vendas
        self.financeiro = financeiro
        self.relatorios = relatorios
        self.restauracao = restauracao
        self.ao_restaurar = ao_restaurar
        self.janela_produtos: JanelaProdutos | None = None
        self.setWindowTitle("Beauty Makeup — Entrar")
        self.resize(520, 520)
        self.setMinimumSize(440, 460)
        conteudo = QWidget()
        conteudo.setObjectName("loginSurface")
        externo = QVBoxLayout(conteudo)
        externo.setContentsMargins(24, 24, 24, 24)
        externo.addStretch()
        cartao = QFrame()
        cartao.setObjectName("loginCard")
        cartao.setFixedWidth(390)
        layout = QVBoxLayout(cartao)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(11)
        marca = QLabel("Beauty Makeup")
        marca.setProperty("role", "brand")
        layout.addWidget(marca)
        subtitulo = QLabel("Bem-vinda de volta. Entre para cuidar da loja.")
        subtitulo.setProperty("role", "subtle")
        subtitulo.setWordWrap(True)
        layout.addWidget(subtitulo)
        layout.addSpacing(14)
        titulo = QLabel("Acesso à loja")
        titulo.setProperty("role", "sectionTitle")
        layout.addWidget(titulo)
        rotulo_login = QLabel("Usuário")
        rotulo_login.setProperty("role", "field")
        layout.addWidget(rotulo_login)
        self.login = QLineEdit()
        self.login.setPlaceholderText("Usuário")
        self.login.setAccessibleName("Usuário")
        self.login.textChanged.connect(self._limpar_mensagem)
        layout.addWidget(self.login)
        rotulo_senha = QLabel("Senha")
        rotulo_senha.setProperty("role", "field")
        layout.addWidget(rotulo_senha)
        self.senha = QLineEdit()
        self.senha.setPlaceholderText("Senha")
        self.senha.setAccessibleName("Senha")
        self.senha.setEchoMode(QLineEdit.EchoMode.Password)
        self.senha.returnPressed.connect(self.entrar)
        self.senha.textChanged.connect(self._limpar_mensagem)
        layout.addWidget(self.senha)
        mostrar = QCheckBox("Mostrar senha")
        mostrar.toggled.connect(
            lambda visivel: self.senha.setEchoMode(
                QLineEdit.EchoMode.Normal if visivel else QLineEdit.EchoMode.Password
            )
        )
        layout.addWidget(mostrar)
        layout.addSpacing(8)
        botao = QPushButton("Entrar na loja")
        botao.setProperty("role", "primary")
        botao.setCursor(Qt.CursorShape.PointingHandCursor)
        botao.clicked.connect(self.entrar)
        layout.addWidget(botao)
        self.mensagem = QLabel("")
        self.mensagem.setProperty("role", "status")
        self.mensagem.setProperty("tone", "error")
        self.mensagem.setWordWrap(True)
        self.mensagem.hide()
        layout.addWidget(self.mensagem)
        externo.addWidget(cartao, alignment=Qt.AlignmentFlag.AlignHCenter)
        externo.addStretch()
        self.setCentralWidget(conteudo)
        self.login.setFocus()

    def _limpar_mensagem(self) -> None:
        self.mensagem.hide()

    def entrar(self) -> None:
        try:
            usuario_id = self.auth.autenticar(self.login.text(), self.senha.text())
        except CredenciaisInvalidas as erro:
            self.mensagem.setText(str(erro))
            self.mensagem.show()
            self.senha.clear()
            return
        self.janela_produtos = JanelaProdutos(
            self.auth,
            self.produtos,
            self.estoque,
            self.caixa,
            self.vendas,
            self.financeiro,
            self.relatorios,
            self.restauracao,
            self.ao_restaurar,
            usuario_id,
        )
        self.janela_produtos.show()
        self.close()
