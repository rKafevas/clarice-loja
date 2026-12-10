"""Lançamentos manuais e consulta financeira por período."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from loja.domain.financeiro import FiltroFinanceiro, LancamentoResumo
from loja.services.financeiro import FinanceiroService
from loja.ui.campos import CampoValorReais
from loja.ui.tabela import ItemOrdenavel
from loja.utils.dinheiro import formatar_reais, ler_centavos
from loja.utils.tempo import formatar_data_hora


class DialogoLancamento(QDialog):
    def __init__(
        self, servico: FinanceiroService, ator_id: int, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.servico = servico
        self.ator_id = ator_id
        self.setWindowTitle("Novo lançamento financeiro")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        formulario = QFormLayout()
        self.direcao = QComboBox()
        self.direcao.addItem("Entrada", "entrada")
        self.direcao.addItem("Saída", "saida")
        self.direcao.currentIndexChanged.connect(lambda: self.atualizar_categorias())
        formulario.addRow("Tipo", self.direcao)
        linha_categoria = QWidget()
        linha = QHBoxLayout(linha_categoria)
        linha.setContentsMargins(0, 0, 0, 0)
        self.categoria = QComboBox()
        linha.addWidget(self.categoria)
        nova_categoria = QPushButton("Nova categoria")
        nova_categoria.clicked.connect(self.criar_categoria)
        linha.addWidget(nova_categoria)
        formulario.addRow("Categoria", linha_categoria)
        self.valor = CampoValorReais()
        formulario.addRow("Valor (R$)", self.valor)
        self.forma = QComboBox()
        for codigo, nome in servico.formas_pagamento(ator_id):
            self.forma.addItem(nome, codigo)
        formulario.addRow("Forma", self.forma)
        self.descricao = QLineEdit()
        self.descricao.setMaxLength(250)
        formulario.addRow("Descrição", self.descricao)
        layout.addLayout(formulario)
        botoes = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        botoes.button(QDialogButtonBox.StandardButton.Save).setText("Registrar")
        botoes.button(QDialogButtonBox.StandardButton.Save).setProperty("role", "primary")
        botoes.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        botoes.accepted.connect(self.salvar)
        botoes.rejected.connect(self.reject)
        layout.addWidget(botoes)
        self.atualizar_categorias()

    def atualizar_categorias(self, selecionar_id: int | None = None) -> None:
        direcao = self.direcao.currentData()
        self.categoria.clear()
        for categoria in self.servico.categorias(self.ator_id):
            if categoria.direcao == direcao and (
                categoria.codigo.startswith("manual_")
                or categoria.codigo in ("outras_entradas", "outras_saidas")
            ):
                self.categoria.addItem(categoria.nome, categoria.id)
        if selecionar_id is not None:
            self.categoria.setCurrentIndex(self.categoria.findData(selecionar_id))

    def criar_categoria(self) -> None:
        nome, confirmou = QInputDialog.getText(self, "Nova categoria", "Nome da categoria")
        if not confirmou:
            return
        try:
            categoria_id = self.servico.criar_categoria(
                self.ator_id, nome, self.direcao.currentData()
            )
        except ValueError as erro:
            QMessageBox.warning(self, "Categoria", str(erro))
            return
        self.atualizar_categorias(categoria_id)

    def salvar(self) -> None:
        try:
            self.valor.normalizar()
            categoria_id = self.categoria.currentData()
            if categoria_id is None:
                raise ValueError("Escolha uma categoria.")
            self.servico.registrar(
                self.ator_id,
                self.direcao.currentData(),
                ler_centavos(self.valor.text()),
                self.descricao.text(),
                categoria_id,
                self.forma.currentData(),
            )
        except ValueError as erro:
            QMessageBox.warning(self, "Lançamento", str(erro))
            return
        self.accept()


class PainelFinanceiro(QWidget):
    def __init__(
        self, servico: FinanceiroService, ator_id: int, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.servico = servico
        self.ator_id = ator_id
        self.fuso = servico.fuso_horario(ator_id)
        self.itens: dict[int, LancamentoResumo] = {}
        self.ultimo_id: int | None = None
        layout = QVBoxLayout(self)
        filtros = QHBoxLayout()
        hoje = datetime.now(ZoneInfo(self.fuso)).date()
        data_local = QDate(hoje.year, hoje.month, hoje.day)
        self.inicio = QDateEdit(data_local.addDays(-30))
        self.fim = QDateEdit(data_local)
        for campo in (self.inicio, self.fim):
            campo.setDisplayFormat("dd/MM/yyyy")
            campo.setCalendarPopup(True)
        filtros.addWidget(QLabel("De"))
        filtros.addWidget(self.inicio)
        filtros.addWidget(QLabel("Até"))
        filtros.addWidget(self.fim)
        self.direcao = QComboBox()
        self.direcao.addItem("Todas", None)
        self.direcao.addItem("Entradas", "entrada")
        self.direcao.addItem("Saídas", "saida")
        filtros.addWidget(self.direcao)
        self.categoria = QComboBox()
        filtros.addWidget(self.categoria)
        buscar = QPushButton("Filtrar")
        buscar.clicked.connect(self.atualizar)
        filtros.addWidget(buscar)
        layout.addLayout(filtros)
        self.resumo = QLabel("")
        self.resumo.setProperty("role", "total")
        layout.addWidget(self.resumo)
        self.tabela = QTableWidget(0, 9)
        self.tabela.setHorizontalHeaderLabels(
            [
                "Data",
                "Direção",
                "Tipo",
                "Categoria",
                "Descrição",
                "Forma",
                "Valor",
                "Usuário",
                "Situação",
            ]
        )
        self.tabela.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabela.setSortingEnabled(True)
        self.tabela.setAlternatingRowColors(True)
        self.tabela.itemSelectionChanged.connect(self.atualizar_botoes)
        self.tabela.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.tabela)
        self.mais = QPushButton("Carregar lançamentos anteriores")
        self.mais.clicked.connect(self.carregar)
        layout.addWidget(self.mais)
        acoes = QHBoxLayout()
        novo = QPushButton("Novo lançamento")
        novo.setProperty("role", "primary")
        novo.clicked.connect(self.novo)
        acoes.addWidget(novo)
        self.estornar_botao = QPushButton("Estornar lançamento")
        self.estornar_botao.setProperty("role", "danger")
        self.estornar_botao.clicked.connect(self.estornar)
        acoes.addWidget(self.estornar_botao)
        acoes.addStretch()
        layout.addLayout(acoes)
        self.atualizar_categorias()
        self.atualizar()

    def atualizar_categorias(self) -> None:
        anterior = self.categoria.currentData()
        self.categoria.clear()
        self.categoria.addItem("Todas as categorias", None)
        for item in self.servico.categorias(self.ator_id):
            self.categoria.addItem(item.nome, item.id)
        indice = self.categoria.findData(anterior)
        self.categoria.setCurrentIndex(max(indice, 0))

    @staticmethod
    def _data(campo: QDateEdit) -> date:
        selecionada = campo.date()
        return date(selecionada.year(), selecionada.month(), selecionada.day())

    def filtro(self) -> FiltroFinanceiro:
        return FiltroFinanceiro(
            self._data(self.inicio),
            self._data(self.fim),
            self.direcao.currentData(),
            self.categoria.currentData(),
        )

    def atualizar(self) -> None:
        try:
            filtro = self.filtro()
            resumo = self.servico.resumo(self.ator_id, filtro)
        except ValueError as erro:
            QMessageBox.warning(self, "Financeiro", str(erro))
            return
        self.resumo.setText(
            f"Entradas: {formatar_reais(resumo.entradas_centavos)}    "
            f"Saídas: {formatar_reais(resumo.saidas_centavos)}    "
            f"Saldo: {formatar_reais(resumo.saldo_centavos)}"
        )
        self.itens.clear()
        self.ultimo_id = None
        self.tabela.setRowCount(0)
        self.carregar()

    def carregar(self) -> None:
        lancamentos, tem_mais = self.servico.listar(self.ator_id, self.filtro(), self.ultimo_id)
        self.tabela.setSortingEnabled(False)
        for item in lancamentos:
            linha = self.tabela.rowCount()
            self.tabela.insertRow(linha)
            self.itens[item.id] = item
            situacao = "Estornado" if item.estornado else ""
            valores = [
                formatar_data_hora(item.data_hora, self.fuso),
                "Entrada" if item.direcao == "entrada" else "Saída",
                item.tipo.capitalize(),
                item.categoria,
                item.descricao,
                item.forma,
                formatar_reais(item.valor_centavos),
                item.usuario,
                situacao,
            ]
            data_ordem = int(
                item.data_hora.replace("-", "").replace(":", "").replace("T", "").removesuffix("Z")
            )
            for coluna, valor in enumerate(valores):
                numero = data_ordem if coluna == 0 else item.valor_centavos if coluna == 6 else None
                celula = ItemOrdenavel(valor, numero)
                if coluna == 0:
                    celula.setData(Qt.ItemDataRole.UserRole, item.id)
                self.tabela.setItem(linha, coluna, celula)
            self.ultimo_id = item.id
        self.tabela.setSortingEnabled(True)
        self.tabela.resizeColumnsToContents()
        self.mais.setVisible(tem_mais)
        self.atualizar_botoes()

    def selecionado(self) -> LancamentoResumo | None:
        linha = self.tabela.currentRow()
        if linha < 0:
            return None
        item = self.tabela.item(linha, 0)
        return self.itens.get(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def atualizar_botoes(self) -> None:
        item = self.selecionado()
        self.estornar_botao.setEnabled(
            item is not None and item.tipo == "manual" and not item.estornado
        )

    def novo(self) -> None:
        if (
            DialogoLancamento(self.servico, self.ator_id, self).exec()
            == QDialog.DialogCode.Accepted
        ):
            self.atualizar_categorias()
            self.atualizar()

    def estornar(self) -> None:
        item = self.selecionado()
        if item is None:
            return
        motivo, confirmou = QInputDialog.getText(self, "Estorno", "Motivo do estorno")
        if not confirmou:
            return
        resposta = QMessageBox.question(
            self,
            "Confirmar estorno",
            f"Estornar o lançamento #{item.id} de {formatar_reais(item.valor_centavos)}?\n"
            "Para Pix e cartão, faça a devolução também pelo meio usado.",
        )
        if resposta != QMessageBox.StandardButton.Yes:
            return
        try:
            self.servico.estornar(self.ator_id, item.id, motivo)
        except ValueError as erro:
            QMessageBox.warning(self, "Estorno", str(erro))
            return
        self.atualizar()
