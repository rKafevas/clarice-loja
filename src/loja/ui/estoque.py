"""Consulta, compras e movimentações de estoque."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from loja.domain.estoque import ItemEntrada, SaldoProduto
from loja.services.estoque import EstoqueService
from loja.ui.campos import CampoValorReais
from loja.ui.tabela import ItemOrdenavel
from loja.utils.dinheiro import formatar_reais, ler_centavos
from loja.utils.tempo import formatar_data_hora


class DialogoCompra(QDialog):
    def __init__(
        self, servico: EstoqueService, ator_id: int, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.servico = servico
        self.ator_id = ator_id
        self.setWindowTitle("Entrada por compra")
        self.resize(600, 380)
        layout = QVBoxLayout(self)
        cabecalho = QFormLayout()
        linha_fornecedor = QWidget()
        linha = QHBoxLayout(linha_fornecedor)
        linha.setContentsMargins(0, 0, 0, 0)
        self.fornecedor = QComboBox()
        linha.addWidget(self.fornecedor)
        botao_fornecedor = QPushButton("Novo fornecedor")
        botao_fornecedor.clicked.connect(self.novo_fornecedor)
        linha.addWidget(botao_fornecedor)
        cabecalho.addRow("Fornecedor", linha_fornecedor)
        self.documento = QLineEdit()
        self.documento.setMaxLength(80)
        cabecalho.addRow("Documento (opcional)", self.documento)
        layout.addLayout(cabecalho)
        layout.addWidget(QLabel("Itens da compra — SKU cadastrado; custo unitário até R$ 200,00"))
        self.itens = QTableWidget(0, 3)
        self.itens.setAlternatingRowColors(True)
        self.itens.setHorizontalHeaderLabels(["SKU", "Quantidade (un)", "Custo unitário (R$)"])
        self.itens.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.itens.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.itens)
        acoes = QHBoxLayout()
        adicionar = QPushButton("Adicionar item")
        adicionar.clicked.connect(self.adicionar_item)
        acoes.addWidget(adicionar)
        remover = QPushButton("Remover item")
        remover.clicked.connect(self.remover_item)
        acoes.addWidget(remover)
        acoes.addStretch()
        layout.addLayout(acoes)
        botoes = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        botoes.button(QDialogButtonBox.StandardButton.Save).setText("Registrar compra")
        botoes.button(QDialogButtonBox.StandardButton.Save).setProperty("role", "primary")
        botoes.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        botoes.accepted.connect(self.salvar)
        botoes.rejected.connect(self.reject)
        layout.addWidget(botoes)
        self.atualizar_fornecedores(None)
        self.adicionar_item()

    def atualizar_fornecedores(self, selecionar_id: int | None) -> None:
        self.fornecedor.clear()
        for item in self.servico.fornecedores(self.ator_id):
            self.fornecedor.addItem(item.nome, item.id)
        if selecionar_id is not None:
            self.fornecedor.setCurrentIndex(self.fornecedor.findData(selecionar_id))

    def novo_fornecedor(self) -> None:
        nome, confirmou = QInputDialog.getText(self, "Novo fornecedor", "Nome do fornecedor")
        if not confirmou:
            return
        try:
            fornecedor_id = self.servico.criar_fornecedor(self.ator_id, nome)
        except ValueError as erro:
            QMessageBox.warning(self, "Fornecedor", str(erro))
            return
        self.atualizar_fornecedores(fornecedor_id)

    def adicionar_item(self) -> None:
        linha = self.itens.rowCount()
        self.itens.insertRow(linha)
        sku = QLineEdit()
        sku.setPlaceholderText("SKU do produto")
        quantidade = QSpinBox()
        quantidade.setRange(1, 1_000_000)
        custo = CampoValorReais("0,00", 20_000)
        custo.setToolTip("Custo unitário de até R$ 200,00. Exemplo: 12,50.")
        self.itens.setCellWidget(linha, 0, sku)
        self.itens.setCellWidget(linha, 1, quantidade)
        self.itens.setCellWidget(linha, 2, custo)

    def remover_item(self) -> None:
        linha = self.itens.currentRow()
        if linha >= 0:
            self.itens.removeRow(linha)

    def salvar(self) -> None:
        fornecedor_id = self.fornecedor.currentData()
        if fornecedor_id is None:
            QMessageBox.warning(self, "Compra", "Cadastre um fornecedor primeiro.")
            return
        try:
            entradas = []
            for linha in range(self.itens.rowCount()):
                sku = self.itens.cellWidget(linha, 0)
                quantidade = self.itens.cellWidget(linha, 1)
                custo = self.itens.cellWidget(linha, 2)
                assert isinstance(sku, QLineEdit)
                assert isinstance(quantidade, QSpinBox)
                assert isinstance(custo, CampoValorReais)
                custo.normalizar()
                try:
                    entradas.append(
                        ItemEntrada(sku.text(), quantidade.value(), ler_centavos(custo.text()))
                    )
                except ValueError as erro:
                    raise ValueError(f"Item {linha + 1}: {erro}") from erro
            self.servico.comprar(self.ator_id, fornecedor_id, entradas, self.documento.text())
        except ValueError as erro:
            QMessageBox.warning(self, "Compra", str(erro))
            return
        self.accept()


class PainelEstoque(QWidget):
    def __init__(
        self, servico: EstoqueService, ator_id: int, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.servico = servico
        self.ator_id = ator_id
        self.itens: dict[int, SaldoProduto] = {}
        self.pode_editar = servico.pode_gerenciar(ator_id)
        self.fuso = servico.fuso_horario(ator_id)
        layout = QVBoxLayout(self)
        busca = QHBoxLayout()
        self.campo_busca = QLineEdit()
        self.campo_busca.setPlaceholderText("Buscar por nome ou SKU")
        self.campo_busca.returnPressed.connect(self.atualizar)
        busca.addWidget(self.campo_busca)
        botao_buscar = QPushButton("Buscar")
        botao_buscar.clicked.connect(self.atualizar)
        busca.addWidget(botao_buscar)
        self.inativos = QCheckBox("Mostrar inativos")
        self.inativos.toggled.connect(self.atualizar)
        busca.addWidget(self.inativos)
        layout.addLayout(busca)
        self.tabela = QTableWidget(0, 6)
        self.tabela.setHorizontalHeaderLabels(
            ["Produto", "SKU", "Saldo (un)", "Mínimo (un)", "Custo", "Situação"]
        )
        self.tabela.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabela.setSortingEnabled(True)
        self.tabela.setAlternatingRowColors(True)
        self.tabela.itemSelectionChanged.connect(self.atualizar_botoes)
        self.tabela.doubleClicked.connect(self.mostrar_historico)
        self.tabela.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.tabela)
        self.aviso = QLabel("")
        self.aviso.setProperty("role", "subtle")
        layout.addWidget(self.aviso)
        acoes = QHBoxLayout()
        self.compra_botao = QPushButton("Entrada por compra")
        self.compra_botao.setProperty("role", "primary")
        self.compra_botao.clicked.connect(self.nova_compra)
        acoes.addWidget(self.compra_botao)
        self.inicial_botao = QPushButton("Saldo inicial")
        self.inicial_botao.clicked.connect(self.saldo_inicial)
        acoes.addWidget(self.inicial_botao)
        self.ajuste_botao = QPushButton("Ajuste")
        self.ajuste_botao.clicked.connect(self.ajustar)
        acoes.addWidget(self.ajuste_botao)
        self.perda_botao = QPushButton("Perda")
        self.perda_botao.clicked.connect(self.perda)
        acoes.addWidget(self.perda_botao)
        self.historico_botao = QPushButton("Histórico")
        self.historico_botao.clicked.connect(self.mostrar_historico)
        acoes.addWidget(self.historico_botao)
        acoes.addStretch()
        layout.addLayout(acoes)
        for botao in (self.compra_botao, self.inicial_botao, self.ajuste_botao, self.perda_botao):
            botao.setVisible(self.pode_editar)
        self.atualizar()

    def selecionado(self) -> SaldoProduto | None:
        linha = self.tabela.currentRow()
        if linha < 0:
            return None
        item = self.tabela.item(linha, 0)
        return self.itens.get(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def atualizar_botoes(self) -> None:
        selecionado = self.selecionado() is not None
        for botao in (
            self.inicial_botao,
            self.ajuste_botao,
            self.perda_botao,
            self.historico_botao,
        ):
            botao.setEnabled(selecionado)

    def atualizar(self) -> None:
        saldos, truncado = self.servico.listar_saldos(
            self.ator_id, self.campo_busca.text(), self.inativos.isChecked()
        )
        self.itens = {item.id: item for item in saldos}
        self.tabela.setSortingEnabled(False)
        self.tabela.setRowCount(len(saldos))
        for linha, item in enumerate(saldos):
            valores = [
                item.nome,
                item.sku,
                str(item.saldo),
                str(item.minimo),
                formatar_reais(item.custo_centavos),
                "Inativo" if not item.ativo else "Ativo · Repor" if item.saldo < item.minimo else "Ativo",
            ]
            for coluna, valor in enumerate(valores):
                numero = {2: item.saldo, 3: item.minimo, 4: item.custo_centavos}.get(coluna)
                celula = ItemOrdenavel(valor, numero)
                if item.ativo and item.saldo < item.minimo and coluna in (2, 5):
                    celula.setForeground(QColor("#933C4A"))
                    celula.setToolTip("Saldo abaixo do estoque mínimo.")
                if coluna == 0:
                    celula.setData(Qt.ItemDataRole.UserRole, item.id)
                self.tabela.setItem(linha, coluna, celula)
        self.tabela.setSortingEnabled(True)
        self.tabela.resizeColumnsToContents()
        baixos = sum(item.ativo and item.saldo < item.minimo for item in saldos)
        resumo = f"{len(saldos)} produto(s) · {baixos} abaixo do mínimo"
        self.aviso.setText(
            resumo + " · Exibindo os primeiros 200 resultados; refine a busca."
            if truncado else resumo
        )
        self.atualizar_botoes()

    def nova_compra(self) -> None:
        if DialogoCompra(self.servico, self.ator_id, self).exec() == QDialog.DialogCode.Accepted:
            self.atualizar()

    def saldo_inicial(self) -> None:
        produto = self.selecionado()
        if produto is None:
            return
        quantidade, confirmou = QInputDialog.getInt(
            self, "Saldo inicial", f"Quantidade inicial de {produto.nome}", 1, 1, 1_000_000
        )
        if not confirmou:
            return
        try:
            self.servico.registrar_saldo_inicial(self.ator_id, produto.id, quantidade)
        except ValueError as erro:
            QMessageBox.warning(self, "Saldo inicial", str(erro))
            return
        self.atualizar()

    def ajustar(self) -> None:
        produto = self.selecionado()
        if produto is None:
            return
        diferenca, confirmou = QInputDialog.getInt(
            self, "Ajuste", "Diferença em unidades (+ entrada, - saída)", 1, -1_000_000, 1_000_000
        )
        if not confirmou:
            return
        motivo, confirmou = QInputDialog.getText(self, "Ajuste", "Motivo do ajuste")
        if not confirmou:
            return
        try:
            self.servico.ajustar(self.ator_id, produto.id, diferenca, motivo)
        except ValueError as erro:
            QMessageBox.warning(self, "Ajuste", str(erro))
            return
        self.atualizar()

    def perda(self) -> None:
        produto = self.selecionado()
        if produto is None:
            return
        quantidade, confirmou = QInputDialog.getInt(
            self, "Perda", "Quantidade perdida (un)", 1, 1, 1_000_000
        )
        if not confirmou:
            return
        motivo, confirmou = QInputDialog.getText(self, "Perda", "Motivo da perda")
        if not confirmou:
            return
        try:
            self.servico.registrar_perda(self.ator_id, produto.id, quantidade, motivo)
        except ValueError as erro:
            QMessageBox.warning(self, "Perda", str(erro))
            return
        self.atualizar()

    def mostrar_historico(self) -> None:
        produto = self.selecionado()
        if produto is None:
            return
        dialogo = QDialog(self)
        dialogo.setWindowTitle(f"Histórico — {produto.nome}")
        dialogo.resize(750, 420)
        layout = QVBoxLayout(dialogo)
        tabela = QTableWidget(0, 6)
        tabela.setHorizontalHeaderLabels(
            ["Data", "Tipo", "Quantidade", "Motivo", "Usuário", "Referência"]
        )
        tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(tabela)
        mais_antigos = QPushButton("Carregar movimentos anteriores")
        layout.addWidget(mais_antigos)
        ultimo_id: int | None = None

        def carregar() -> None:
            nonlocal ultimo_id
            movimentos, tem_mais = self.servico.historico(self.ator_id, produto.id, ultimo_id)
            for movimento in movimentos:
                linha = tabela.rowCount()
                tabela.insertRow(linha)
                valores = [
                    formatar_data_hora(movimento.data_hora, self.fuso),
                    movimento.tipo,
                    f"{movimento.quantidade:+d}",
                    movimento.motivo,
                    movimento.usuario,
                    movimento.referencia,
                ]
                for coluna, valor in enumerate(valores):
                    tabela.setItem(linha, coluna, QTableWidgetItem(valor))
                ultimo_id = movimento.id
            mais_antigos.setVisible(tem_mais)
            tabela.resizeColumnsToContents()

        mais_antigos.clicked.connect(carregar)
        carregar()
        dialogo.exec()
