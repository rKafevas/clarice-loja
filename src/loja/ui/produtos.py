"""Lista e formulário de produtos em Qt Widgets."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from loja.domain.produto import DadosProduto, ProdutoResumo
from loja.services.auth import AuthService
from loja.services.caixa import CaixaService
from loja.services.estoque import EstoqueService
from loja.services.financeiro import FinanceiroService
from loja.services.produtos import ProdutoService
from loja.services.relatorios import RelatorioService
from loja.services.restauracao import RestauracaoService
from loja.services.vendas import VendaService
from loja.ui.caixa import PainelCaixa
from loja.ui.campos import CampoValorReais, ValidadorReais
from loja.ui.estoque import PainelEstoque
from loja.ui.financeiro import PainelFinanceiro
from loja.ui.fotos import preparar_foto
from loja.ui.funcionarios import PainelFuncionarios
from loja.ui.pdv import PainelPDV
from loja.ui.relatorios import PainelRelatorios
from loja.ui.restauracao import PainelRestauracao
from loja.ui.tabela import ItemOrdenavel
from loja.ui.tema import definir_tom
from loja.utils.dinheiro import formatar_reais, ler_centavos


class ValidadorValorProduto(ValidadorReais):
    """Permite digitar somente valores entre 0 e 200 reais, com até dois centavos."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(20_000, parent)


def texto_valor_produto(centavos: int) -> str:
    reais, parte_decimal = divmod(centavos, 100)
    return f"{reais},{parte_decimal:02d}"


class DialogoProduto(QDialog):
    def __init__(
        self,
        servico: ProdutoService,
        ator_id: int,
        produto: ProdutoResumo | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.servico = servico
        self.ator_id = ator_id
        self.produto = produto
        self.foto: bytes | None = servico.obter_foto(ator_id, produto.id) if produto else None
        self.miniatura: bytes | None = produto.foto_miniatura if produto else None
        self.foto_modificada = False
        self.setWindowTitle("Editar produto" if produto else "Novo produto")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        formulario = QFormLayout()
        self.nome = QLineEdit(produto.nome if produto else "")
        self.nome.setMaxLength(160)
        formulario.addRow("Nome", self.nome)
        self.sku = QLineEdit(produto.sku if produto else "")
        self.sku.setMaxLength(64)
        formulario.addRow("SKU", self.sku)
        self.codigo_barras = QLineEdit(produto.codigo_barras or "" if produto else "")
        self.codigo_barras.setMaxLength(64)
        formulario.addRow("Código de barras (opcional)", self.codigo_barras)
        linha_categoria = QWidget()
        linha_categoria_layout = QHBoxLayout(linha_categoria)
        linha_categoria_layout.setContentsMargins(0, 0, 0, 0)
        self.categoria = QComboBox()
        linha_categoria_layout.addWidget(self.categoria)
        botao_categoria = QPushButton("Nova categoria")
        botao_categoria.clicked.connect(self.nova_categoria)
        linha_categoria_layout.addWidget(botao_categoria)
        formulario.addRow("Categoria", linha_categoria)
        self.custo = CampoValorReais(
            texto_valor_produto(produto.custo_centavos) if produto else "0,00", 20_000
        )
        self.custo.setValidator(ValidadorValorProduto(self.custo))
        formulario.addRow("Custo (até R$ 200,00)", self.custo)
        self.preco = CampoValorReais(
            texto_valor_produto(produto.preco_centavos) if produto else "0,00", 20_000
        )
        self.preco.setValidator(ValidadorValorProduto(self.preco))
        formulario.addRow("Preço de venda (até R$ 200,00)", self.preco)
        self.lucro_bruto = QLabel()
        self.lucro_bruto.setProperty("role", "status")
        self.lucro_bruto.setToolTip(
            "Preço de venda menos custo por unidade. Estimativa antes da venda, "
            "antes de descontos, taxas e despesas da loja."
        )
        formulario.addRow("Lucro bruto estimado/un.", self.lucro_bruto)
        self.custo.textChanged.connect(self.atualizar_lucro_bruto)
        self.preco.textChanged.connect(self.atualizar_lucro_bruto)
        self.atualizar_lucro_bruto()
        self.minimo = QSpinBox()
        self.minimo.setRange(0, 1_000_000)
        self.minimo.setValue(produto.estoque_minimo if produto else 0)
        formulario.addRow("Estoque mínimo (un)", self.minimo)
        linha_foto = QWidget()
        foto_layout = QHBoxLayout(linha_foto)
        foto_layout.setContentsMargins(0, 0, 0, 0)
        self.previa = QLabel("Sem foto")
        self.previa.setFixedSize(130, 130)
        self.previa.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.previa.setStyleSheet("border: 1px solid #EBCBD7; border-radius: 10px; background: white;")
        foto_layout.addWidget(self.previa)
        foto_acoes = QVBoxLayout()
        escolher = QPushButton("Escolher foto")
        escolher.clicked.connect(self.escolher_foto)
        foto_acoes.addWidget(escolher)
        remover = QPushButton("Remover foto")
        remover.clicked.connect(self.remover_foto)
        foto_acoes.addWidget(remover)
        foto_acoes.addStretch()
        foto_layout.addLayout(foto_acoes)
        formulario.addRow("Foto (opcional)", linha_foto)
        self.atualizar_previa()
        layout.addLayout(formulario)
        botoes = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        botoes.button(QDialogButtonBox.StandardButton.Save).setText("Salvar")
        botoes.button(QDialogButtonBox.StandardButton.Save).setProperty("role", "primary")
        botoes.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        botoes.accepted.connect(self.salvar)
        botoes.rejected.connect(self.reject)
        layout.addWidget(botoes)
        self.atualizar_categorias(produto.categoria_id if produto else None)

    def atualizar_lucro_bruto(self) -> None:
        if not self.custo.hasAcceptableInput() or not self.preco.hasAcceptableInput():
            self.lucro_bruto.setText("Informe custo e preço válidos.")
            definir_tom(self.lucro_bruto, "warning")
            return
        lucro = ler_centavos(self.preco.text()) - ler_centavos(self.custo.text())
        self.lucro_bruto.setText(
            formatar_reais(lucro) + (" — preço abaixo do custo" if lucro < 0 else "")
        )
        definir_tom(self.lucro_bruto, "error" if lucro < 0 else "success")

    def atualizar_previa(self) -> None:
        if not self.foto:
            self.previa.setPixmap(QPixmap())
            self.previa.setText("Sem foto")
            return
        imagem = QPixmap()
        imagem.loadFromData(self.foto)
        self.previa.setPixmap(imagem.scaled(
            124, 124, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))

    def escolher_foto(self) -> None:
        nome, _ = QFileDialog.getOpenFileName(
            self, "Escolher foto do produto", "", "Imagens (*.jpg *.jpeg *.png *.webp)"
        )
        if not nome:
            return
        try:
            self.foto, self.miniatura = preparar_foto(Path(nome))
        except ValueError as erro:
            QMessageBox.warning(self, "Foto", str(erro))
            return
        self.foto_modificada = True
        self.atualizar_previa()

    def remover_foto(self) -> None:
        self.foto = None
        self.miniatura = None
        self.foto_modificada = True
        self.atualizar_previa()

    def atualizar_categorias(self, selecionar_id: int | None) -> None:
        self.categoria.clear()
        self.categoria.addItem("Sem categoria", None)
        for item in self.servico.categorias(self.ator_id):
            self.categoria.addItem(item.nome, item.id)
        indice = self.categoria.findData(selecionar_id)
        self.categoria.setCurrentIndex(max(indice, 0))

    def nova_categoria(self) -> None:
        nome, confirmou = QInputDialog.getText(self, "Nova categoria", "Nome da categoria")
        if not confirmou:
            return
        try:
            categoria_id = self.servico.criar_categoria(self.ator_id, nome)
        except ValueError as erro:
            QMessageBox.warning(self, "Categoria", str(erro))
            return
        self.atualizar_categorias(categoria_id)

    def salvar(self) -> None:
        try:
            self.custo.normalizar()
            self.preco.normalizar()
            dados = DadosProduto(
                nome=self.nome.text(),
                sku=self.sku.text(),
                codigo_barras=self.codigo_barras.text() or None,
                categoria_id=self.categoria.currentData(),
                custo_centavos=ler_centavos(self.custo.text()),
                preco_centavos=ler_centavos(self.preco.text()),
                estoque_minimo=self.minimo.value(),
            )
            opcoes = {"foto": self.foto, "miniatura": self.miniatura} if self.foto_modificada else {}
            self.servico.salvar(
                self.ator_id, dados, self.produto.id if self.produto else None, **opcoes
            )
        except ValueError as erro:
            QMessageBox.warning(self, "Produto", str(erro))
            return
        self.accept()


class JanelaProdutos(QMainWindow):
    def __init__(
        self,
        auth: AuthService,
        servico: ProdutoService,
        estoque: EstoqueService,
        caixa: CaixaService,
        vendas: VendaService,
        financeiro: FinanceiroService,
        relatorios: RelatorioService,
        restauracao: RestauracaoService,
        ao_restaurar: Callable[[Path], None],
        ator_id: int,
    ) -> None:
        super().__init__()
        self.servico = servico
        self.ator_id = ator_id
        self.itens: dict[int, ProdutoResumo] = {}
        self.setWindowTitle("Beauty Makeup — Produtos")
        self.resize(1160, 700)
        self.setMinimumSize(960, 580)
        central = QWidget()
        central.setObjectName("appShell")
        principal = QHBoxLayout(central)
        principal.setContentsMargins(0, 0, 0, 0)
        principal.setSpacing(0)
        barra_lateral = QWidget()
        barra_lateral.setObjectName("sidebar")
        barra_lateral.setFixedWidth(218)
        lateral = QVBoxLayout(barra_lateral)
        lateral.setContentsMargins(16, 24, 16, 20)
        lateral.setSpacing(7)
        marca = QLabel("Beauty Makeup")
        marca.setProperty("role", "brand")
        lateral.addWidget(marca)
        assinatura = QLabel("Sua loja em ordem")
        assinatura.setProperty("role", "subtle")
        lateral.addWidget(assinatura)
        lateral.addSpacing(25)
        menu = QLabel("MENU")
        menu.setProperty("role", "subtle")
        lateral.addWidget(menu)
        self.grupo_navegacao = QButtonGroup(self)
        self.grupo_navegacao.setExclusive(True)
        botao_produtos = QPushButton("Produtos")
        lateral.addWidget(botao_produtos)
        botao_estoque = QPushButton("Estoque")
        lateral.addWidget(botao_estoque)
        botao_caixa = QPushButton("Caixa")
        lateral.addWidget(botao_caixa)
        botao_pdv = QPushButton("PDV / Vendas")
        lateral.addWidget(botao_pdv)
        botao_financeiro = QPushButton("Financeiro")
        botao_financeiro.setVisible(financeiro.pode_consultar(ator_id))
        lateral.addWidget(botao_financeiro)
        botao_relatorios = QPushButton("Relatórios")
        botao_relatorios.setVisible(relatorios.pode_consultar(ator_id))
        lateral.addWidget(botao_relatorios)
        botao_backup = QPushButton("Restaurar backup")
        botao_backup.setVisible(restauracao.pode_restaurar(ator_id))
        lateral.addWidget(botao_backup)
        botao_funcionarios = QPushButton("Funcionários")
        botao_funcionarios.setVisible(auth.pode_gerenciar(ator_id))
        lateral.addWidget(botao_funcionarios)
        for botao in (
            botao_produtos, botao_estoque, botao_caixa, botao_pdv,
            botao_financeiro, botao_relatorios, botao_backup, botao_funcionarios,
        ):
            botao.setProperty("nav", True)
            botao.setCheckable(True)
            botao.setCursor(Qt.CursorShape.PointingHandCursor)
            self.grupo_navegacao.addButton(botao)
        botao_produtos.setChecked(True)
        lateral.addStretch()
        rodape = QLabel("Sistema local • offline")
        rodape.setProperty("role", "subtle")
        lateral.addWidget(rodape)
        principal.addWidget(barra_lateral)
        area = QWidget()
        conteudo_area = QVBoxLayout(area)
        conteudo_area.setContentsMargins(24, 22, 24, 22)
        conteudo_area.setSpacing(14)
        self.titulo_pagina = QLabel("Produtos")
        self.titulo_pagina.setProperty("role", "pageTitle")
        conteudo_area.addWidget(self.titulo_pagina)
        self.descricao_pagina = QLabel("Cadastre e consulte os produtos da loja.")
        self.descricao_pagina.setProperty("role", "subtle")
        conteudo_area.addWidget(self.descricao_pagina)
        cartao = QFrame()
        cartao.setObjectName("workspaceCard")
        layout_cartao = QVBoxLayout(cartao)
        layout_cartao.setContentsMargins(8, 8, 8, 8)
        paginas = QStackedWidget()
        botao_produtos.clicked.connect(lambda: self.abrir_produtos(paginas))
        botao_estoque.clicked.connect(lambda: self.abrir_estoque(paginas))
        botao_caixa.clicked.connect(lambda: self.abrir_caixa(paginas))
        botao_pdv.clicked.connect(lambda: self.abrir_pdv(paginas))
        botao_financeiro.clicked.connect(lambda: self.abrir_financeiro(paginas))
        botao_relatorios.clicked.connect(lambda: self.abrir_relatorios(paginas))
        botao_backup.clicked.connect(lambda: self.abrir_backup(paginas))
        botao_funcionarios.clicked.connect(lambda: self.abrir_funcionarios(paginas))
        pagina_produtos = QWidget()
        conteudo = QVBoxLayout()
        pagina_produtos.setLayout(conteudo)
        busca = QHBoxLayout()
        self.campo_busca = QLineEdit()
        self.campo_busca.setPlaceholderText("Buscar por nome, SKU ou código de barras")
        self.campo_busca.returnPressed.connect(self.atualizar)
        busca.addWidget(self.campo_busca)
        botao_buscar = QPushButton("Buscar")
        botao_buscar.clicked.connect(self.atualizar)
        busca.addWidget(botao_buscar)
        self.inativos = QCheckBox("Mostrar inativos")
        self.inativos.toggled.connect(self.atualizar)
        busca.addWidget(self.inativos)
        conteudo.addLayout(busca)
        explicacao_lucro = QLabel(
            "Lucro bruto estimado/un. = preço − custo cadastrado, mesmo sem vendas. "
            "Antes de descontos, taxas e despesas."
        )
        explicacao_lucro.setProperty("role", "subtle")
        explicacao_lucro.setWordWrap(True)
        conteudo.addWidget(explicacao_lucro)
        self.tabela = QTableWidget(0, 8)
        self.tabela.setHorizontalHeaderLabels(
            ["Nome / foto", "SKU / código", "Categoria", "Custo", "Preço",
             "Lucro bruto\nestimado/un.", "Mínimo", "Situação"]
        )
        self.tabela.setIconSize(QSize(40, 40))
        self.tabela.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabela.setSortingEnabled(True)
        self.tabela.setAlternatingRowColors(True)
        self.tabela.doubleClicked.connect(self.editar)
        self.tabela.itemSelectionChanged.connect(self.atualizar_botoes)
        self.tabela.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        conteudo.addWidget(self.tabela)
        self.aviso = QLabel("")
        self.aviso.setProperty("role", "subtle")
        conteudo.addWidget(self.aviso)
        acoes = QHBoxLayout()
        self.novo_botao = QPushButton("Novo produto")
        self.novo_botao.setProperty("role", "primary")
        self.novo_botao.clicked.connect(self.novo)
        acoes.addWidget(self.novo_botao)
        self.editar_botao = QPushButton("Editar")
        self.editar_botao.clicked.connect(self.editar)
        acoes.addWidget(self.editar_botao)
        self.ativo_botao = QPushButton("Desativar")
        self.ativo_botao.setProperty("role", "danger")
        self.ativo_botao.clicked.connect(self.alternar_ativo)
        acoes.addWidget(self.ativo_botao)
        acoes.addStretch()
        conteudo.addLayout(acoes)
        paginas.addWidget(pagina_produtos)
        self.painel_estoque = PainelEstoque(estoque, ator_id)
        paginas.addWidget(self.painel_estoque)
        self.painel_caixa = PainelCaixa(caixa, ator_id)
        paginas.addWidget(self.painel_caixa)
        self.painel_pdv = PainelPDV(vendas, caixa, ator_id)
        paginas.addWidget(self.painel_pdv)
        self.painel_financeiro: PainelFinanceiro | None = None
        if financeiro.pode_consultar(ator_id):
            self.painel_financeiro = PainelFinanceiro(financeiro, ator_id)
            paginas.addWidget(self.painel_financeiro)
        self.painel_relatorios: PainelRelatorios | None = None
        if relatorios.pode_consultar(ator_id):
            self.painel_relatorios = PainelRelatorios(relatorios, ator_id)
            paginas.addWidget(self.painel_relatorios)
        self.painel_backup: PainelRestauracao | None = None
        if restauracao.pode_restaurar(ator_id):
            self.painel_backup = PainelRestauracao(restauracao, ator_id, ao_restaurar)
            paginas.addWidget(self.painel_backup)
        self.painel_funcionarios: PainelFuncionarios | None = None
        if auth.pode_gerenciar(ator_id):
            self.painel_funcionarios = PainelFuncionarios(auth, ator_id)
            paginas.addWidget(self.painel_funcionarios)
        layout_cartao.addWidget(paginas)
        conteudo_area.addWidget(cartao, 1)
        principal.addWidget(area, 1)
        self.setCentralWidget(central)
        self.pode_editar = self.servico.pode_gerenciar(ator_id)
        self.novo_botao.setVisible(self.pode_editar)
        self.atualizar()

    def abrir_estoque(self, paginas: QStackedWidget) -> None:
        self.painel_estoque.atualizar()
        paginas.setCurrentIndex(1)
        self._cabecalho("Estoque", "Acompanhe saldos, compras e movimentações.")
        self.setWindowTitle("Beauty Makeup — Estoque")

    def abrir_produtos(self, paginas: QStackedWidget) -> None:
        self.atualizar()
        paginas.setCurrentIndex(0)
        self._cabecalho("Produtos", "Cadastre e consulte os produtos da loja.")
        self.setWindowTitle("Beauty Makeup — Produtos")

    def abrir_caixa(self, paginas: QStackedWidget) -> None:
        self.painel_caixa.atualizar()
        paginas.setCurrentIndex(2)
        self._cabecalho("Caixa", "Confira o dinheiro e acompanhe as sessões.")
        self.setWindowTitle("Beauty Makeup — Caixa")

    def abrir_pdv(self, paginas: QStackedWidget) -> None:
        self.painel_pdv.atualizar_estado()
        paginas.setCurrentIndex(3)
        self.painel_pdv.campo_busca.setFocus()
        self._cabecalho("PDV / Vendas", "Busque produtos e finalize vendas com agilidade.")
        self.setWindowTitle("Beauty Makeup — PDV / Vendas")

    def abrir_financeiro(self, paginas: QStackedWidget) -> None:
        if self.painel_financeiro is None:
            return
        self.painel_financeiro.atualizar()
        paginas.setCurrentIndex(4)
        self._cabecalho("Financeiro", "Consulte entradas, saídas e lançamentos.")
        self.setWindowTitle("Beauty Makeup — Financeiro")

    def abrir_relatorios(self, paginas: QStackedWidget) -> None:
        if self.painel_relatorios is None:
            return
        paginas.setCurrentWidget(self.painel_relatorios)
        self._cabecalho("Relatórios", "Veja os números da loja e exporte os resultados.")
        self.setWindowTitle("Beauty Makeup — Relatórios")

    def abrir_backup(self, paginas: QStackedWidget) -> None:
        if self.painel_backup is None:
            return
        self.painel_backup.atualizar()
        paginas.setCurrentWidget(self.painel_backup)
        self._cabecalho("Restaurar backup", "Recupere uma cópia salva dos dados da loja.")
        self.setWindowTitle("Beauty Makeup — Restaurar backup")

    def abrir_funcionarios(self, paginas: QStackedWidget) -> None:
        if self.painel_funcionarios is None:
            return
        self.painel_funcionarios.atualizar()
        paginas.setCurrentWidget(self.painel_funcionarios)
        self._cabecalho("Funcionários", "Cadastre e administre o acesso da equipe.")
        self.setWindowTitle("Beauty Makeup — Funcionários")

    def _cabecalho(self, titulo: str, descricao: str) -> None:
        self.titulo_pagina.setText(titulo)
        self.descricao_pagina.setText(descricao)

    def selecionado(self) -> ProdutoResumo | None:
        linha = self.tabela.currentRow()
        if linha < 0:
            return None
        item = self.tabela.item(linha, 0)
        return self.itens.get(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def atualizar_botoes(self) -> None:
        produto = self.selecionado()
        self.editar_botao.setVisible(self.pode_editar)
        self.ativo_botao.setVisible(self.pode_editar)
        self.editar_botao.setEnabled(produto is not None)
        self.ativo_botao.setEnabled(produto is not None)
        if produto:
            self.ativo_botao.setText("Reativar" if not produto.ativo else "Desativar")

    def atualizar(self) -> None:
        produtos, truncado = self.servico.listar(
            self.ator_id, self.campo_busca.text(), self.inativos.isChecked()
        )
        self.itens = {produto.id: produto for produto in produtos}
        self.tabela.setSortingEnabled(False)
        self.tabela.setRowCount(len(produtos))
        for linha, produto in enumerate(produtos):
            valores = [
                produto.nome,
                produto.sku + (f"\n{produto.codigo_barras}" if produto.codigo_barras else ""),
                produto.categoria,
                formatar_reais(produto.custo_centavos),
                formatar_reais(produto.preco_centavos),
                formatar_reais(produto.lucro_bruto_unitario_centavos),
                str(produto.estoque_minimo),
                "Ativo" if produto.ativo else "Inativo",
            ]
            for coluna, valor in enumerate(valores):
                numero = {
                    3: produto.custo_centavos,
                    4: produto.preco_centavos,
                    5: produto.lucro_bruto_unitario_centavos,
                    6: produto.estoque_minimo,
                }.get(coluna)
                item = ItemOrdenavel(valor, numero)
                if coluna == 1:
                    item.setToolTip(
                        f"SKU: {produto.sku}\nCódigo de barras: {produto.codigo_barras or 'não informado'}"
                    )
                if coluna == 0:
                    item.setData(Qt.ItemDataRole.UserRole, produto.id)
                    if produto.foto_miniatura:
                        imagem = QPixmap()
                        imagem.loadFromData(produto.foto_miniatura)
                        item.setIcon(QIcon(imagem))
                if coluna == 5:
                    item.setToolTip("Preço de venda menos custo cadastrado, por unidade.")
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.tabela.setItem(linha, coluna, item)
            self.tabela.setRowHeight(linha, 62)
        self.tabela.setSortingEnabled(True)
        for coluna, largura in enumerate((125, 90, 85, 85, 120, 60, 75), start=1):
            self.tabela.setColumnWidth(coluna, largura)
        self.aviso.setText(
            "Exibindo os primeiros 200 resultados. Refine a busca."
            if truncado
            else f"{len(produtos)} produto(s)"
        )
        self.atualizar_botoes()

    def novo(self) -> None:
        if (
            DialogoProduto(self.servico, self.ator_id, parent=self).exec()
            == QDialog.DialogCode.Accepted
        ):
            self.atualizar()

    def editar(self) -> None:
        produto = self.selecionado()
        if (
            produto
            and DialogoProduto(self.servico, self.ator_id, produto, self).exec()
            == QDialog.DialogCode.Accepted
        ):
            self.atualizar()

    def alternar_ativo(self) -> None:
        produto = self.selecionado()
        if produto is None:
            return
        acao = "reativar" if not produto.ativo else "desativar"
        resposta = QMessageBox.question(self, "Confirmar", f"Deseja {acao} {produto.nome}?")
        if resposta != QMessageBox.StandardButton.Yes:
            return
        self.servico.definir_ativo(self.ator_id, produto.id, not produto.ativo)
        self.atualizar()
