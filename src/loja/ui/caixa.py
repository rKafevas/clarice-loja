"""Sessão de caixa, conferência e histórico em Qt Widgets."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from loja.domain.caixa import SessaoCaixa
from loja.services.caixa import CaixaService
from loja.ui.campos import pedir_valor_reais
from loja.ui.tabela import ItemOrdenavel
from loja.ui.tema import definir_tom
from loja.utils.dinheiro import formatar_reais
from loja.utils.tempo import formatar_data_hora


class PainelCaixa(QWidget):
    def __init__(self, servico: CaixaService, ator_id: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.servico = servico
        self.ator_id = ator_id
        self.pode_editar = servico.pode_gerenciar(ator_id)
        self.fuso = servico.fuso_horario(ator_id)
        self.itens: dict[int, SessaoCaixa] = {}
        self.ultimo_id: int | None = None
        layout = QVBoxLayout(self)
        self.estado = QLabel("")
        self.estado.setProperty("role", "status")
        layout.addWidget(self.estado)
        self.resumo = QLabel("")
        self.resumo.setProperty("role", "total")
        self.resumo.hide()
        layout.addWidget(self.resumo)
        self.vendas_sessao = QLabel("")
        self.vendas_sessao.setProperty("role", "status")
        self.vendas_sessao.setWordWrap(True)
        layout.addWidget(self.vendas_sessao)
        acoes = QHBoxLayout()
        self.abrir_botao = QPushButton("Abrir caixa")
        self.abrir_botao.setProperty("role", "primary")
        self.abrir_botao.clicked.connect(self.abrir)
        acoes.addWidget(self.abrir_botao)
        self.sangria_botao = QPushButton("Sangria")
        self.sangria_botao.clicked.connect(self.sangria)
        acoes.addWidget(self.sangria_botao)
        self.suprimento_botao = QPushButton("Suprimento")
        self.suprimento_botao.clicked.connect(self.suprimento)
        acoes.addWidget(self.suprimento_botao)
        self.fechar_botao = QPushButton("Fechar caixa")
        self.fechar_botao.setProperty("role", "danger")
        self.fechar_botao.clicked.connect(self.fechar)
        acoes.addWidget(self.fechar_botao)
        acoes.addStretch()
        layout.addLayout(acoes)
        titulo_sessoes = QLabel("Sessões de caixa")
        titulo_sessoes.setProperty("role", "sectionTitle")
        layout.addWidget(titulo_sessoes)
        self.tabela = QTableWidget(0, 7)
        self.tabela.setHorizontalHeaderLabels(
            ["Abertura", "Aberto por", "Inicial", "Esperado", "Contado", "Diferença", "Situação"]
        )
        self.tabela.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabela.setSortingEnabled(True)
        self.tabela.setAlternatingRowColors(True)
        self.tabela.doubleClicked.connect(self.mostrar_movimentos)
        self.tabela.itemSelectionChanged.connect(self.atualizar_botoes)
        self.tabela.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.tabela)
        self.mais_sessoes = QPushButton("Carregar sessões anteriores")
        self.mais_sessoes.clicked.connect(self.carregar_sessoes)
        layout.addWidget(self.mais_sessoes)
        self.movimentos_botao = QPushButton("Ver movimentos da sessão")
        self.movimentos_botao.clicked.connect(self.mostrar_movimentos)
        layout.addWidget(self.movimentos_botao)
        for botao in (
            self.abrir_botao,
            self.sangria_botao,
            self.suprimento_botao,
            self.fechar_botao,
        ):
            botao.setVisible(self.pode_editar)
        self.atualizar()

    def atualizar(self) -> None:
        aberto = self.servico.atual(self.ator_id)
        if aberto:
            data = formatar_data_hora(aberto.aberto_em, self.fuso)
            self.estado.setText(f"Caixa #{aberto.id} aberto em {data} por {aberto.aberto_por}")
            self.resumo.setText(
                f"Inicial: {formatar_reais(aberto.valor_inicial_centavos)}    "
                f"Esperado em dinheiro: {formatar_reais(aberto.esperado_centavos)}"
            )
            self.resumo.show()
            vendas = self.servico.vendas_por_forma(self.ator_id, aberto.id)
            self.vendas_sessao.setText(
                "Vendas líquidas desta sessão — "
                f"Dinheiro: {formatar_reais(vendas.get('dinheiro', 0))}   "
                f"Pix: {formatar_reais(vendas.get('pix', 0))}   "
                f"Débito: {formatar_reais(vendas.get('debito', 0))}   "
                f"Crédito: {formatar_reais(vendas.get('credito', 0))}. "
                "Pix e cartões não alteram o dinheiro esperado."
            )
            self.vendas_sessao.show()
            definir_tom(self.estado, "success")
        else:
            self.estado.setText("Nenhum caixa aberto")
            self.resumo.setText("")
            self.resumo.hide()
            self.vendas_sessao.hide()
            definir_tom(self.estado, "warning")
        self.itens.clear()
        self.ultimo_id = None
        self.tabela.setRowCount(0)
        self.carregar_sessoes()
        self.abrir_botao.setEnabled(aberto is None)
        for botao in (self.sangria_botao, self.suprimento_botao, self.fechar_botao):
            botao.setEnabled(aberto is not None)
        self.atualizar_botoes()

    def carregar_sessoes(self) -> None:
        sessoes, tem_mais = self.servico.sessoes(self.ator_id, self.ultimo_id)
        self.tabela.setSortingEnabled(False)
        for caixa in sessoes:
            linha = self.tabela.rowCount()
            self.tabela.insertRow(linha)
            self.itens[caixa.id] = caixa
            valores = [
                formatar_data_hora(caixa.aberto_em, self.fuso),
                caixa.aberto_por,
                formatar_reais(caixa.valor_inicial_centavos),
                formatar_reais(caixa.esperado_centavos),
                formatar_reais(caixa.contado_centavos)
                if caixa.contado_centavos is not None
                else "",
                formatar_reais(caixa.diferenca_centavos)
                if caixa.diferenca_centavos is not None
                else "",
                "Aberto" if caixa.fechado_em is None else "Fechado",
            ]
            numeros = {
                2: caixa.valor_inicial_centavos,
                3: caixa.esperado_centavos,
                4: caixa.contado_centavos,
                5: caixa.diferenca_centavos,
            }
            for coluna, valor in enumerate(valores):
                celula = ItemOrdenavel(valor, numeros.get(coluna))
                if coluna == 0:
                    celula.setData(Qt.ItemDataRole.UserRole, caixa.id)
                self.tabela.setItem(linha, coluna, celula)
            self.ultimo_id = caixa.id
        self.tabela.setSortingEnabled(True)
        self.tabela.resizeColumnsToContents()
        self.mais_sessoes.setVisible(tem_mais)
        self.atualizar_botoes()

    def selecionado(self) -> SessaoCaixa | None:
        linha = self.tabela.currentRow()
        if linha < 0:
            return None
        item = self.tabela.item(linha, 0)
        return self.itens.get(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def atualizar_botoes(self) -> None:
        self.movimentos_botao.setEnabled(self.selecionado() is not None)

    def pedir_valor(self, titulo: str, rotulo: str, inicial_centavos: int = 0) -> int | None:
        return pedir_valor_reais(self, titulo, rotulo, inicial_centavos)

    def abrir(self) -> None:
        valor = self.pedir_valor("Abrir caixa", "Valor inicial em dinheiro (R$)")
        if valor is None:
            return
        try:
            self.servico.abrir(self.ator_id, valor)
        except ValueError as erro:
            QMessageBox.warning(self, "Abrir caixa", str(erro))
            return
        self.atualizar()

    def sangria(self) -> None:
        self.transferir("sangria")

    def suprimento(self) -> None:
        self.transferir("suprimento")

    def transferir(self, tipo: str) -> None:
        titulo = "Sangria" if tipo == "sangria" else "Suprimento"
        valor = self.pedir_valor(titulo, "Valor em dinheiro (R$)")
        if valor is None:
            return
        motivo, confirmou = QInputDialog.getText(self, titulo, "Motivo")
        if not confirmou:
            return
        try:
            if tipo == "sangria":
                self.servico.sangrar(self.ator_id, valor, motivo)
            else:
                self.servico.suprir(self.ator_id, valor, motivo)
        except ValueError as erro:
            QMessageBox.warning(self, titulo, str(erro))
            return
        self.atualizar()

    def fechar(self) -> None:
        aberto = self.servico.atual(self.ator_id)
        if aberto is None:
            self.atualizar()
            return
        contado = self.pedir_valor(
            "Fechar caixa",
            f"Dinheiro contado (esperado {formatar_reais(aberto.esperado_centavos)})",
            aberto.esperado_centavos,
        )
        if contado is None:
            return
        diferenca = contado - aberto.esperado_centavos
        resposta = QMessageBox.question(
            self,
            "Confirmar fechamento",
            f"Esperado: {formatar_reais(aberto.esperado_centavos)}\n"
            f"Contado: {formatar_reais(contado)}\n"
            f"Diferença: {formatar_reais(diferenca)}\n\nFechar o caixa?",
        )
        if resposta != QMessageBox.StandardButton.Yes:
            return
        try:
            fechado = self.servico.fechar(self.ator_id, contado)
        except ValueError as erro:
            QMessageBox.warning(self, "Fechar caixa", str(erro))
            self.atualizar()
            return
        self.atualizar()
        QMessageBox.information(
            self,
            "Caixa fechado",
            f"Diferença apurada: {formatar_reais(fechado.diferenca_centavos or 0)}",
        )

    def mostrar_movimentos(self) -> None:
        caixa = self.selecionado()
        if caixa is None:
            return
        dialogo = QDialog(self)
        dialogo.setWindowTitle(f"Movimentos do caixa #{caixa.id}")
        dialogo.resize(760, 420)
        layout = QVBoxLayout(dialogo)
        tabela = QTableWidget(0, 5)
        tabela.setHorizontalHeaderLabels(["Data", "Tipo", "Valor", "Motivo", "Usuário"])
        tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(tabela)
        mais_antigos = QPushButton("Carregar movimentos anteriores")
        layout.addWidget(mais_antigos)
        ultimo_id: int | None = None

        def carregar() -> None:
            nonlocal ultimo_id
            movimentos, tem_mais = self.servico.movimentos(self.ator_id, caixa.id, ultimo_id)
            for movimento in movimentos:
                linha = tabela.rowCount()
                tabela.insertRow(linha)
                sinal = "-" if movimento.direcao == "saida" else "+"
                valores = [
                    formatar_data_hora(movimento.data_hora, self.fuso),
                    movimento.tipo.capitalize(),
                    sinal + formatar_reais(movimento.valor_centavos),
                    movimento.descricao,
                    movimento.usuario,
                ]
                for coluna, valor in enumerate(valores):
                    tabela.setItem(linha, coluna, QTableWidgetItem(valor))
                ultimo_id = movimento.id
            mais_antigos.setVisible(tem_mais)
            tabela.resizeColumnsToContents()

        mais_antigos.clicked.connect(carregar)
        carregar()
        dialogo.exec()
