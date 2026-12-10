"""Relatórios sobre operações reais e exportação segura."""

import csv
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from loja.db.models import CategoriaFinanceira, FormaPagamento, LancamentoFinanceiro
from loja.db.session import criar_engine, criar_fabrica, migrar
from loja.domain.produto import DadosProduto
from loja.domain.relatorio import PeriodoRelatorio
from loja.domain.venda import LinhaCarrinho, Pagamento
from loja.services.auth import AuthService, PermissaoNegada
from loja.services.caixa import CaixaService
from loja.services.estoque import EstoqueService
from loja.services.financeiro import FinanceiroService
from loja.services.produtos import ProdutoService
from loja.services.relatorios import RelatorioService
from loja.services.vendas import VendaService


@pytest.fixture
def ambiente(tmp_path: Path) -> tuple[RelatorioService, AuthService, int, int, Path]:
    banco = tmp_path / "loja.db"
    migrar(banco)
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    dona = auth.criar_usuario("dona", "Dona", "senha1234", "dono")
    funcionario = auth.criar_usuario("func", "Funcionário", "senha5678", "funcionario", dona)
    yield RelatorioService(fabrica, auth), auth, dona, funcionario, tmp_path
    engine.dispose()


def test_estoque_vendas_fluxo_lucro_estorno_e_permissao(
    ambiente: tuple[RelatorioService, AuthService, int, int, Path],
) -> None:
    relatorios, auth, dona, funcionario, _ = ambiente
    produtos = ProdutoService(auth.fabrica, auth)
    batom = produtos.salvar(dona, DadosProduto("Batom", "BAT-1", None, None, 1000, 2500, 2))
    sombra = produtos.salvar(dona, DadosProduto("Sombra", "SOM-1", None, None, 800, 1500, 2))
    estoque = EstoqueService(auth.fabrica, auth)
    estoque.registrar_saldo_inicial(dona, batom, 3)
    estoque.registrar_saldo_inicial(dona, sombra, 1)
    caixa = CaixaService(auth.fabrica, auth)
    caixa.abrir(dona, 10000)
    venda = VendaService(auth.fabrica, auth).finalizar(
        funcionario, [LinhaCarrinho(batom, 2, 2500)], 0,
        [Pagamento("dinheiro", 3000, 3000), Pagamento("pix", 2000, 2000)],
    )
    financeiro = FinanceiroService(auth.fabrica, auth)
    categoria = next(c for c in financeiro.categorias(dona) if c.codigo == "outras_saidas")
    financeiro.registrar(dona, "saida", 500, "Despesa", categoria.id, "pix")
    caixa.sangrar(dona, 1000, "Retirada")
    hoje = datetime.now(ZoneInfo("America/Recife")).date()
    periodo = PeriodoRelatorio(hoje, hoje)
    inventario = relatorios.gerar(dona, "estoque")
    assert inventario.total == ("TOTAL", "", 2, "", "", 1800, "")
    abaixo = relatorios.gerar(dona, "minimo")
    assert {linha[0] for linha in abaixo.linhas} == {"BAT-1", "SOM-1"}
    produtos.definir_ativo(dona, sombra, False)
    assert relatorios.gerar(dona, "estoque").total == inventario.total
    assert {linha[0] for linha in relatorios.gerar(dona, "minimo").linhas} == {"BAT-1"}
    assert relatorios.gerar(dona, "vendas", periodo).total == ("TOTAL", 1, 5000, 0, 5000)
    assert relatorios.gerar(dona, "lucro", periodo).total == ("TOTAL", "", 2, 5000, 2000, 3000, 6000)
    assert relatorios.gerar(dona, "fluxo", periodo).total == ("TOTAL", 5000, 500, 4500, 4500)
    produtos.salvar(dona, DadosProduto("Batom", "BAT-1", None, None, 2000, 2500, 2), batom)
    assert relatorios.gerar(dona, "estoque").total[5] == 2800
    assert relatorios.gerar(dona, "lucro", periodo).total[5] == 3000
    assert not relatorios.pode_consultar(funcionario)
    with pytest.raises(PermissaoNegada):
        relatorios.gerar(funcionario, "estoque")
    VendaService(auth.fabrica, auth).estornar(dona, venda.id, "Devolução")
    assert relatorios.gerar(dona, "vendas", periodo).total == ("TOTAL", 0, 0, 0, 0)
    assert relatorios.gerar(dona, "lucro", periodo).total == ("TOTAL", "", 0, 0, 0, 0, "")
    assert relatorios.gerar(dona, "fluxo", periodo).total == ("TOTAL", 5000, 5500, -500, -500)


def test_vendas_por_produto_categoria_pagamentos_e_reposicao(
    ambiente: tuple[RelatorioService, AuthService, int, int, Path],
) -> None:
    relatorios, auth, dona, funcionario, pasta = ambiente
    produtos = ProdutoService(auth.fabrica, auth)
    categoria = produtos.criar_categoria(dona, "Batom")
    batom = produtos.salvar(dona, DadosProduto("Batom Rosa", "BAT-R", None, categoria, 1000, 2500, 2))
    sombra = produtos.salvar(dona, DadosProduto("Sombra", "SOM", None, None, 800, 1500, 2))
    estoque = EstoqueService(auth.fabrica, auth)
    estoque.registrar_saldo_inicial(dona, batom, 3)
    estoque.registrar_saldo_inicial(dona, sombra, 2)
    caixa = CaixaService(auth.fabrica, auth)
    caixa.abrir(dona, 10000)
    venda = VendaService(auth.fabrica, auth).finalizar(
        funcionario, [LinhaCarrinho(batom, 2, 2500), LinhaCarrinho(sombra, 1, 1500)], 0,
        [Pagamento("dinheiro", 3000, 3000), Pagamento("pix", 2000, 2000),
         Pagamento("debito", 1500, 1500)],
    )
    hoje = datetime.now(ZoneInfo("America/Recife")).date()
    periodo = PeriodoRelatorio(hoje, hoje)
    por_produto = relatorios.gerar(dona, "produtos_vendidos", periodo)
    assert por_produto.total == ("TOTAL", "", "", 3, 6500)
    assert {(linha[0], linha[1], linha[3]) for linha in por_produto.linhas} == {
        ("Batom", "BAT-R", 2), ("Sem categoria", "SOM", 1),
    }
    por_categoria = relatorios.gerar(dona, "categorias_vendidas", periodo)
    assert por_categoria.linhas == (("Batom", 2, 5000), ("Sem categoria", 1, 1500))
    lucro = relatorios.gerar(dona, "lucro", periodo)
    assert lucro.total == ("TOTAL", "", 3, 6500, 2800, 3700, 5692)
    relatorios.exportar(dona, lucro, pasta / "lucro.xlsx")
    planilha = load_workbook(pasta / "lucro.xlsx", read_only=True).active
    assert planilha is not None
    assert planilha.cell(4, 7).value == 0.5692
    pagamentos = relatorios.gerar(dona, "pagamentos", periodo)
    assert pagamentos.total[3:8] == (3000, 2000, 1500, 0, 6500)
    assert pagamentos.linhas[0][8] == ""
    relatorios.exportar(dona, pagamentos, pasta / "pagamentos.pdf")
    assert (pasta / "pagamentos.pdf").read_bytes().startswith(b"%PDF")
    reposicao = relatorios.gerar(dona, "reposicao")
    assert {linha[0]: (linha[2], linha[4], linha[5]) for linha in reposicao.linhas} == {
        "BAT-R": (1, 2, 1), "SOM": (1, 1, 1),
    }
    caixa.fechar(dona, 12900)
    assert relatorios.gerar(dona, "pagamentos", periodo).linhas[0][8] == -100
    caixa.abrir(dona, 10000)
    VendaService(auth.fabrica, auth).estornar(dona, venda.id, "Devolução")
    assert relatorios.gerar(dona, "produtos_vendidos", periodo).total == ("TOTAL", "", "", 0, 0)
    pagamentos_apos_estorno = relatorios.gerar(dona, "pagamentos", periodo)
    assert pagamentos_apos_estorno.total[3:8] == (0, 0, 0, 0, 0)
    assert [linha[7] for linha in pagamentos_apos_estorno.linhas] == [6500, -6500]


def test_dia_local_e_exportacoes(
    ambiente: tuple[RelatorioService, AuthService, int, int, Path],
) -> None:
    relatorios, auth, dona, funcionario, pasta = ambiente
    with auth.fabrica.begin() as sessao:
        categoria = sessao.scalar(select(CategoriaFinanceira.id).where(CategoriaFinanceira.codigo == "outras_entradas"))
        pix = sessao.scalar(select(FormaPagamento.id).where(FormaPagamento.codigo == "pix"))
        for instante in (
            "2026-11-16T02:59:59Z", "2026-11-16T03:00:00Z",
            "2026-11-17T02:59:59Z", "2026-11-17T03:00:00Z",
        ):
            sessao.add(LancamentoFinanceiro(
                categoria_financeira_id=categoria, usuario_id=dona, data_hora=instante,
                direcao="entrada", tipo="manual", valor_centavos=101,
                descricao="Limite", forma_pagamento_id=pix,
            ))
    periodo = PeriodoRelatorio(date(2026, 11, 16), date(2026, 11, 16))
    fluxo = relatorios.gerar(dona, "fluxo", periodo)
    assert fluxo.total == ("TOTAL", 202, 0, 202, 202)
    assert fluxo.linhas == (("16/11/2026", 202, 0, 202, 202),)
    with pytest.raises(ValueError):
        relatorios.gerar(dona, "fluxo", PeriodoRelatorio(periodo.fim, date(2026, 11, 15)))
    with pytest.raises(PermissaoNegada):
        relatorios.exportar(funcionario, fluxo, pasta / "negado.csv")
    for extensao in ("csv", "xlsx", "pdf"):
        relatorios.exportar(dona, fluxo, pasta / f"fluxo.{extensao}")
        assert (pasta / f"fluxo.{extensao}").stat().st_size > 50
    with (pasta / "fluxo.csv").open(encoding="utf-8-sig", newline="") as arquivo:
        linhas = list(csv.reader(arquivo, delimiter=";"))
    assert linhas[1][1] == "R$ 2,02"
    planilha = load_workbook(pasta / "fluxo.xlsx", read_only=True).active
    assert planilha is not None
    assert planilha[2][1].value == 2.02
    assert (pasta / "fluxo.pdf").read_bytes().startswith(b"%PDF")


def test_tela_relatorios_em_qt_offscreen(
    ambiente: tuple[RelatorioService, AuthService, int, int, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from loja.domain.relatorio import ColunaRelatorio, Relatorio
    from loja.ui.relatorios import PainelRelatorios

    app = QApplication.instance() or QApplication([])
    relatorios, _, dona, _, _ = ambiente
    painel = PainelRelatorios(relatorios, dona)
    resultado = Relatorio(
        "vendas", "Vendas por dia",
        (ColunaRelatorio("Data"), ColunaRelatorio("Vendas", "numero")),
        (("16/11/2026", 3),), ("TOTAL", 3), (("16/11", 3),),
    )
    painel.tipo.setCurrentIndex(2)
    painel._gerado(resultado)
    assert painel.tabela.model().rowCount() == 1
    assert painel.grafico.isVisibleTo(painel)
    painel.buscar.setText("sem resultado")
    assert painel.tabela.model().rowCount() == 0
    assert "0 de 1 linha(s) visíveis" in painel.estado.text()
    assert "Total do relatório completo" in painel.total.text()
    painel.tipo.setCurrentIndex(0)
    assert painel.relatorio is None
    assert not painel.exportar_botao.isEnabled()
    painel.close()
    assert app is not None
