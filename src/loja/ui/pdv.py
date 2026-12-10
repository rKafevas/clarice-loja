"""PDV operável por teclado com carrinho e pagamentos múltiplos."""

from uuid import uuid4

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut, QValidator
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from loja.domain.venda import LinhaCarrinho, Pagamento, ProdutoPDV, VendaResultado, VendaResumo
from loja.services.caixa import CaixaService
from loja.services.vendas import VendaService
from loja.ui.campos import CampoValorReais
from loja.ui.tabela import ItemOrdenavel
from loja.ui.tema import definir_tom
from loja.utils.dinheiro import formatar_reais, ler_centavos
from loja.utils.tempo import formatar_data_hora


class ValidadorNumeroVenda(QValidator):
    def validate(self, texto: str, posicao: int) -> tuple[QValidator.State, str, int]:
        if not texto:
            return QValidator.State.Intermediate, texto, posicao
        if not texto.isascii() or not texto.isdecimal() or int(texto) > 2**63 - 1:
            return QValidator.State.Invalid, texto, posicao
        return QValidator.State.Acceptable, texto, posicao


class DialogoPagamento(QDialog):
    def __init__(
        self,
        servico: VendaService,
        ator_id: int,
        linhas: list[LinhaCarrinho],
        desconto_centavos: int,
        total_centavos: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.servico = servico
        self.ator_id = ator_id
        self.linhas = linhas
        self.desconto_centavos = desconto_centavos
        self.total_centavos = total_centavos
        self.resultado: VendaResultado | None = None
        self.chave_finalizacao = uuid4().hex
        self.finalizando = False
        self.formas = servico.formas_pagamento(ator_id)
        self.setWindowTitle("Finalizar venda")
        self.resize(600, 370)
        layout = QVBoxLayout(self)
        valor_total = QLabel(f"Total a receber: {formatar_reais(total_centavos)}")
        valor_total.setProperty("role", "total")
        layout.addWidget(valor_total)
        layout.addWidget(QLabel("Confirme o recebimento antes de registrar a venda."))
        self.tabela = QTableWidget(0, 3)
        self.tabela.setHorizontalHeaderLabels(["Forma", "Valor aplicado (R$)", "Entregue (R$)"])
        self.tabela.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabela.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.tabela)
        self.resumo_pagamento = QLabel("")
        self.resumo_pagamento.setProperty("role", "status")
        layout.addWidget(self.resumo_pagamento)
        acoes = QHBoxLayout()
        adicionar = QPushButton("Adicionar forma")
        adicionar.clicked.connect(lambda: self.adicionar_linha(0))
        acoes.addWidget(adicionar)
        remover = QPushButton("Remover forma")
        remover.clicked.connect(self.remover_linha)
        acoes.addWidget(remover)
        acoes.addStretch()
        layout.addLayout(acoes)
        botoes = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        botoes.button(QDialogButtonBox.StandardButton.Ok).setText("Confirmar venda")
        botoes.button(QDialogButtonBox.StandardButton.Ok).setProperty("role", "primary")
        self.confirmar_botao = botoes.button(QDialogButtonBox.StandardButton.Ok)
        botoes.button(QDialogButtonBox.StandardButton.Cancel).setText("Voltar")
        botoes.accepted.connect(self.finalizar)
        botoes.rejected.connect(self.reject)
        layout.addWidget(botoes)
        if total_centavos:
            self.adicionar_linha(total_centavos)
        else:
            self.atualizar_resumo()

    def adicionar_linha(self, valor_centavos: int) -> None:
        linha = self.tabela.rowCount()
        self.tabela.insertRow(linha)
        forma = QComboBox()
        for codigo, nome in self.formas:
            forma.addItem(nome, codigo)
        texto = f"{valor_centavos // 100},{valor_centavos % 100:02d}"
        valor = CampoValorReais(texto)
        entregue = CampoValorReais(texto)
        self.tabela.setCellWidget(linha, 0, forma)
        self.tabela.setCellWidget(linha, 1, valor)
        self.tabela.setCellWidget(linha, 2, entregue)
        entregue.setEnabled(forma.currentData() == "dinheiro")
        def mudar_forma() -> None:
            entregue.setEnabled(forma.currentData() == "dinheiro")
            self.atualizar_resumo()
        forma.currentIndexChanged.connect(mudar_forma)
        valor.textChanged.connect(self.atualizar_resumo)
        entregue.textChanged.connect(self.atualizar_resumo)
        self.atualizar_resumo()

    def remover_linha(self) -> None:
        linha = self.tabela.currentRow()
        if linha >= 0:
            self.tabela.removeRow(linha)
            self.atualizar_resumo()

    def atualizar_resumo(self) -> None:
        aplicado_total = 0
        troco = 0
        valido = True
        for linha in range(self.tabela.rowCount()):
            forma = self.tabela.cellWidget(linha, 0)
            valor = self.tabela.cellWidget(linha, 1)
            entregue = self.tabela.cellWidget(linha, 2)
            assert isinstance(forma, QComboBox)
            assert isinstance(valor, QLineEdit)
            assert isinstance(entregue, QLineEdit)
            try:
                aplicado = ler_centavos(valor.text())
                recebido = (
                    ler_centavos(entregue.text()) if forma.currentData() == "dinheiro" else aplicado
                )
                if aplicado <= 0 or recebido < aplicado:
                    valido = False
                aplicado_total += aplicado
                if forma.currentData() == "dinheiro":
                    troco += max(recebido - aplicado, 0)
            except ValueError:
                valido = False
        falta = self.total_centavos - aplicado_total
        if not valido:
            self.resumo_pagamento.setText("Revise os valores e o dinheiro entregue.")
            definir_tom(self.resumo_pagamento, "error")
        elif falta < 0:
            self.resumo_pagamento.setText(
                f"Aplicado acima do total em {formatar_reais(-falta)}."
            )
            definir_tom(self.resumo_pagamento, "error")
        else:
            self.resumo_pagamento.setText(
                f"Falta distribuir: {formatar_reais(falta)}    Troco previsto: {formatar_reais(troco)}"
            )
            definir_tom(self.resumo_pagamento, "success" if falta == 0 else "warning")
        self.confirmar_botao.setEnabled(valido and falta == 0 and not self.finalizando)

    def finalizar(self) -> None:
        if self.finalizando or self.resultado is not None or not self.confirmar_botao.isEnabled():
            return
        self.finalizando = True
        self.confirmar_botao.setEnabled(False)
        try:
            pagamentos = []
            for linha in range(self.tabela.rowCount()):
                forma = self.tabela.cellWidget(linha, 0)
                valor = self.tabela.cellWidget(linha, 1)
                entregue = self.tabela.cellWidget(linha, 2)
                assert isinstance(forma, QComboBox)
                assert isinstance(valor, QLineEdit)
                assert isinstance(entregue, QLineEdit)
                aplicado = ler_centavos(valor.text())
                recebido = (
                    ler_centavos(entregue.text()) if forma.currentData() == "dinheiro" else aplicado
                )
                pagamentos.append(Pagamento(forma.currentData(), aplicado, recebido))
            self.resultado = self.servico.finalizar(
                self.ator_id, self.linhas, self.desconto_centavos, pagamentos,
                chave_finalizacao=self.chave_finalizacao,
            )
        except ValueError as erro:
            QMessageBox.warning(self, "Venda", str(erro))
            self.finalizando = False
            self.atualizar_resumo()
            return
        self.accept()


class DialogoVendas(QDialog):
    def __init__(
        self, servico: VendaService, ator_id: int, fuso: str, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.servico = servico
        self.ator_id = ator_id
        self.fuso = fuso
        self.itens: dict[int, VendaResumo] = {}
        self.ultimo_id: int | None = None
        self.setWindowTitle("Vendas registradas")
        self.resize(720, 420)
        layout = QVBoxLayout(self)
        busca = QHBoxLayout()
        self.numero = QLineEdit()
        self.numero.setPlaceholderText("Número da venda")
        self.numero.setMaxLength(19)
        self.numero.setValidator(ValidadorNumeroVenda(self.numero))
        self.numero.returnPressed.connect(self.buscar)
        busca.addWidget(self.numero)
        botao_buscar = QPushButton("Buscar")
        botao_buscar.clicked.connect(self.buscar)
        busca.addWidget(botao_buscar)
        layout.addLayout(busca)
        self.tabela = QTableWidget(0, 5)
        self.tabela.setHorizontalHeaderLabels(["Número", "Data", "Total", "Situação", "Atendente"])
        self.tabela.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabela.setSortingEnabled(True)
        layout.addWidget(self.tabela)
        self.mais = QPushButton("Carregar vendas anteriores")
        self.mais.clicked.connect(self.carregar)
        layout.addWidget(self.mais)
        self.estornar_botao = QPushButton("Estornar venda selecionada")
        self.estornar_botao.clicked.connect(self.estornar)
        self.estornar_botao.setVisible(servico.pode_estornar(ator_id))
        layout.addWidget(self.estornar_botao)
        self.tabela.itemSelectionChanged.connect(self.atualizar_botoes)
        self.carregar()

    def carregar(self) -> None:
        vendas, tem_mais = self.servico.recentes(self.ator_id, self.ultimo_id)
        self.tabela.setSortingEnabled(False)
        for venda in vendas:
            self.adicionar_venda(venda)
            self.ultimo_id = venda.id
        self.tabela.setSortingEnabled(True)
        self.mais.setVisible(tem_mais)
        self.tabela.resizeColumnsToContents()
        self.atualizar_botoes()

    def adicionar_venda(self, venda: VendaResumo) -> None:
        linha = self.tabela.rowCount()
        self.tabela.insertRow(linha)
        self.itens[venda.id] = venda
        valores = [
            str(venda.id),
            formatar_data_hora(venda.data_hora, self.fuso),
            formatar_reais(venda.total_centavos),
            "Estornada" if venda.status == "estornada" else "Finalizada",
            venda.usuario,
        ]
        data_ordem = int(
            venda.data_hora.replace("-", "").replace(":", "").replace("T", "").removesuffix("Z")
        )
        numeros = {0: venda.id, 1: data_ordem, 2: venda.total_centavos}
        for coluna, valor in enumerate(valores):
            celula = ItemOrdenavel(valor, numeros.get(coluna))
            if coluna == 0:
                celula.setData(Qt.ItemDataRole.UserRole, venda.id)
            self.tabela.setItem(linha, coluna, celula)

    def buscar(self) -> None:
        texto = self.numero.text().strip()
        if texto and (not texto.isascii() or not texto.isdecimal() or not 1 <= int(texto) <= 2**63 - 1):
            QMessageBox.warning(self, "Busca", "Informe um número de venda válido.")
            return
        self.itens.clear()
        self.ultimo_id = None
        self.tabela.setRowCount(0)
        if not texto:
            self.carregar()
            return
        venda = self.servico.consultar(self.ator_id, int(texto))
        self.mais.setVisible(False)
        if venda is None:
            QMessageBox.information(self, "Busca", "Venda não encontrada.")
            return
        self.tabela.setSortingEnabled(False)
        self.adicionar_venda(venda)
        self.tabela.setSortingEnabled(True)
        self.tabela.resizeColumnsToContents()
        self.atualizar_botoes()

    def selecionada(self) -> VendaResumo | None:
        linha = self.tabela.currentRow()
        if linha < 0:
            return None
        item = self.tabela.item(linha, 0)
        return self.itens.get(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def atualizar_botoes(self) -> None:
        venda = self.selecionada()
        self.estornar_botao.setEnabled(venda is not None and venda.status == "finalizada")

    def estornar(self) -> None:
        venda = self.selecionada()
        if venda is None:
            return
        motivo, confirmou = QInputDialog.getText(self, "Estorno", "Motivo do estorno")
        if not confirmou:
            return
        resposta = QMessageBox.question(
            self,
            "Confirmar estorno",
            f"Estornar a venda #{venda.id} no valor de {formatar_reais(venda.total_centavos)}?\n"
            "Para Pix e cartão, faça a devolução também pelo meio de pagamento usado.",
        )
        if resposta != QMessageBox.StandardButton.Yes:
            return
        try:
            self.servico.estornar(self.ator_id, venda.id, motivo)
        except ValueError as erro:
            QMessageBox.warning(self, "Estorno", str(erro))
            return
        self.itens.clear()
        self.ultimo_id = None
        self.tabela.setRowCount(0)
        self.buscar()


class PainelPDV(QWidget):
    def __init__(
        self,
        vendas: VendaService,
        caixa: CaixaService,
        ator_id: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.vendas = vendas
        self.caixa = caixa
        self.ator_id = ator_id
        self.fuso = caixa.fuso_horario(ator_id)
        self.produtos_carrinho: dict[int, ProdutoPDV] = {}
        self.quantidades: dict[int, int] = {}
        self.resultados: dict[int, ProdutoPDV] = {}
        self.tem_permissao_desconto = vendas.pode_desconto(ator_id)
        self.caixa_aberto = False
        layout = QVBoxLayout(self)
        self.estado_caixa = QLabel("")
        self.estado_caixa.setProperty("role", "status")
        layout.addWidget(self.estado_caixa)
        titulo_busca = QLabel("Buscar produto")
        titulo_busca.setProperty("role", "sectionTitle")
        layout.addWidget(titulo_busca)
        self.campo_busca = QLineEdit()
        self.campo_busca.setPlaceholderText("Nome, SKU ou código de barras — Enter para buscar")
        self.campo_busca.returnPressed.connect(self.buscar)
        layout.addWidget(self.campo_busca)
        self.aviso_busca = QLabel("Digite um produto e pressione Enter. F2 volta para a busca.")
        self.aviso_busca.setProperty("role", "subtle")
        layout.addWidget(self.aviso_busca)
        self.divisor_tabelas = QSplitter(Qt.Orientation.Vertical)
        self.divisor_tabelas.setChildrenCollapsible(False)
        self.divisor_tabelas.setHandleWidth(8)
        painel_busca = QWidget()
        layout_busca = QVBoxLayout(painel_busca)
        layout_busca.setContentsMargins(0, 0, 0, 0)
        layout_busca.setSpacing(5)
        self.tabela_busca = QTableWidget(0, 4)
        self.tabela_busca.setHorizontalHeaderLabels(["Produto", "SKU", "Código de barras", "Preço"])
        self.tabela_busca.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabela_busca.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabela_busca.setAlternatingRowColors(True)
        self.tabela_busca.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tabela_busca.itemActivated.connect(self.adicionar_selecionado)
        self.tabela_busca.doubleClicked.connect(self.adicionar_selecionado)
        self.tabela_busca.setMinimumHeight(80)
        layout_busca.addWidget(self.tabela_busca)
        self.divisor_tabelas.addWidget(painel_busca)
        painel_carrinho = QWidget()
        layout_carrinho = QVBoxLayout(painel_carrinho)
        layout_carrinho.setContentsMargins(0, 0, 0, 0)
        layout_carrinho.setSpacing(5)
        titulo_carrinho = QLabel("Carrinho")
        titulo_carrinho.setProperty("role", "sectionTitle")
        layout_carrinho.addWidget(titulo_carrinho)
        self.tabela_carrinho = QTableWidget(0, 4)
        self.tabela_carrinho.setHorizontalHeaderLabels(
            ["Produto", "Quantidade", "Preço", "Subtotal"]
        )
        self.tabela_carrinho.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabela_carrinho.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabela_carrinho.setAlternatingRowColors(True)
        self.tabela_carrinho.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tabela_carrinho.setMinimumHeight(180)
        layout_carrinho.addWidget(self.tabela_carrinho)
        self.divisor_tabelas.addWidget(painel_carrinho)
        self.divisor_tabelas.setStretchFactor(0, 0)
        self.divisor_tabelas.setStretchFactor(1, 1)
        self.divisor_tabelas.setSizes([120, 360])
        layout.addWidget(self.divisor_tabelas, 1)
        self.desconto = CampoValorReais()
        self.desconto.setPlaceholderText("Desconto em R$")
        self.desconto.setVisible(self.tem_permissao_desconto)
        self.desconto.textChanged.connect(self.atualizar_total)
        if self.tem_permissao_desconto:
            layout.addWidget(QLabel("Desconto (R$)"))
        layout.addWidget(self.desconto)
        self.total = QLabel("")
        self.total.setProperty("role", "total")
        layout.addWidget(self.total)
        acoes = QHBoxLayout()
        remover = QPushButton("Remover item")
        remover.clicked.connect(self.remover_item)
        acoes.addWidget(remover)
        cancelar = QPushButton("Limpar carrinho (Esc)")
        cancelar.clicked.connect(self.limpar)
        acoes.addWidget(cancelar)
        historico = QPushButton("Vendas registradas")
        historico.clicked.connect(self.mostrar_vendas)
        acoes.addWidget(historico)
        self.finalizar_botao = QPushButton("Finalizar (F4)")
        self.finalizar_botao.setProperty("role", "primary")
        self.finalizar_botao.clicked.connect(self.finalizar)
        acoes.addWidget(self.finalizar_botao)
        layout.addLayout(acoes)
        for atalho, acao in (
            ("F2", self.campo_busca.setFocus),
            ("F4", self.finalizar),
            ("Esc", self.limpar),
        ):
            acesso = QShortcut(QKeySequence(atalho), self)
            acesso.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            acesso.activated.connect(acao)
        self.atualizar_estado()
        self.atualizar_total()

    def atualizar_estado(self) -> None:
        aberto = self.caixa.atual(self.ator_id)
        self.caixa_aberto = aberto is not None
        self.estado_caixa.setText(
            f"Caixa #{aberto.id} aberto" if aberto else "Abra o caixa antes de finalizar uma venda."
        )
        definir_tom(self.estado_caixa, "success" if aberto else "warning")
        self.finalizar_botao.setEnabled(self.caixa_aberto and bool(self.produtos_carrinho))

    def buscar(self) -> None:
        busca = self.campo_busca.text().strip()
        encontrados = self.vendas.buscar_produtos(self.ator_id, busca)
        self.resultados = {item.id: item for item in encontrados}
        self.tabela_busca.setRowCount(len(encontrados))
        for linha, produto in enumerate(encontrados):
            valores = [
                produto.nome,
                produto.sku,
                produto.codigo_barras or "",
                formatar_reais(produto.preco_centavos),
            ]
            for coluna, valor in enumerate(valores):
                celula = QTableWidgetItem(valor)
                if coluna == 0:
                    celula.setData(Qt.ItemDataRole.UserRole, produto.id)
                self.tabela_busca.setItem(linha, coluna, celula)
        self.tabela_busca.resizeColumnsToContents()
        exato = next(
            (
                item
                for item in encontrados
                if busca.upper() == item.sku or busca == item.codigo_barras
            ),
            None,
        )
        if exato:
            self.adicionar_produto(exato)
        elif len(encontrados) == 1:
            self.adicionar_produto(encontrados[0])
        elif encontrados:
            self.aviso_busca.setText(f"{len(encontrados)} produtos encontrados. Selecione um e pressione Enter.")
            self.tabela_busca.setFocus()
            self.tabela_busca.selectRow(0)
        else:
            self.aviso_busca.setText("Nenhum produto encontrado. Confira o nome ou SKU.")

    def adicionar_selecionado(self) -> None:
        linha = self.tabela_busca.currentRow()
        item = self.tabela_busca.item(linha, 0) if linha >= 0 else None
        if item:
            produto = self.resultados.get(item.data(Qt.ItemDataRole.UserRole))
            if produto:
                self.adicionar_produto(produto)

    def adicionar_produto(self, produto: ProdutoPDV) -> None:
        self.produtos_carrinho[produto.id] = produto
        self.quantidades[produto.id] = self.quantidades.get(produto.id, 0) + 1
        self.atualizar_carrinho()
        linha = list(self.produtos_carrinho).index(produto.id)
        self.tabela_carrinho.selectRow(linha)
        selecionado = self.tabela_carrinho.item(linha, 0)
        if selecionado is not None:
            self.tabela_carrinho.scrollToItem(selecionado)
        self.aviso_busca.setText(f"{produto.nome} adicionado ao carrinho.")
        self.campo_busca.clear()
        self.campo_busca.setFocus()

    def atualizar_carrinho(self) -> None:
        self.tabela_carrinho.setRowCount(len(self.produtos_carrinho))
        for linha, produto in enumerate(self.produtos_carrinho.values()):
            nome = QTableWidgetItem(produto.nome)
            nome.setData(Qt.ItemDataRole.UserRole, produto.id)
            self.tabela_carrinho.setItem(linha, 0, nome)
            quantidade = QSpinBox()
            quantidade.setRange(1, 1_000_000)
            quantidade.setValue(self.quantidades[produto.id])
            quantidade.valueChanged.connect(
                lambda valor, produto_id=produto.id: self.mudar_quantidade(produto_id, valor)
            )
            self.tabela_carrinho.setCellWidget(linha, 1, quantidade)
            self.tabela_carrinho.setItem(
                linha, 2, QTableWidgetItem(formatar_reais(produto.preco_centavos))
            )
            self.tabela_carrinho.setItem(
                linha,
                3,
                QTableWidgetItem(
                    formatar_reais(produto.preco_centavos * self.quantidades[produto.id])
                ),
            )
        self.tabela_carrinho.resizeColumnsToContents()
        self.finalizar_botao.setEnabled(self.caixa_aberto and bool(self.produtos_carrinho))
        self.atualizar_total()

    def mudar_quantidade(self, produto_id: int, quantidade: int) -> None:
        self.quantidades[produto_id] = quantidade
        for linha in range(self.tabela_carrinho.rowCount()):
            item = self.tabela_carrinho.item(linha, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == produto_id:
                subtotal = self.produtos_carrinho[produto_id].preco_centavos * quantidade
                subtotal_celula = self.tabela_carrinho.item(linha, 3)
                if subtotal_celula:
                    subtotal_celula.setText(formatar_reais(subtotal))
                break
        self.atualizar_total()

    def atualizar_total(self) -> None:
        subtotal = sum(
            item.preco_centavos * self.quantidades[item.id]
            for item in self.produtos_carrinho.values()
        )
        try:
            desconto = ler_centavos(self.desconto.text()) if self.tem_permissao_desconto else 0
            if desconto > subtotal:
                raise ValueError("Desconto maior que o subtotal.")
        except ValueError:
            self.total.setText(f"Subtotal: {formatar_reais(subtotal)}    Desconto inválido")
            definir_tom(self.total, "error")
            self.finalizar_botao.setEnabled(False)
            return
        self.total.setText(
            f"Subtotal: {formatar_reais(subtotal)}    Total: {formatar_reais(subtotal - desconto)}"
        )
        definir_tom(self.total, "normal")
        self.finalizar_botao.setEnabled(self.caixa_aberto and bool(self.produtos_carrinho))

    def remover_item(self) -> None:
        linha = self.tabela_carrinho.currentRow()
        item = self.tabela_carrinho.item(linha, 0) if linha >= 0 else None
        if item:
            produto_id = item.data(Qt.ItemDataRole.UserRole)
            self.produtos_carrinho.pop(produto_id, None)
            self.quantidades.pop(produto_id, None)
            self.atualizar_carrinho()

    def limpar(self) -> None:
        if not self.produtos_carrinho:
            return
        resposta = QMessageBox.question(
            self, "Limpar carrinho", "Remover todos os itens do carrinho?"
        )
        if resposta != QMessageBox.StandardButton.Yes:
            return
        self.produtos_carrinho.clear()
        self.quantidades.clear()
        self.desconto.setText("0,00")
        self.atualizar_carrinho()
        self.campo_busca.setFocus()

    def finalizar(self) -> None:
        if not self.produtos_carrinho:
            QMessageBox.warning(self, "Venda", "Adicione produtos ao carrinho.")
            return
        subtotal = sum(
            item.preco_centavos * self.quantidades[item.id]
            for item in self.produtos_carrinho.values()
        )
        try:
            self.desconto.normalizar()
            desconto = ler_centavos(self.desconto.text()) if self.tem_permissao_desconto else 0
            if desconto > subtotal:
                raise ValueError("Desconto maior que o subtotal.")
        except ValueError as erro:
            QMessageBox.warning(self, "Venda", str(erro))
            return
        linhas = [
            LinhaCarrinho(item.id, self.quantidades[item.id], item.preco_centavos)
            for item in self.produtos_carrinho.values()
        ]
        dialogo = DialogoPagamento(
            self.vendas, self.ator_id, linhas, desconto, subtotal - desconto, self
        )
        if dialogo.exec() != QDialog.DialogCode.Accepted or dialogo.resultado is None:
            return
        resultado = dialogo.resultado
        self.produtos_carrinho.clear()
        self.quantidades.clear()
        self.desconto.setText("0,00")
        self.atualizar_carrinho()
        self.atualizar_estado()
        QMessageBox.information(
            self,
            "Venda finalizada",
            f"Venda #{resultado.id} registrada.\nTroco: {formatar_reais(resultado.troco_centavos)}",
        )
        self.campo_busca.setFocus()

    def mostrar_vendas(self) -> None:
        DialogoVendas(self.vendas, self.ator_id, self.fuso, self).exec()
        self.atualizar_estado()
