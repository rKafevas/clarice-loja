"""Verificações dos campos e dos avisos introduzidos na auditoria de UX."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtGui import QValidator
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QLineEdit

from loja.domain.estoque import ItemEntrada, SaldoProduto
from loja.ui.campos import CampoValorReais
from loja.ui.estoque import PainelEstoque
from loja.ui.funcionarios import DialogoFuncionario
from loja.ui.pdv import DialogoPagamento, ValidadorNumeroVenda
from loja.ui.restauracao import PainelRestauracao


def test_valor_reais_restringe_digitos_e_normaliza_centavos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    campo = CampoValorReais()
    campo.show()
    campo.setFocus()
    app.processEvents()
    campo.selectAll()
    QTest.keyClicks(campo, "12,5")
    assert campo.text() == "12,5"
    campo.clearFocus()
    app.processEvents()
    assert campo.text() == "12,50"
    campo.selectAll()
    QTest.keyClicks(campo, "abc")
    assert "abc" not in campo.text()
    campo.close()
    assert app is not None


def test_compra_respeita_limite_do_cadastro_de_produtos() -> None:
    ItemEntrada("BAT-1", 1, 20_000).validar()
    with pytest.raises(ValueError, match=r"R\$ 200,00"):
        ItemEntrada("BAT-1", 1, 20_001).validar()


def test_estoque_indica_produto_abaixo_do_minimo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    produto = SaldoProduto(1, "Batom", "BAT-1", 7, 9, 1000, True)
    servico = SimpleNamespace(
        pode_gerenciar=lambda _ator: True,
        fuso_horario=lambda _ator: "America/Sao_Paulo",
        listar_saldos=lambda *_args: ([produto], False),
    )
    painel = PainelEstoque(servico, 1)
    assert painel.tabela.item(0, 5).text() == "Ativo · Repor"
    assert "1 abaixo do mínimo" in painel.aviso.text()
    painel.close()
    assert app is not None


def test_numero_de_venda_bloqueia_texto_e_erro_de_limite() -> None:
    validador = ValidadorNumeroVenda()
    for texto in ("1", str(2**63 - 1)):
        assert validador.validate(texto, len(texto))[0] == QValidator.State.Acceptable
    for texto in ("abc", "12a", str(2**63), "9999999999999999999"):
        assert validador.validate(texto, len(texto))[0] == QValidator.State.Invalid


def test_pagamento_mostra_falta_e_troco_antes_de_confirmar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    servico = SimpleNamespace(formas_pagamento=lambda _ator: [("dinheiro", "Dinheiro")])
    dialogo = DialogoPagamento(servico, 1, [], 0, 2500)
    assert "Falta distribuir: R$ 0,00" in dialogo.resumo_pagamento.text()
    assert dialogo.confirmar_botao.isEnabled()
    entregue = dialogo.tabela.cellWidget(0, 2)
    assert isinstance(entregue, CampoValorReais)
    entregue.setText("30")
    assert "Troco previsto: R$ 5,00" in dialogo.resumo_pagamento.text()
    valor = dialogo.tabela.cellWidget(0, 1)
    assert isinstance(valor, CampoValorReais)
    valor.setText("20")
    assert not dialogo.confirmar_botao.isEnabled()
    dialogo.close()
    assert app is not None


def test_backup_atualizado_limpa_selecao_e_mostra_data(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    caminho = tmp_path / "fechamento_20261126T134037843132Z.db"
    caminho.write_bytes(b"backup de teste")
    servico = SimpleNamespace(listar=lambda _ator: [caminho])
    painel = PainelRestauracao(servico, 1, lambda _origem: None)
    assert "26/11/2026 13:40:37 UTC" in painel.lista.item(0).text()
    painel.lista.setCurrentRow(0)
    assert painel.restaurar_botao.isEnabled()
    painel.atualizar()
    assert painel.origem is None
    assert not painel.restaurar_botao.isEnabled()
    painel.close()
    assert app is not None


def test_senha_de_funcionario_pode_ser_conferida(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    dialogo = DialogoFuncionario(SimpleNamespace(), 1)
    mostrar = dialogo.findChild(QCheckBox)
    assert mostrar is not None
    assert dialogo.senha.echoMode() == QLineEdit.EchoMode.Password
    mostrar.setChecked(True)
    assert dialogo.senha.echoMode() == QLineEdit.EchoMode.Normal
    dialogo.close()
    assert app is not None
