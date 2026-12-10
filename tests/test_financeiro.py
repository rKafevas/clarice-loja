"""Lançamentos, filtros e estornos financeiros."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select

from loja.db.models import (
    Auditoria,
    Caixa,
    CategoriaFinanceira,
    FormaPagamento,
    LancamentoFinanceiro,
)
from loja.db.session import criar_engine, criar_fabrica, migrar
from loja.domain.financeiro import FiltroFinanceiro
from loja.domain.produto import DadosProduto
from loja.domain.venda import LinhaCarrinho, Pagamento
from loja.services.auth import AuthService, PermissaoNegada
from loja.services.caixa import CaixaService
from loja.services.estoque import EstoqueService
from loja.services.financeiro import FinanceiroService
from loja.services.produtos import ProdutoService
from loja.services.vendas import VendaService


@pytest.fixture
def ambiente(tmp_path: Path) -> tuple[FinanceiroService, CaixaService, AuthService, int, int]:
    banco = tmp_path / "loja.db"
    migrar(banco)
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    dona = auth.criar_usuario("dona", "Dona", "senha1234", "dono")
    funcionario = auth.criar_usuario("func", "Funcionário", "senha5678", "funcionario", dona)
    yield FinanceiroService(fabrica, auth), CaixaService(fabrica, auth), auth, dona, funcionario
    engine.dispose()


def filtro_hoje() -> FiltroFinanceiro:
    hoje = datetime.now(ZoneInfo("America/Recife")).date()
    return FiltroFinanceiro(hoje, hoje)


def test_lancamentos_manuais_caixa_e_resumo(
    ambiente: tuple[FinanceiroService, CaixaService, AuthService, int, int],
) -> None:
    financeiro, caixa, auth, dona, _ = ambiente
    caixa.abrir(dona, 10000)
    entradas = next(c for c in financeiro.categorias(dona) if c.codigo == "outras_entradas")
    saidas = next(c for c in financeiro.categorias(dona) if c.codigo == "outras_saidas")
    financeiro.registrar(dona, "entrada", 3000, "Aporte", entradas.id, "dinheiro")
    financeiro.registrar(dona, "saida", 1000, "Material", saidas.id, "dinheiro")
    financeiro.registrar(dona, "entrada", 2000, "Pix recebido", entradas.id, "pix")
    caixa.sangrar(dona, 500, "Retirada interna")
    assert caixa.atual(dona).esperado_centavos == 11500
    resumo = financeiro.resumo(dona, filtro_hoje())
    assert (resumo.entradas_centavos, resumo.saidas_centavos, resumo.saldo_centavos) == (
        5000,
        1000,
        4000,
    )
    lancamentos, tem_mais = financeiro.listar(dona, filtro_hoje())
    assert not tem_mais
    assert len(lancamentos) == 4
    assert lancamentos[0].tipo == "sangria"
    assert (
        financeiro.listar(dona, FiltroFinanceiro(filtro_hoje().inicio, filtro_hoje().fim, "saida"))[
            0
        ][0].direcao
        == "saida"
    )
    with auth.fabrica() as sessao:
        assert (
            sessao.scalar(
                select(func.count(Auditoria.id)).where(
                    Auditoria.entidade == "lancamentos_financeiros"
                )
            )
            == 4
        )


def test_categorias_validacoes_e_permissoes(
    ambiente: tuple[FinanceiroService, CaixaService, AuthService, int, int],
) -> None:
    financeiro, caixa, _, dona, funcionario = ambiente
    assert financeiro.pode_consultar(dona)
    assert not financeiro.pode_consultar(funcionario)
    with pytest.raises(PermissaoNegada):
        financeiro.categorias(funcionario)
    categoria_id = financeiro.criar_categoria(dona, "Aluguel", "saida")
    with pytest.raises(ValueError, match="Já existe"):
        financeiro.criar_categoria(dona, "aluguel", "saida")
    with pytest.raises(ValueError, match="Categoria indisponível"):
        financeiro.registrar(dona, "entrada", 100, "Erro", categoria_id, "pix")
    with pytest.raises(ValueError, match="Abra o caixa"):
        financeiro.registrar(dona, "saida", 100, "Aluguel", categoria_id, "dinheiro")
    caixa.abrir(dona, 100)
    with pytest.raises(ValueError, match="Dinheiro insuficiente"):
        financeiro.registrar(dona, "saida", 101, "Aluguel", categoria_id, "dinheiro")
    with pytest.raises(ValueError, match="Categoria indisponível"):
        sistema = next(c for c in financeiro.categorias(dona) if c.codigo == "venda")
        financeiro.registrar(dona, "entrada", 100, "Erro", sistema.id, "pix")


def test_estorno_manual_reverte_financeiro_e_caixa(
    ambiente: tuple[FinanceiroService, CaixaService, AuthService, int, int],
) -> None:
    financeiro, caixa, auth, dona, _ = ambiente
    caixa.abrir(dona, 1000)
    categoria = next(c for c in financeiro.categorias(dona) if c.codigo == "outras_entradas")
    original = financeiro.registrar(dona, "entrada", 600, "Aporte", categoria.id, "dinheiro")
    reverso = financeiro.estornar(dona, original, "Duplicado")
    assert reverso > original
    assert caixa.atual(dona).esperado_centavos == 1000
    assert financeiro.resumo(dona, filtro_hoje()).saldo_centavos == 0
    lancamentos, _ = financeiro.listar(dona, filtro_hoje())
    assert next(item for item in lancamentos if item.id == original).estornado
    with pytest.raises(ValueError, match="já estornado"):
        financeiro.estornar(dona, original, "Novamente")
    with auth.fabrica() as sessao:
        assert sessao.get(LancamentoFinanceiro, reverso).lancamento_origem_id == original


def test_estorno_de_entrada_em_dinheiro_exige_saldo_atual(
    ambiente: tuple[FinanceiroService, CaixaService, AuthService, int, int],
) -> None:
    financeiro, caixa, _, dona, _ = ambiente
    caixa.abrir(dona, 0)
    categoria = next(c for c in financeiro.categorias(dona) if c.codigo == "outras_entradas")
    original = financeiro.registrar(dona, "entrada", 500, "Aporte", categoria.id, "dinheiro")
    caixa.fechar(dona, 500)
    caixa.abrir(dona, 0)
    with pytest.raises(ValueError, match="Dinheiro insuficiente"):
        financeiro.estornar(dona, original, "Erro")
    caixa.suprir(dona, 500, "Dinheiro para estorno")
    financeiro.estornar(dona, original, "Erro")
    assert caixa.atual(dona).esperado_centavos == 0


def test_pix_pode_ser_lancado_e_estornado_sem_caixa_aberto(
    ambiente: tuple[FinanceiroService, CaixaService, AuthService, int, int],
) -> None:
    financeiro, caixa, _, dona, _ = ambiente
    categoria = next(c for c in financeiro.categorias(dona) if c.codigo == "outras_entradas")
    original = financeiro.registrar(dona, "entrada", 750, "Pix recebido", categoria.id, "pix")
    assert caixa.atual(dona) is None
    financeiro.estornar(dona, original, "Registro duplicado")
    assert financeiro.resumo(dona, filtro_hoje()).saldo_centavos == 0


def test_saidas_simultaneas_nao_excedem_caixa(
    ambiente: tuple[FinanceiroService, CaixaService, AuthService, int, int],
) -> None:
    financeiro, caixa, auth, dona, _ = ambiente
    caixa.abrir(dona, 1000)
    categoria = next(c for c in financeiro.categorias(dona) if c.codigo == "outras_saidas")

    def lancar() -> bool:
        try:
            financeiro.registrar(dona, "saida", 700, "Despesa", categoria.id, "dinheiro")
        except ValueError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as executor:
        resultados = list(executor.map(lambda _: lancar(), range(2)))
    assert sorted(resultados) == [False, True]
    assert caixa.atual(dona).esperado_centavos == 300
    with auth.fabrica() as sessao:
        assert sessao.scalar(select(func.count(LancamentoFinanceiro.id))) == 1


def test_periodo_usa_dia_local_da_loja(
    ambiente: tuple[FinanceiroService, CaixaService, AuthService, int, int],
) -> None:
    financeiro, _, auth, dona, _ = ambiente
    with auth.fabrica.begin() as sessao:
        categoria = sessao.scalar(
            select(CategoriaFinanceira.id).where(CategoriaFinanceira.codigo == "outras_entradas")
        )
        pix = sessao.scalar(select(FormaPagamento.id).where(FormaPagamento.codigo == "pix"))
        for instante in (
            "2026-11-16T02:59:59Z",
            "2026-11-16T03:00:00Z",
            "2026-11-17T02:59:59Z",
            "2026-11-17T03:00:00Z",
        ):
            sessao.add(
                LancamentoFinanceiro(
                    categoria_financeira_id=categoria,
                    usuario_id=dona,
                    data_hora=instante,
                    direcao="entrada",
                    tipo="manual",
                    valor_centavos=100,
                    descricao="Limite de data",
                    forma_pagamento_id=pix,
                )
            )
    filtro = FiltroFinanceiro(date(2026, 11, 16), date(2026, 11, 16))
    lancamentos, _ = financeiro.listar(dona, filtro)
    assert len(lancamentos) == 2
    assert financeiro.resumo(dona, filtro).entradas_centavos == 200


def test_historico_financeiro_carrega_paginas_anteriores(
    ambiente: tuple[FinanceiroService, CaixaService, AuthService, int, int],
) -> None:
    financeiro, _, auth, dona, _ = ambiente
    with auth.fabrica.begin() as sessao:
        categoria = sessao.scalar(
            select(CategoriaFinanceira.id).where(CategoriaFinanceira.codigo == "outras_entradas")
        )
        pix = sessao.scalar(select(FormaPagamento.id).where(FormaPagamento.codigo == "pix"))
        sessao.add_all(
            LancamentoFinanceiro(
                categoria_financeira_id=categoria,
                usuario_id=dona,
                data_hora="2026-11-16T10:00:00Z",
                direcao="entrada",
                tipo="manual",
                valor_centavos=100,
                descricao="Teste de paginação",
                forma_pagamento_id=pix,
            )
            for _ in range(205)
        )
    filtro = FiltroFinanceiro(date(2026, 11, 16), date(2026, 11, 16))
    primeira, tem_mais = financeiro.listar(dona, filtro)
    assert len(primeira) == 200 and tem_mais
    segunda, tem_mais = financeiro.listar(dona, filtro, primeira[-1].id)
    assert len(segunda) == 5 and not tem_mais


def test_vendas_e_estornos_entram_no_resumo_sem_duplicacao(
    ambiente: tuple[FinanceiroService, CaixaService, AuthService, int, int],
) -> None:
    financeiro, caixa, auth, dona, funcionario = ambiente
    produto = ProdutoService(auth.fabrica, auth).salvar(
        dona, DadosProduto("Batom", "BAT-1", None, None, 1000, 2500, 1)
    )
    EstoqueService(auth.fabrica, auth).registrar_saldo_inicial(dona, produto, 2)
    caixa.abrir(dona, 1000)
    vendas = VendaService(auth.fabrica, auth)
    venda = vendas.finalizar(
        funcionario,
        [LinhaCarrinho(produto, 1, 2500)],
        0,
        [Pagamento("dinheiro", 2500, 2500)],
    )
    assert financeiro.resumo(dona, filtro_hoje()).saldo_centavos == 2500
    vendas.estornar(dona, venda.id, "Devolução")
    assert financeiro.resumo(dona, filtro_hoje()).saldo_centavos == 0


def test_filtro_valida_periodo_e_migracao_preserva_caixa(tmp_path: Path) -> None:
    hoje = filtro_hoje().inicio
    with pytest.raises(ValueError, match="data final"):
        FiltroFinanceiro(hoje, hoje.replace(year=hoje.year - 1)).validar()
    banco = tmp_path / "anterior.db"
    configuracao = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    configuracao.set_main_option("sqlalchemy.url", f"sqlite:///{banco.as_posix()}")
    command.upgrade(configuracao, "e66a10c743d2")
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
    with fabrica() as sessao:
        assert sessao.get(Caixa, caixa_id) is not None
        assert sessao.scalar(select(func.count(CategoriaFinanceira.id))) >= 6
        auth.exigir_permissao(sessao, dona, "financeiro.gerenciar")
    engine.dispose()
