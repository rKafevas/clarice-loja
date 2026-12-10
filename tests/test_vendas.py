"""Vendas, pagamentos, estoque e estornos atômicos."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select

from loja.db.models import (
    Auditoria,
    EstornoVenda,
    ItemVenda,
    LancamentoFinanceiro,
    PagamentoVenda,
    Venda,
)
from loja.db.session import criar_engine, criar_fabrica, migrar
from loja.domain.produto import DadosProduto
from loja.domain.venda import LinhaCarrinho, Pagamento, ratear_desconto
from loja.services.auth import AuthService, PermissaoNegada
from loja.services.caixa import CaixaService
from loja.services.estoque import EstoqueService
from loja.services.produtos import ProdutoService
from loja.services.vendas import VendaService


@pytest.fixture
def ambiente(
    tmp_path: Path,
) -> tuple[VendaService, CaixaService, EstoqueService, AuthService, int, int, int]:
    banco = tmp_path / "loja.db"
    migrar(banco)
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    dona = auth.criar_usuario("dona", "Dona", "senha1234", "dono")
    funcionario = auth.criar_usuario("func", "Funcionário", "senha5678", "funcionario", dona)
    produto = ProdutoService(fabrica, auth).salvar(
        dona, DadosProduto("Batom", "BAT-1", None, None, 1000, 2500, 1)
    )
    estoque = EstoqueService(fabrica, auth)
    estoque.registrar_saldo_inicial(dona, produto, 10)
    caixa = CaixaService(fabrica, auth)
    caixa.abrir(dona, 10000)
    yield VendaService(fabrica, auth), caixa, estoque, auth, dona, funcionario, produto
    engine.dispose()


def test_venda_mista_troco_estoque_e_caixa(
    ambiente: tuple[VendaService, CaixaService, EstoqueService, AuthService, int, int, int],
) -> None:
    vendas, caixa, estoque, auth, dona, funcionario, produto = ambiente
    resultado = vendas.finalizar(
        funcionario,
        [LinhaCarrinho(produto, 2, 2500)],
        0,
        [Pagamento("dinheiro", 3000, 5000), Pagamento("pix", 2000, 2000)],
    )
    assert resultado.total_centavos == 5000
    assert resultado.troco_centavos == 2000
    assert vendas.consultar(funcionario, resultado.id).status == "finalizada"
    assert estoque.listar_saldos(dona)[0][0].saldo == 8
    assert caixa.atual(dona).esperado_centavos == 13000
    assert caixa.vendas_por_forma(dona, caixa.atual(dona).id) == {
        "dinheiro": 3000, "pix": 2000,
    }
    with auth.fabrica() as sessao:
        assert sessao.get(Venda, resultado.id).status == "finalizada"
        assert (
            len(
                sessao.scalars(
                    select(PagamentoVenda).where(PagamentoVenda.venda_id == resultado.id)
                ).all()
            )
            == 2
        )
        assert (
            sessao.scalar(
                select(func.count(LancamentoFinanceiro.id)).where(
                    LancamentoFinanceiro.tipo == "venda"
                )
            )
            == 2
        )
        assert (
            sessao.scalar(select(func.count(Auditoria.id)).where(Auditoria.entidade == "vendas"))
            == 1
        )


def test_finalizacao_repetida_nao_duplica_venda(
    ambiente: tuple[VendaService, CaixaService, EstoqueService, AuthService, int, int, int],
) -> None:
    vendas, caixa, estoque, auth, dona, funcionario, produto = ambiente
    itens = [LinhaCarrinho(produto, 1, 2500)]
    pagamentos = [Pagamento("dinheiro", 2500, 3000)]
    chave = "tentativa-123"
    primeira = vendas.finalizar(funcionario, itens, 0, pagamentos, chave_finalizacao=chave)
    repetida = vendas.finalizar(funcionario, itens, 0, pagamentos, chave_finalizacao=chave)
    assert repetida == primeira
    assert estoque.listar_saldos(dona)[0][0].saldo == 9
    assert caixa.atual(dona).esperado_centavos == 12500
    with auth.fabrica() as sessao:
        assert sessao.scalar(select(func.count(Venda.id))) == 1
        assert sessao.scalar(select(func.count(PagamentoVenda.id))) == 1
        assert sessao.scalar(select(func.count(LancamentoFinanceiro.id)).where(
            LancamentoFinanceiro.tipo == "venda"
        )) == 1
    with pytest.raises(ValueError, match="outros dados"):
        vendas.finalizar(funcionario, [LinhaCarrinho(produto, 2, 2500)], 0,
                         [Pagamento("dinheiro", 5000, 5000)], chave_finalizacao=chave)
    outra = vendas.finalizar(funcionario, itens, 0, pagamentos, chave_finalizacao="tentativa-456")
    assert outra.id != primeira.id


def test_finalizacao_simultanea_com_mesma_chave(
    ambiente: tuple[VendaService, CaixaService, EstoqueService, AuthService, int, int, int],
) -> None:
    vendas, _, estoque, auth, dona, funcionario, produto = ambiente
    def enviar() -> int:
        return vendas.finalizar(
            funcionario, [LinhaCarrinho(produto, 1, 2500)], 0,
            [Pagamento("pix", 2500, 2500)], chave_finalizacao="tentativa-simultanea",
        ).id
    with ThreadPoolExecutor(max_workers=2) as executor:
        resultados = list(executor.map(lambda _: enviar(), range(2)))
    assert resultados[0] == resultados[1]
    assert estoque.listar_saldos(dona)[0][0].saldo == 9
    with auth.fabrica() as sessao:
        assert sessao.scalar(select(func.count(Venda.id))) == 1


def test_desconto_rateado_e_permissao(
    ambiente: tuple[VendaService, CaixaService, EstoqueService, AuthService, int, int, int],
) -> None:
    vendas, _, _, auth, dona, funcionario, produto = ambiente
    assert ratear_desconto([100, 200, 300], 101) == [17, 34, 50]
    assert not vendas.pode_desconto(funcionario)
    with pytest.raises(PermissaoNegada):
        vendas.finalizar(
            funcionario,
            [LinhaCarrinho(produto, 1, 2500)],
            100,
            [Pagamento("dinheiro", 2400, 2400)],
        )
    resultado = vendas.finalizar(
        dona,
        [LinhaCarrinho(produto, 1, 2500)],
        100,
        [Pagamento("credito", 2400, 2400)],
    )
    with auth.fabrica() as sessao:
        item = sessao.scalar(select(ItemVenda).where(ItemVenda.venda_id == resultado.id))
        assert (item.desconto_centavos, item.total_centavos) == (100, 2400)


def test_falhas_nao_gravam_venda(
    ambiente: tuple[VendaService, CaixaService, EstoqueService, AuthService, int, int, int],
) -> None:
    vendas, _, estoque, auth, dona, funcionario, produto = ambiente
    erros = [
        ([LinhaCarrinho(produto, 11, 2500)], 0, [Pagamento("dinheiro", 27500, 27500)]),
        ([LinhaCarrinho(produto, 1, 2500)], 0, [Pagamento("pix", 2000, 2000)]),
        ([LinhaCarrinho(produto, 1, 2500)], 0, [Pagamento("fiado", 2500, 2500)]),
        ([LinhaCarrinho(produto, 1, 2400)], 0, [Pagamento("dinheiro", 2400, 2400)]),
    ]
    for linhas, desconto, pagamentos in erros:
        with pytest.raises(ValueError):
            vendas.finalizar(funcionario, linhas, desconto, pagamentos)
    with auth.fabrica() as sessao:
        assert sessao.scalar(select(func.count(Venda.id))) == 0
        assert (
            sessao.scalar(select(func.count(Auditoria.id)).where(Auditoria.entidade == "vendas"))
            == 0
        )
    assert estoque.listar_saldos(dona)[0][0].saldo == 10


def test_venda_exige_caixa_aberto(
    ambiente: tuple[VendaService, CaixaService, EstoqueService, AuthService, int, int, int],
) -> None:
    vendas, caixa, estoque, _, dona, funcionario, produto = ambiente
    caixa.fechar(dona, 10000)
    with pytest.raises(ValueError, match="Abra o caixa"):
        vendas.finalizar(
            funcionario,
            [LinhaCarrinho(produto, 1, 2500)],
            0,
            [Pagamento("dinheiro", 2500, 2500)],
        )
    assert estoque.listar_saldos(dona)[0][0].saldo == 10


def test_estorno_reverte_estoque_e_financeiro(
    ambiente: tuple[VendaService, CaixaService, EstoqueService, AuthService, int, int, int],
) -> None:
    vendas, caixa, estoque, auth, dona, funcionario, produto = ambiente
    resultado = vendas.finalizar(
        funcionario,
        [LinhaCarrinho(produto, 2, 2500)],
        0,
        [Pagamento("dinheiro", 5000, 5000)],
    )
    with pytest.raises(PermissaoNegada):
        vendas.estornar(funcionario, resultado.id, "Devolução")
    vendas.estornar(dona, resultado.id, "Devolução da cliente")
    assert estoque.listar_saldos(dona)[0][0].saldo == 10
    assert caixa.atual(dona).esperado_centavos == 10000
    with auth.fabrica() as sessao:
        assert sessao.get(Venda, resultado.id).status == "estornada"
        assert sessao.scalar(select(func.count(EstornoVenda.id))) == 1
        assert (
            sessao.scalar(
                select(func.count(LancamentoFinanceiro.id)).where(
                    LancamentoFinanceiro.tipo == "estorno"
                )
            )
            == 1
        )
    with pytest.raises(ValueError, match="já estornada"):
        vendas.estornar(dona, resultado.id, "De novo")


def test_estorno_pagamento_misto_reverte_cada_forma(
    ambiente: tuple[VendaService, CaixaService, EstoqueService, AuthService, int, int, int],
) -> None:
    vendas, caixa, estoque, auth, dona, funcionario, produto = ambiente
    resultado = vendas.finalizar(
        funcionario,
        [LinhaCarrinho(produto, 2, 2500)],
        0,
        [Pagamento("dinheiro", 2000, 2000), Pagamento("pix", 3000, 3000)],
    )
    vendas.estornar(dona, resultado.id, "Cliente devolveu os itens")
    assert estoque.listar_saldos(dona)[0][0].saldo == 10
    assert caixa.atual(dona).esperado_centavos == 10000
    with auth.fabrica() as sessao:
        reversos = sessao.scalars(
            select(LancamentoFinanceiro).where(LancamentoFinanceiro.tipo == "estorno")
        ).all()
        assert sorted(item.valor_centavos for item in reversos) == [2000, 3000]


def test_linhas_repetidas_somam_quantidade_e_preco_antigo_e_recusado(
    ambiente: tuple[VendaService, CaixaService, EstoqueService, AuthService, int, int, int],
) -> None:
    vendas, _, estoque, auth, dona, funcionario, produto = ambiente
    with pytest.raises(ValueError, match="preço"):
        vendas.finalizar(
            funcionario,
            [LinhaCarrinho(produto, 1, 2400)],
            0,
            [Pagamento("dinheiro", 2400, 2400)],
        )
    resultado = vendas.finalizar(
        funcionario,
        [LinhaCarrinho(produto, 1, 2500), LinhaCarrinho(produto, 2, 2500)],
        0,
        [Pagamento("dinheiro", 7500, 7500)],
    )
    assert estoque.listar_saldos(dona)[0][0].saldo == 7
    with auth.fabrica() as sessao:
        itens = sessao.scalars(select(ItemVenda).where(ItemVenda.venda_id == resultado.id)).all()
        assert len(itens) == 1 and itens[0].quantidade == 3


def test_busca_exata_por_sku_e_codigo_de_barras(
    ambiente: tuple[VendaService, CaixaService, EstoqueService, AuthService, int, int, int],
) -> None:
    vendas, _, _, auth, dona, funcionario, produto = ambiente
    ProdutoService(auth.fabrica, auth).salvar(
        dona, DadosProduto("Pó facial", "PO-1", "0789123", None, 500, 1500, 1)
    )
    assert vendas.buscar_produtos(funcionario, "bat-1")[0].id == produto
    assert vendas.buscar_produtos(funcionario, "0789123")[0].sku == "PO-1"


def test_estorno_em_nova_sessao_exige_dinheiro_para_devolver(
    ambiente: tuple[VendaService, CaixaService, EstoqueService, AuthService, int, int, int],
) -> None:
    vendas, caixa, estoque, _, dona, funcionario, produto = ambiente
    resultado = vendas.finalizar(
        funcionario,
        [LinhaCarrinho(produto, 1, 2500)],
        0,
        [Pagamento("dinheiro", 2500, 2500)],
    )
    caixa.fechar(dona, 12500)
    caixa.abrir(dona, 0)
    with pytest.raises(ValueError, match="Dinheiro insuficiente"):
        vendas.estornar(dona, resultado.id, "Devolução")
    assert estoque.listar_saldos(dona)[0][0].saldo == 9
    caixa.suprir(dona, 2500, "Dinheiro para devolução")
    vendas.estornar(dona, resultado.id, "Devolução")
    assert caixa.atual(dona).esperado_centavos == 0


def test_vendas_simultaneas_nao_duplicam_saldo(
    ambiente: tuple[VendaService, CaixaService, EstoqueService, AuthService, int, int, int],
) -> None:
    vendas, _, estoque, _, dona, funcionario, produto = ambiente

    def vender() -> bool:
        try:
            vendas.finalizar(
                funcionario,
                [LinhaCarrinho(produto, 7, 2500)],
                0,
                [Pagamento("pix", 17500, 17500)],
            )
        except ValueError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as executor:
        resultados = list(executor.map(lambda _: vender(), range(2)))
    assert sorted(resultados) == [False, True]
    assert estoque.listar_saldos(dona)[0][0].saldo == 3


def test_migracao_preserva_sessao_existente(tmp_path: Path) -> None:
    banco = tmp_path / "anterior.db"
    configuracao = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    configuracao.set_main_option("sqlalchemy.url", f"sqlite:///{banco.as_posix()}")
    command.upgrade(configuracao, "c04e9a2b7f31")
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    dona = auth.criar_usuario("dona", "Dona", "senha1234", "dono")
    caixa_id = CaixaService(fabrica, auth).abrir(dona, 1000)
    engine.dispose()
    migrar(banco)
    assert list((tmp_path / "backups").glob("pre_migracao_*.db"))
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    assert CaixaService(fabrica, auth).atual(dona).id == caixa_id
    engine.dispose()
