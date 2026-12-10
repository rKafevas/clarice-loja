"""Conexões locais, integridade e migrações."""

import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker


def criar_engine(caminho: Path) -> Engine:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{caminho.as_posix()}", connect_args={"timeout": 30})

    @event.listens_for(engine, "connect")
    def configurar_sqlite(dbapi_connection: object, _connection_record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.close()

    return engine


def verificar_integridade(engine: Engine) -> None:
    with engine.connect() as conexao:
        resultado: str = conexao.exec_driver_sql("PRAGMA integrity_check").scalar_one()
        if resultado != "ok":
            raise RuntimeError(f"Falha na integridade do banco: {resultado}")


def migrar(caminho: Path) -> None:
    from loja.services.backup import BackupService

    configuracao = Config(str(Path(__file__).parents[3] / "alembic.ini"))
    configuracao.set_main_option("sqlalchemy.url", f"sqlite:///{caminho.as_posix()}")
    revisao_atual = None
    if caminho.exists():
        with sqlite3.connect(caminho) as conexao:
            tabela = conexao.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_version'"
            ).fetchone()
            if tabela:
                linha = conexao.execute("SELECT version_num FROM schema_version").fetchone()
                revisao_atual = linha[0] if linha else None
        if revisao_atual != ScriptDirectory.from_config(configuracao).get_current_head():
            BackupService(caminho).criar(caminho.parent / "backups", prefixo="pre_migracao")
    command.upgrade(configuracao, "head")


def criar_fabrica(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
