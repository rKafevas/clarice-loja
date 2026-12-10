"""Regras de cadastro, permissões, migração e busca de produtos."""

import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QValidator
from sqlalchemy import select

from loja.db.models import Auditoria, Produto
from loja.db.session import criar_engine, criar_fabrica, migrar
from loja.domain.produto import DadosProduto
from loja.services.auth import AuthService, PermissaoNegada
from loja.services.backup import BackupService
from loja.services.produtos import ProdutoService
from loja.ui.fotos import preparar_foto
from loja.ui.produtos import ValidadorValorProduto
from loja.utils.dinheiro import formatar_reais, ler_centavos


def dados(
    *, nome: str = "Batom Vermelho", sku: str = "BAT-1", codigo: str | None = None
) -> DadosProduto:
    return DadosProduto(
        nome=nome,
        sku=sku,
        codigo_barras=codigo,
        categoria_id=None,
        custo_centavos=1234,
        preco_centavos=2590,
        estoque_minimo=3,
    )


@pytest.fixture
def ambiente(tmp_path: Path) -> tuple[ProdutoService, AuthService, int, int]:
    banco = tmp_path / "loja.db"
    migrar(banco)
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    dona_id = auth.criar_usuario("dona", "Dona", "senha1234", "dono")
    funcionario_id = auth.criar_usuario("func", "Funcionário", "senha5678", "funcionario", dona_id)
    yield ProdutoService(fabrica, auth), auth, dona_id, funcionario_id
    engine.dispose()


def test_cadastro_busca_edicao_e_desativacao(
    ambiente: tuple[ProdutoService, AuthService, int, int],
) -> None:
    servico, auth, dona_id, funcionario_id = ambiente
    categoria_id = servico.criar_categoria(dona_id, "Maquiagem")
    original = dados()
    produto_id = servico.salvar(
        dona_id,
        DadosProduto(**{**original.__dict__, "categoria_id": categoria_id}),
    )
    encontrados, truncado = servico.listar(funcionario_id, "batom")
    assert not truncado
    assert [(p.id, p.categoria) for p in encontrados] == [(produto_id, "Maquiagem")]
    assert servico.listar(funcionario_id, "BAT-1")[0][0].id == produto_id
    servico.salvar(dona_id, dados(nome="Batom Rosa"), produto_id)
    assert servico.listar(dona_id, "vermelho")[0] == []
    assert servico.listar(dona_id, "rosa")[0][0].id == produto_id
    servico.definir_ativo(dona_id, produto_id, False)
    assert servico.listar(dona_id)[0] == []
    assert not servico.listar(dona_id, incluir_inativos=True)[0][0].ativo
    servico.definir_ativo(dona_id, produto_id, True)
    assert servico.listar(dona_id)[0][0].ativo
    with auth.fabrica() as sessao:
        assert sessao.get(Produto, produto_id) is not None
        eventos = sessao.scalars(select(Auditoria).where(Auditoria.entidade == "produtos")).all()
        assert [evento.acao for evento in eventos] == ["criar", "editar", "excluir", "reativar"]


def test_unicidade_validacao_e_permissoes(
    ambiente: tuple[ProdutoService, AuthService, int, int],
) -> None:
    servico, _, dona_id, funcionario_id = ambiente
    servico.salvar(dona_id, dados(codigo="789123"))
    with pytest.raises(ValueError, match="SKU ou código"):
        servico.salvar(dona_id, dados(nome="Outro", sku="bat-1"))
    with pytest.raises(ValueError, match="SKU ou código"):
        servico.salvar(dona_id, dados(nome="Outro", sku="BAT-2", codigo="789123"))
    with pytest.raises(ValueError, match="negativos"):
        servico.salvar(dona_id, DadosProduto(**{**dados().__dict__, "preco_centavos": -1}))
    with pytest.raises(PermissaoNegada):
        servico.salvar(funcionario_id, dados(sku="BAT-3"))
    assert servico.pode_gerenciar(dona_id)
    assert not servico.pode_gerenciar(funcionario_id)


def test_dinheiro_br_sem_float() -> None:
    assert ler_centavos("R$ 1.234,50") == 123450
    assert ler_centavos("12,5") == 1250
    assert formatar_reais(123450) == "R$ 1.234,50"
    with pytest.raises(ValueError):
        ler_centavos("12.50")


def test_valor_de_produto_so_aceita_numeros_ate_200_reais() -> None:
    validador = ValidadorValorProduto()
    for texto in ("0", "20", "20,50", "200,00"):
        assert validador.validate(texto, len(texto))[0] == QValidator.State.Acceptable
    for texto in ("20a", "999999", "200,01", "12.50", "-1", "20,999"):
        assert validador.validate(texto, len(texto))[0] == QValidator.State.Invalid
    for campo in ("custo_centavos", "preco_centavos"):
        valores = {**dados().__dict__, campo: 20_001}
        with pytest.raises(ValueError, match=r"até R\$ 200,00"):
            DadosProduto(**valores).validar()


def test_foto_produto_edicao_remocao_e_backup(
    ambiente: tuple[ProdutoService, AuthService, int, int], tmp_path: Path,
) -> None:
    servico, auth, dona, funcionario = ambiente
    arquivo = tmp_path / "batom.png"
    imagem = QImage(400, 300, QImage.Format.Format_RGB32)
    imagem.fill(Qt.GlobalColor.magenta)
    assert imagem.save(str(arquivo))
    foto, miniatura = preparar_foto(arquivo)
    produto_id = servico.salvar(dona, dados(), foto=foto, miniatura=miniatura)
    assert servico.obter_foto(funcionario, produto_id) == foto
    assert servico.listar(funcionario)[0][0].foto_miniatura == miniatura
    servico.salvar(dona, dados(nome="Batom Rosa"), produto_id)
    assert servico.obter_foto(dona, produto_id) == foto
    with pytest.raises(PermissaoNegada):
        servico.salvar(funcionario, dados(), produto_id, foto=None)
    with auth.fabrica() as sessao:
        caminho = Path(sessao.bind.url.database)
    copia = BackupService(caminho).criar(tmp_path / "backups")
    with sqlite3.connect(copia) as conexao:
        assert conexao.execute("SELECT foto FROM produtos WHERE id = ?", (produto_id,)).fetchone()[0] == foto
    servico.salvar(dona, dados(nome="Batom Rosa"), produto_id, foto=None)
    assert servico.obter_foto(dona, produto_id) is None
    assert servico.listar(dona)[0][0].foto_miniatura is None


def test_migracao_preserva_conta_existente(tmp_path: Path) -> None:
    banco = tmp_path / "anterior.db"
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{banco.as_posix()}")
    command.upgrade(config, "2b0b5981a0ee")
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    dona_id = AuthService(fabrica).criar_usuario("clarice", "Clarice", "senha1234", "dono")
    engine.dispose()
    migrar(banco)
    assert list((tmp_path / "backups").glob("pre_migracao_*.db"))
    engine = criar_engine(banco)
    auth = AuthService(criar_fabrica(engine))
    with auth.fabrica() as sessao:
        auth.exigir_permissao(sessao, dona_id, "produtos.gerenciar")
    assert auth.autenticar("clarice", "senha1234") == dona_id
    engine.dispose()


def test_lucro_estimado_sem_vendas_e_apos_editar(ambiente) -> None:
    servico, _, dona, funcionario = ambiente
    produto_id = servico.salvar(dona, dados())
    produto = servico.listar(funcionario)[0][0]
    assert produto.lucro_bruto_unitario_centavos == 1356
    for preco, esperado in ((1234, 0), (1000, -234), (20000, 18766)):
        servico.salvar(dona, replace(dados(), preco_centavos=preco), produto_id)
        assert servico.listar(dona)[0][0].lucro_bruto_unitario_centavos == esperado


def test_previa_lucro_no_cadastro(ambiente, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from loja.ui.produtos import DialogoProduto

    app = QApplication.instance() or QApplication([])
    servico, _, dona, _ = ambiente
    dialogo = DialogoProduto(servico, dona)
    try:
        dialogo.custo.setText("12,50")
        dialogo.preco.setText("20,00")
        assert dialogo.lucro_bruto.text() == "R$ 7,50"
        dialogo.preco.setText("10,00")
        assert dialogo.lucro_bruto.text() == "-R$ 2,50 — preço abaixo do custo"
        dialogo.preco.setText("12,50")
        assert dialogo.lucro_bruto.text() == "R$ 0,00"
        for texto in ("", "12,", "20a"):
            dialogo.preco.setText(texto)
            assert dialogo.lucro_bruto.text() == "Informe custo e preço válidos."
        assert app is not None
    finally:
        dialogo.close()
