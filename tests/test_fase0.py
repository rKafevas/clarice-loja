"""Fluxos essenciais da primeira migração e dos serviços iniciais."""

import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from loja.db.models import Auditoria, Caixa, Configuracao, Perfil, Usuario
from loja.db.session import criar_engine, criar_fabrica, migrar, verificar_integridade
from loja.main import criar_primeira_conta
from loja.services.auth import AuthService, CredenciaisInvalidas, PermissaoNegada
from loja.services.backup import BackupService


@pytest.fixture
def banco(tmp_path: Path) -> Path:
    caminho = tmp_path / "loja.db"
    migrar(caminho)
    return caminho


def test_migracao_e_permissoes(banco: Path) -> None:
    engine = criar_engine(banco)
    verificar_integridade(engine)
    fabrica = criar_fabrica(engine)
    with fabrica() as sessao:
        assert sessao.scalar(select(Configuracao).where(Configuracao.id == 1))
        assert len(sessao.scalars(select(Perfil)).all()) == 2
    with sqlite3.connect(banco) as conexao:
        assert conexao.execute("SELECT version_num FROM schema_version").fetchone()[0]
    engine.dispose()


def test_login_auditoria_e_autorizacao(banco: Path) -> None:
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    auth = AuthService(fabrica)
    dona_id = auth.criar_usuario("Dona", "Dona", "segredo123", "dono")
    funcionario_id = auth.criar_usuario("Ana", "Ana", "segredo456", "funcionario", dona_id)
    assert auth.autenticar(" dona ", "segredo123") == dona_id
    with pytest.raises(CredenciaisInvalidas):
        auth.autenticar("Ana", "errada")
    with fabrica() as sessao:
        auth.exigir_permissao(sessao, funcionario_id, "vendas.finalizar")
        auth.exigir_permissao(sessao, funcionario_id, "pagamentos.receber")
        with pytest.raises(PermissaoNegada):
            auth.exigir_permissao(sessao, funcionario_id, "caixa.fechar")
        assert len(sessao.scalars(select(Auditoria)).all()) == 4
        assert sessao.scalar(select(Usuario).where(Usuario.id == funcionario_id))
    with sqlite3.connect(banco) as conexao:
        with pytest.raises(sqlite3.IntegrityError):
            conexao.execute("DELETE FROM auditoria")
    engine.dispose()


def test_dona_administra_funcionarios(banco: Path) -> None:
    engine = criar_engine(banco)
    auth = AuthService(criar_fabrica(engine))
    dona = auth.criar_usuario("dona", "Dona", "senha1234", "dono")
    funcionario = auth.criar_usuario("ana", "Ana", "senha5678", "funcionario", dona)
    with pytest.raises(ValueError, match="login já está em uso"):
        auth.criar_usuario("ANA", "Outra", "senha5678", "funcionario", dona)
    with pytest.raises(PermissaoNegada):
        auth.listar_funcionarios(funcionario)
    with pytest.raises(PermissaoNegada):
        auth.atualizar_funcionario(funcionario, funcionario, ativo=False)
    with pytest.raises(ValueError, match="Funcionário não encontrado"):
        auth.atualizar_funcionario(dona, dona, ativo=False)
    assert auth.listar_funcionarios(dona)[0].nome == "Ana"
    auth.atualizar_funcionario(dona, funcionario, nome="Ana Silva", senha="nova12345", ativo=False)
    assert auth.listar_funcionarios(dona)[0].nome == "Ana Silva"
    with pytest.raises(CredenciaisInvalidas):
        auth.autenticar("ana", "nova12345")
    auth.atualizar_funcionario(dona, funcionario, ativo=True)
    assert auth.autenticar("ana", "nova12345") == funcionario
    engine.dispose()


def test_cadastro_inicial_repete_senha_curta(
    banco: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    engine = criar_engine(banco)
    auth = AuthService(criar_fabrica(engine))
    respostas = iter(["clarice", "Clarice"])
    senhas = iter(["curta", "senha1234"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(respostas))
    monkeypatch.setattr("loja.main.getpass.getpass", lambda _prompt: next(senhas))
    criar_primeira_conta(auth)
    assert "A senha recebida tem 5 caracteres" in capsys.readouterr().out
    assert auth.autenticar("clarice", "senha1234") > 0
    engine.dispose()


def test_um_caixa_aberto_por_vez(banco: Path) -> None:
    engine = criar_engine(banco)
    fabrica = criar_fabrica(engine)
    dona_id = AuthService(fabrica).criar_usuario("dona", "Dona", "segredo123", "dono")
    with fabrica.begin() as sessao:
        sessao.add(
            Caixa(aberto_por_id=dona_id, aberto_em="2026-11-16T10:00:00Z", valor_inicial_centavos=0)
        )
    with pytest.raises(IntegrityError):
        with fabrica.begin() as sessao:
            sessao.add(
                Caixa(
                    aberto_por_id=dona_id,
                    aberto_em="2026-11-16T11:00:00Z",
                    valor_inicial_centavos=0,
                )
            )
    engine.dispose()


def test_backup_consistente_e_retencao(banco: Path, tmp_path: Path) -> None:
    backup = BackupService(banco)
    pasta = tmp_path / "copias"
    primeira = backup.criar(pasta, retencao=1)
    segunda = backup.criar(pasta, retencao=1)
    assert not primeira.exists()
    with sqlite3.connect(segunda) as conexao:
        assert conexao.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conexao.execute("SELECT count(*) FROM perfis").fetchone()[0] == 2
    with sqlite3.connect(banco) as conexao:
        conexao.execute(
            "INSERT INTO categorias (nome, nome_busca, ativo) VALUES ('Teste', 'teste', 1)"
        )
    conexao.close()
    backup.restaurar(segunda)
    with sqlite3.connect(banco) as conexao:
        assert conexao.execute("SELECT count(*) FROM categorias").fetchone()[0] == 0
