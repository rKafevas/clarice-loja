"""Consulta e exportação de relatórios sem bloquear a janela."""

from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from PySide6.QtCharts import QBarCategoryAxis, QBarSeries, QBarSet, QChart, QChartView, QValueAxis
from PySide6.QtCore import (
    QAbstractTableModel,
    QDate,
    QModelIndex,
    QPersistentModelIndex,
    QRegularExpression,
    QSortFilterProxyModel,
    Qt,
    QThreadPool,
)
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from loja.domain.relatorio import PeriodoRelatorio, Relatorio
from loja.services.relatorios import TIPOS, RelatorioService, formatar_percentual
from loja.ui.tarefas import Tarefa
from loja.utils.dinheiro import formatar_reais

INDICE_VAZIO = QModelIndex()


class ModeloRelatorio(QAbstractTableModel):
    def __init__(self) -> None:
        super().__init__()
        self.relatorio: Relatorio | None = None

    def definir(self, relatorio: Relatorio) -> None:
        self.beginResetModel()
        self.relatorio = relatorio
        self.endResetModel()

    def limpar(self) -> None:
        self.beginResetModel()
        self.relatorio = None
        self.endResetModel()

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = INDICE_VAZIO) -> int:
        return 0 if parent.isValid() or self.relatorio is None else len(self.relatorio.linhas)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex = INDICE_VAZIO) -> int:
        return 0 if parent.isValid() or self.relatorio is None else len(self.relatorio.colunas)

    def data(self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or self.relatorio is None:
            return None
        valor = self.relatorio.linhas[index.row()][index.column()]
        tipo = self.relatorio.colunas[index.column()].tipo
        if role == Qt.ItemDataRole.DisplayRole:
            if tipo == "dinheiro" and isinstance(valor, int):
                return formatar_reais(valor)
            if tipo == "percentual":
                return formatar_percentual(valor)
            return str(valor)
        if role == Qt.ItemDataRole.UserRole:
            if tipo == "texto" and index.column() == 0 and self.relatorio.codigo in ("vendas", "fluxo"):
                return datetime.strptime(str(valor), "%d/%m/%Y").date().isoformat()
            return valor
        if role == Qt.ItemDataRole.TextAlignmentRole and tipo != "texto":
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal and self.relatorio:
            return self.relatorio.colunas[section].titulo
        return None


class FiltroRelatorio(QSortFilterProxyModel):
    def lessThan(self, esquerda: QModelIndex | QPersistentModelIndex, direita: QModelIndex | QPersistentModelIndex) -> bool:
        modelo = self.sourceModel()
        if modelo is None:
            return False
        a = modelo.data(esquerda, Qt.ItemDataRole.UserRole)
        b = modelo.data(direita, Qt.ItemDataRole.UserRole)
        if a == "":
            return bool(b != "")
        if b == "":
            return False
        return bool(a < b)


class PainelRelatorios(QWidget):
    def __init__(self, servico: RelatorioService, ator_id: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.servico = servico
        self.ator_id = ator_id
        self.relatorio: Relatorio | None = None
        self.tarefa: Tarefa | None = None
        self.fuso = servico.fuso_horario(ator_id)
        layout = QVBoxLayout(self)
        filtros = QHBoxLayout()
        self.tipo = QComboBox()
        for codigo, titulo in TIPOS.items():
            self.tipo.addItem(titulo, codigo)
        filtros.addWidget(self.tipo)
        hoje = datetime.now(ZoneInfo(self.fuso)).date()
        qhoje = QDate(hoje.year, hoje.month, hoje.day)
        self.inicio = QDateEdit(qhoje.addDays(-30))
        self.fim = QDateEdit(qhoje)
        for campo in (self.inicio, self.fim):
            campo.setDisplayFormat("dd/MM/yyyy")
            campo.setCalendarPopup(True)
        filtros.addWidget(QLabel("De"))
        filtros.addWidget(self.inicio)
        filtros.addWidget(QLabel("Até"))
        filtros.addWidget(self.fim)
        self.gerar_botao = QPushButton("Gerar")
        self.gerar_botao.setProperty("role", "primary")
        self.gerar_botao.clicked.connect(self.gerar)
        filtros.addWidget(self.gerar_botao)
        layout.addLayout(filtros)
        busca = QHBoxLayout()
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar nas linhas do relatório")
        self.buscar.textChanged.connect(self._filtrar)
        busca.addWidget(self.buscar)
        self.exportar_botao = QPushButton("Exportar relatório completo")
        self.exportar_botao.setToolTip("Exporta todas as linhas geradas, inclusive as ocultas pela busca.")
        self.exportar_botao.setEnabled(False)
        self.exportar_botao.clicked.connect(self.exportar)
        busca.addWidget(self.exportar_botao)
        layout.addLayout(busca)
        self.estado = QLabel("Escolha um relatório e clique em Gerar.")
        self.estado.setProperty("role", "subtle")
        self.estado.setWordWrap(True)
        layout.addWidget(self.estado)
        self.modelo = ModeloRelatorio()
        self.filtro = FiltroRelatorio()
        self.filtro.setSourceModel(self.modelo)
        self.filtro.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.filtro.setFilterKeyColumn(-1)
        self.tabela = QTableView()
        self.tabela.setModel(self.filtro)
        self.tabela.setSortingEnabled(True)
        self.tabela.setAlternatingRowColors(True)
        self.tabela.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.tabela, 1)
        self.total = QLabel("")
        self.total.setProperty("role", "total")
        self.total.setWordWrap(True)
        self.total.hide()
        layout.addWidget(self.total)
        self.grafico = QChartView()
        self.grafico.setMinimumHeight(170)
        self.grafico.setVisible(False)
        layout.addWidget(self.grafico)
        self.tipo.currentIndexChanged.connect(lambda _: self._mudar_tipo())
        self.inicio.dateChanged.connect(lambda _: self._invalidar())
        self.fim.dateChanged.connect(lambda _: self._invalidar())
        self._atualizar_periodo()

    def _mudar_tipo(self) -> None:
        self._atualizar_periodo()
        self._invalidar()

    def _invalidar(self) -> None:
        self.relatorio = None
        self.modelo.limpar()
        self.total.hide()
        self.grafico.hide()
        self.exportar_botao.setEnabled(False)
        self.estado.setText("Filtros alterados. Clique em Gerar para atualizar os dados.")

    def _atualizar_periodo(self) -> None:
        usar = self.tipo.currentData() not in ("estoque", "minimo", "reposicao")
        self.inicio.setEnabled(usar)
        self.fim.setEnabled(usar)

    def _filtrar(self, texto: str) -> None:
        self.filtro.setFilterRegularExpression(QRegularExpression(QRegularExpression.escape(texto)))
        if self.relatorio is not None:
            self.estado.setText(
                f"{self.filtro.rowCount()} de {len(self.relatorio.linhas)} linha(s) visíveis "
                f"— {self.relatorio.titulo}. Total e exportação incluem todas as linhas."
            )

    @staticmethod
    def _data(campo: QDateEdit) -> date:
        selecionada = campo.date()
        return date(selecionada.year(), selecionada.month(), selecionada.day())

    def _iniciar(self, executar: Callable[[], object], ao_concluir: Callable[[object], None]) -> None:
        self.gerar_botao.setEnabled(False)
        self.exportar_botao.setEnabled(False)
        self.tipo.setEnabled(False)
        self.inicio.setEnabled(False)
        self.fim.setEnabled(False)
        self.tarefa = Tarefa(executar)
        self.tarefa.sinais.concluida.connect(ao_concluir)
        self.tarefa.sinais.erro.connect(self._erro)
        QThreadPool.globalInstance().start(self.tarefa)

    def _terminar(self) -> None:
        self.gerar_botao.setEnabled(True)
        self.exportar_botao.setEnabled(self.relatorio is not None)
        self.tipo.setEnabled(True)
        self._atualizar_periodo()
        self.tarefa = None

    def _erro(self, mensagem: str) -> None:
        self._terminar()
        self.estado.setText("Falha ao processar o relatório.")
        QMessageBox.warning(self, "Relatórios", mensagem)

    def gerar(self) -> None:
        codigo = str(self.tipo.currentData())
        periodo = None if codigo in ("estoque", "minimo", "reposicao") else PeriodoRelatorio(self._data(self.inicio), self._data(self.fim))
        if periodo:
            try:
                periodo.validar()
            except ValueError as erro:
                QMessageBox.warning(self, "Relatórios", str(erro))
                return
        self._invalidar()
        self.estado.setText("Gerando relatório…")
        self._iniciar(lambda: self.servico.gerar(self.ator_id, codigo, periodo), self._gerado)

    def _gerado(self, resultado: object) -> None:
        assert isinstance(resultado, Relatorio)
        self.relatorio = resultado
        self.modelo.definir(resultado)
        self.tabela.resizeColumnsToContents()
        resumo = "    ".join(
            f"{coluna.titulo}: {formatar_reais(valor) if coluna.tipo == 'dinheiro' and isinstance(valor, int) else formatar_percentual(valor) if coluna.tipo == 'percentual' else valor}"
            for coluna, valor in zip(resultado.colunas, resultado.total or (), strict=False)
            if valor not in ("", "TOTAL")
        )
        self.total.setText(f"Total do relatório completo — {resumo}")
        self.total.show()
        self._filtrar(self.buscar.text())
        self._mostrar_grafico(resultado)
        self._terminar()

    def _mostrar_grafico(self, relatorio: Relatorio) -> None:
        self.grafico.setVisible(bool(relatorio.grafico))
        if not relatorio.grafico:
            return
        pontos = relatorio.grafico[-20:]
        barras = QBarSet("Vendas")
        barras.append([valor for _, valor in pontos])
        serie = QBarSeries()
        serie.append(barras)
        chart = QChart()
        chart.addSeries(serie)
        eixo_x = QBarCategoryAxis()
        eixo_x.append([rotulo for rotulo, _ in pontos])
        chart.addAxis(eixo_x, Qt.AlignmentFlag.AlignBottom)
        serie.attachAxis(eixo_x)
        eixo_y = QValueAxis()
        eixo_y.setRange(0, max(valor for _, valor in pontos) + 1)
        eixo_y.setLabelFormat("%d")
        chart.addAxis(eixo_y, Qt.AlignmentFlag.AlignLeft)
        serie.attachAxis(eixo_y)
        chart.setTitle("Quantidade de vendas por dia (últimos 20 dias com vendas)")
        self.grafico.setChart(chart)

    def exportar(self) -> None:
        if self.relatorio is None:
            return
        relatorio = self.relatorio
        caminho, filtro = QFileDialog.getSaveFileName(
            self, "Exportar relatório", relatorio.codigo,
            "CSV (*.csv);;Excel (*.xlsx);;PDF (*.pdf)",
        )
        if not caminho:
            return
        extensao = {"CSV (*.csv)": ".csv", "Excel (*.xlsx)": ".xlsx", "PDF (*.pdf)": ".pdf"}[filtro]
        destino = Path(caminho)
        if destino.suffix.lower() != extensao:
            destino = destino.with_suffix(extensao)
        self.estado.setText("Exportando…")
        self._iniciar(lambda: self.servico.exportar(self.ator_id, relatorio, destino), lambda _: self._exportado(destino))

    def _exportado(self, destino: Path) -> None:
        self.estado.setText(f"Arquivo salvo em {destino}")
        self._terminar()
