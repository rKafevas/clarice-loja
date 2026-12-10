"""Saldo por movimentos, compras atômicas e permissões de estoque."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select

from loja.db.models import Auditoria, Compra, Configuracao, ItemCompra, MovimentacaoEstoque, Produto
from loja.db.session import criar_engine, criar_fabrica, migrar
from loja.domain.estoque import ItemEntrada
from loja.domain.produto import DadosProduto
from loja.services.auth import AuthService, PermissaoNegada
from loja.services.estoque import EstoqueService
from loja.services.produtos import ProdutoService
from loja.utils.tempo import formatar_data_hora


@pytest.fixture
def ambiente(tmp_path: Path) -> tuple[EstoqueService, ProdutoService, AuthService, int, int, int]:
    banco = tmp_path / "loja.db"
    migrar(banco)
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    dona_id = auth.criar_usuario("dona", "Dona", "senha1234", "dono")
    funcionario_id = auth.criar_usuario("func", "Funcionário", "senha5678", "funcionario", dona_id)
    produtos = ProdutoService(fabrica, auth)
    produto_id = produtos.salvar(dona_id, DadosProduto("Batom", "BAT-1", None, None, 1000, 2500, 2))
    yield EstoqueService(fabrica, auth), produtos, auth, dona_id, funcionario_id, produto_id
    engine.dispose()


def test_saldo_inicial_ajuste_perda_e_historico(
    ambiente: tuple[EstoqueService, ProdutoService, AuthService, int, int, int],
) -> None:
    estoque, _, auth, dona_id, funcionario_id, produto_id = ambiente
    assert estoque.listar_saldos(funcionario_id)[0][0].saldo == 0
    estoque.registrar_saldo_inicial(dona_id, produto_id, 10)
    with pytest.raises(ValueError, match="já possui movimentações"):
        estoque.registrar_saldo_inicial(dona_id, produto_id, 5)
    estoque.ajustar(dona_id, produto_id, 2, "Contagem física")
    estoque.registrar_perda(dona_id, produto_id, 3, "Embalagem danificada")
    assert estoque.listar_saldos(funcionario_id)[0][0].saldo == 9
    movimentos, tem_mais = estoque.historico(funcionario_id, produto_id)
    assert not tem_mais
    assert [movimento.quantidade for movimento in movimentos] == [-3, 2, 10]
    assert movimentos[0].motivo == "Embalagem danificada"
    assert formatar_data_hora(movimentos[0].data_hora, "America/Recife").count("/") == 2
    with auth.fabrica() as sessao:
        assert (
            sessao.scalar(
                select(func.count(Auditoria.id)).where(
                    Auditoria.entidade == "movimentacoes_estoque"
                )
            )
            == 3
        )


def test_bloqueio_saldo_negativo_e_motivo(
    ambiente: tuple[EstoqueService, ProdutoService, AuthService, int, int, int],
) -> None:
    estoque, _, auth, dona_id, _, produto_id = ambiente
    with pytest.raises(ValueError, match="motivo"):
        estoque.ajustar(dona_id, produto_id, 1, "  ")
    with pytest.raises(ValueError, match="insuficiente"):
        estoque.registrar_perda(dona_id, produto_id, 1, "Perda")
    with auth.fabrica.begin() as sessao:
        sessao.get(Configuracao, 1).permitir_estoque_negativo = 1
    estoque.registrar_perda(dona_id, produto_id, 1, "Perda autorizada")
    assert estoque.listar_saldos(dona_id)[0][0].saldo == -1


def test_compra_multiplos_itens_atomica_e_custo_medio(
    ambiente: tuple[EstoqueService, ProdutoService, AuthService, int, int, int],
) -> None:
    estoque, produtos, auth, dona_id, funcionario_id, produto_id = ambiente
    segundo_id = produtos.salvar(dona_id, DadosProduto("Sombra", "SOM-1", None, None, 500, 1500, 1))
    fornecedor_id = estoque.criar_fornecedor(dona_id, "Fornecedor A")
    estoque.registrar_saldo_inicial(dona_id, produto_id, 10)
    compra_id = estoque.comprar(
        dona_id,
        fornecedor_id,
        [ItemEntrada("bat-1", 10, 2000), ItemEntrada("SOM-1", 4, 600)],
        "NF 123",
    )
    saldos = {item.sku: item for item in estoque.listar_saldos(funcionario_id)[0]}
    assert saldos["BAT-1"].saldo == 20
    assert saldos["SOM-1"].saldo == 4
    assert saldos["BAT-1"].custo_centavos == 1500
    assert segundo_id > 0
    with auth.fabrica() as sessao:
        assert sessao.get(Compra, compra_id).total_centavos == 22400
        assert (
            len(sessao.scalars(select(ItemCompra).where(ItemCompra.compra_id == compra_id)).all())
            == 2
        )
        assert (
            sessao.scalar(
                select(func.sum(MovimentacaoEstoque.quantidade)).where(
                    MovimentacaoEstoque.produto_id == produto_id
                )
            )
            == 20
        )
        compras_antes = sessao.scalar(select(func.count(Compra.id)))
    with pytest.raises(ValueError, match="NÃO-EXISTE"):
        estoque.comprar(
            dona_id,
            fornecedor_id,
            [ItemEntrada("BAT-1", 1, 3000), ItemEntrada("NÃO-EXISTE", 1, 100)],
        )
    with auth.fabrica() as sessao:
        assert sessao.scalar(select(func.count(Compra.id))) == compras_antes
    assert estoque.listar_saldos(dona_id, "BAT-1")[0][0].saldo == 20


def test_funcionario_consulta_sem_gravar(
    ambiente: tuple[EstoqueService, ProdutoService, AuthService, int, int, int],
) -> None:
    estoque, _, _, _, funcionario_id, produto_id = ambiente
    assert not estoque.pode_gerenciar(funcionario_id)
    with pytest.raises(PermissaoNegada):
        estoque.ajustar(funcionario_id, produto_id, 1, "Tentativa")
    assert estoque.listar_saldos(funcionario_id)[0][0].saldo == 0


def test_saidas_simultaneas_nao_usam_o_mesmo_saldo(
    ambiente: tuple[EstoqueService, ProdutoService, AuthService, int, int, int],
) -> None:
    estoque, _, _, dona_id, _, produto_id = ambiente
    estoque.registrar_saldo_inicial(dona_id, produto_id, 10)

    def retirar() -> bool:
        try:
            estoque.registrar_perda(dona_id, produto_id, 7, "Teste simultâneo")
        except ValueError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as executor:
        resultados = list(executor.map(lambda _: retirar(), range(2)))
    assert sorted(resultados) == [False, True]
    assert estoque.listar_saldos(dona_id)[0][0].saldo == 3


def test_historico_permite_consultar_paginas_anteriores(
    ambiente: tuple[EstoqueService, ProdutoService, AuthService, int, int, int],
) -> None:
    estoque, _, auth, dona_id, _, produto_id = ambiente
    with auth.fabrica.begin() as sessao:
        sessao.add_all(
            MovimentacaoEstoque(
                produto_id=produto_id,
                usuario_id=dona_id,
                data_hora="2026-11-16T10:00:00Z",
                tipo="ajuste",
                quantidade=1,
                motivo="Teste de paginação",
            )
            for _ in range(205)
        )
    primeira, tem_mais = estoque.historico(dona_id, produto_id)
    assert len(primeira) == 200 and tem_mais
    segunda, tem_mais = estoque.historico(dona_id, produto_id, primeira[-1].id)
    assert len(segunda) == 5 and not tem_mais


def test_migracao_estoque_preserva_produtos(tmp_path: Path) -> None:
    banco = tmp_path / "anterior.db"
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{banco.as_posix()}")
    command.upgrade(config, "3a91d54f65bd")
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    dona_id = auth.criar_usuario("clarice", "Clarice", "senha1234", "dono")
    with engine.begin() as conexao:
        produto_id = conexao.exec_driver_sql(
            "INSERT INTO produtos (nome, nome_busca, sku, unidade, custo_atual_centavos, "
            "preco_venda_centavos, estoque_minimo, ativo, criado_em, alterado_em) "
            "VALUES ('Batom', 'batom', 'BAT-1', 'un', 1000, 2500, 2, 1, "
            "'2026-11-16T10:00:00Z', '2026-11-16T10:00:00Z')"
        ).lastrowid
    engine.dispose()
    migrar(banco)
    assert list((tmp_path / "backups").glob("pre_migracao_*.db"))
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    with fabrica() as sessao:
        assert sessao.get(Produto, produto_id).nome == "Batom"
        auth.exigir_permissao(sessao, dona_id, "estoque.gerenciar")
    engine.dispose()
