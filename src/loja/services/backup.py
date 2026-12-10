"""Cópia consistente e restauração de bancos SQLite locais."""

import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


class BackupService:
    def __init__(self, banco: Path) -> None:
        self.banco = banco

    def criar(self, pasta: Path, *, prefixo: str = "loja", retencao: int = 30) -> Path:
        if not self.banco.is_file():
            raise FileNotFoundError("Banco de dados não encontrado.")
        if retencao < 1:
            raise ValueError("A retenção deve ser positiva.")
        pasta.mkdir(parents=True, exist_ok=True)
        instante = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        destino = pasta / f"{prefixo}_{instante}.db"
        temporario = destino.with_suffix(".tmp")
        try:
            with (
                closing(sqlite3.connect(self.banco)) as origem,
                closing(sqlite3.connect(temporario)) as copia,
            ):
                origem.backup(copia)
                if copia.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError("A cópia falhou na verificação de integridade.")
            temporario.replace(destino)
        finally:
            temporario.unlink(missing_ok=True)
        copias = sorted(pasta.glob(f"{prefixo}_*.db"), reverse=True)
        for antiga in copias[retencao:]:
            antiga.unlink()
        return destino

    def verificar(self, origem: Path) -> str:
        if not origem.is_file():
            raise FileNotFoundError("Backup não encontrado.")
        if origem.resolve() == self.banco.resolve():
            raise ValueError("Escolha uma cópia de backup, não o banco em uso.")
        try:
            with closing(sqlite3.connect(origem.resolve().as_uri() + "?mode=ro", uri=True)) as conexao:
                if conexao.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Backup danificado.")
                tabela = conexao.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_version'"
                ).fetchone()
                if tabela is None:
                    raise ValueError("O arquivo não é um backup da Beauty Makeup.")
                linha = conexao.execute("SELECT version_num FROM schema_version").fetchone()
                revisao = str(linha[0]) if linha else ""
        except sqlite3.DatabaseError as erro:
            raise ValueError("Backup inválido ou danificado.") from erro
        configuracao = Config(str(Path(__file__).parents[3] / "alembic.ini"))
        revisoes = {item.revision for item in ScriptDirectory.from_config(configuracao).walk_revisions()}
        if revisao not in revisoes:
            raise ValueError("Versão do backup desconhecida ou mais recente que o aplicativo.")
        return revisao

    def restaurar(
        self, origem: Path, pasta_seguranca: Path | None = None, *, retencao: int = 30
    ) -> Path | None:
        self.verificar(origem)
        self.banco.parent.mkdir(parents=True, exist_ok=True)
        fd, nome_temporario = tempfile.mkstemp(
            prefix="restauracao_", suffix=".db", dir=self.banco.parent
        )
        os.close(fd)
        temporario = Path(nome_temporario)
        copia_seguranca = None
        try:
            with (
                closing(sqlite3.connect(origem.resolve().as_uri() + "?mode=ro", uri=True)) as fonte,
                closing(sqlite3.connect(temporario)) as destino,
            ):
                fonte.backup(destino)
                if destino.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError("A cópia para restauração falhou na verificação de integridade.")
                destino.execute("PRAGMA journal_mode=DELETE")
            self.verificar(temporario)
            if self.banco.exists():
                copia_seguranca = self.criar(
                    pasta_seguranca or self.banco.parent / "backups",
                    prefixo="pre_restauracao",
                    retencao=retencao,
                )
                # Fecha o WAL antes de trocar o arquivo principal. Outra instância aberta
                # impede a mudança de modo e, nesse caso, a restauração é cancelada.
                with closing(sqlite3.connect(self.banco, timeout=0)) as atual:
                    atual.execute("PRAGMA busy_timeout=0")
                    checkpoint = atual.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
                    if checkpoint and checkpoint[0] != 0:
                        raise RuntimeError("Feche as outras instâncias da loja antes de restaurar.")
                    modo = atual.execute("PRAGMA journal_mode=DELETE").fetchone()[0]
                    if modo.lower() != "delete":
                        raise RuntimeError("Não foi possível fechar o banco em uso.")
            try:
                temporario.replace(self.banco)
            except PermissionError as erro:
                raise RuntimeError(
                    "Feche as outras instâncias da loja antes de restaurar."
                ) from erro
            return copia_seguranca
        finally:
            temporario.unlink(missing_ok=True)
