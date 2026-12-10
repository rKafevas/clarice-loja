"""Restauração autorizada, segura e compatível com SQLite WAL."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from loja.db.session import criar_engine, criar_fabrica, migrar
from loja.services.auth import AuthService, PermissaoNegada
from loja.services.backup import BackupService
from loja.services.restauracao import RestauracaoService


def test_so_dona_prepara_e_restauracao_preserva_estado_anterior(tmp_path: Path) -> None:
    banco = tmp_path / "loja.db"
    migrar(banco)
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    dona = auth.criar_usuario("dona", "Dona", "senha1234", "dono")
    funcionario = auth.criar_usuario("func", "Funcionário", "senha5678", "funcionario", dona)
    restauracao = RestauracaoService(fabrica, auth, banco)
    backup = BackupService(banco)
    with fabrica.begin() as sessao:
        sessao.execute(text("INSERT INTO categorias (nome, nome_busca, ativo) VALUES ('Antes', 'antes', 1)"))
    origem = backup.criar(tmp_path / "copias", prefixo="diario")
    with fabrica.begin() as sessao:
        sessao.execute(text("INSERT INTO categorias (nome, nome_busca, ativo) VALUES ('Depois', 'depois', 1)"))
    assert restauracao.pode_restaurar(dona)
    assert not restauracao.pode_restaurar(funcionario)
    assert restauracao.listar(dona) == []
    with pytest.raises(PermissaoNegada):
        restauracao.listar(funcionario)
    with pytest.raises(PermissaoNegada):
        restauracao.preparar(funcionario, origem)
    assert restauracao.preparar(dona, origem)
    engine.dispose()
    seguranca = backup.restaurar(origem, tmp_path / "copias")
    assert seguranca is not None and seguranca.exists()
    with closing(sqlite3.connect(banco)) as conexao:
        nomes = [linha[0] for linha in conexao.execute("SELECT nome FROM categorias ORDER BY nome")]
        assert nomes == ["Antes"]
        assert conexao.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    with closing(sqlite3.connect(seguranca)) as conexao:
        nomes = [linha[0] for linha in conexao.execute("SELECT nome FROM categorias ORDER BY nome")]
        assert nomes == ["Antes", "Depois"]


def test_arquivo_invalido_nao_modifica_banco(tmp_path: Path) -> None:
    banco = tmp_path / "loja.db"
    migrar(banco)
    backup = BackupService(banco)
    invalido = tmp_path / "invalido.db"
    invalido.write_bytes(b"isto nao e sqlite")
    with pytest.raises(ValueError, match="inválido"):
        backup.restaurar(invalido)
    with pytest.raises(ValueError, match="banco em uso"):
        backup.verificar(banco)
    assert not list((tmp_path / "backups").glob("pre_restauracao_*.db"))
    with closing(sqlite3.connect(banco)) as conexao:
        assert conexao.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_outra_conexao_impede_troca_e_preserva_dados(tmp_path: Path) -> None:
    banco = tmp_path / "loja.db"
    migrar(banco)
    backup = BackupService(banco)
    origem = backup.criar(tmp_path / "backups")
    with closing(sqlite3.connect(banco)) as em_uso:
        assert em_uso.execute("SELECT count(*) FROM perfis").fetchone()[0] == 2
        with pytest.raises(RuntimeError, match="outras instâncias"):
            backup.restaurar(origem)
        assert em_uso.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert list((tmp_path / "backups").glob("pre_restauracao_*.db"))
    assert not list(tmp_path.glob("restauracao_*.db"))


def test_tela_aparece_apenas_para_dona(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from loja.services.caixa import CaixaService
    from loja.services.estoque import EstoqueService
    from loja.services.financeiro import FinanceiroService
    from loja.services.produtos import ProdutoService
    from loja.services.relatorios import RelatorioService
    from loja.services.vendas import VendaService
    from loja.ui.produtos import JanelaProdutos

    banco = tmp_path / "loja.db"
    migrar(banco)
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    dona = auth.criar_usuario("dona", "Dona", "senha1234", "dono")
    funcionario = auth.criar_usuario("func", "Funcionário", "senha5678", "funcionario", dona)
    app = QApplication.instance() or QApplication([])

    def janela(ator_id: int) -> JanelaProdutos:
        return JanelaProdutos(
            auth, ProdutoService(fabrica, auth), EstoqueService(fabrica, auth),
            CaixaService(fabrica, auth), VendaService(fabrica, auth),
            FinanceiroService(fabrica, auth), RelatorioService(fabrica, auth),
            RestauracaoService(fabrica, auth, banco), lambda _origem: None, ator_id,
        )

    tela_dona = janela(dona)
    tela_funcionario = janela(funcionario)
    assert tela_dona.painel_backup is not None
    assert tela_funcionario.painel_backup is None
    assert tela_dona.painel_funcionarios is not None
    assert tela_funcionario.painel_funcionarios is None
    tela_dona.close()
    tela_funcionario.close()
    engine.dispose()
    assert app is not None


def test_backup_de_versao_anterior_e_migrado_ao_reabrir(tmp_path: Path) -> None:
    banco = tmp_path / "loja.db"
    anterior = tmp_path / "anterior.db"
    migrar(banco)
    configuracao = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    configuracao.set_main_option("sqlalchemy.url", f"sqlite:///{anterior.as_posix()}")
    command.upgrade(configuracao, "e66a10c743d2")
    backup = BackupService(banco)
    assert backup.verificar(anterior) == "e66a10c743d2"
    backup.restaurar(anterior)
    migrar(banco)
    with closing(sqlite3.connect(banco)) as conexao:
        assert conexao.execute("SELECT version_num FROM schema_version").fetchone()[0] == "b6d9f8140c27"
