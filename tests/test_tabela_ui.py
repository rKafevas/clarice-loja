"""Ordenação das tabelas em Qt com texto e valores numéricos."""

import pytest


def test_tabela_ordena_texto_e_dinheiro_sem_recursao(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QTableWidget

    from loja.ui.tabela import ItemOrdenavel

    app = QApplication.instance() or QApplication([])
    tabela = QTableWidget(3, 2)
    for linha, (nome, valor) in enumerate((('Batom', 100), ('Sombra', 300), ('Base', 20))):
        tabela.setItem(linha, 0, ItemOrdenavel(nome))
        tabela.setItem(linha, 1, ItemOrdenavel(str(valor), valor))
    tabela.setSortingEnabled(True)
    tabela.sortItems(0, Qt.SortOrder.AscendingOrder)
    assert [tabela.item(linha, 0).text() for linha in range(3)] == ['Base', 'Batom', 'Sombra']
    tabela.sortItems(1, Qt.SortOrder.AscendingOrder)
    assert [tabela.item(linha, 1).text() for linha in range(3)] == ['20', '100', '300']
    tabela.close()
    assert app is not None
