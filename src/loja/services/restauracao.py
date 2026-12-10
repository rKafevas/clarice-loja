"""Autorização e seleção de backups para a restauração pela interface."""

from collections.abc import Callable
from pathlib import Path

from sqlalchemy.orm import Session

from loja.db.models import Configuracao
from loja.services.auth import AuthService, PermissaoNegada
from loja.services.backup import BackupService


class RestauracaoService:
    def __init__(self, fabrica: Callable[[], Session], auth: AuthService, banco: Path) -> None:
        self.fabrica = fabrica
        self.auth = auth
        self.banco = banco
        self.backup = BackupService(banco)

    def pode_restaurar(self, ator_id: int) -> bool:
        with self.fabrica() as sessao:
            try:
                self.auth.exigir_permissao(sessao, ator_id, "backup.restaurar")
            except PermissaoNegada:
                return False
            return True

    def pasta_backup(self, ator_id: int) -> Path:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "backup.restaurar")
            configuracao = sessao.get(Configuracao, 1)
            return (
                Path(configuracao.pasta_backup)
                if configuracao and configuracao.pasta_backup
                else self.banco.parent / "backups"
            )

    def listar(self, ator_id: int) -> list[Path]:
        pasta = self.pasta_backup(ator_id)
        if not pasta.is_dir():
            return []
        return sorted(
            (item for item in pasta.glob("*.db") if item.is_file()),
            key=lambda item: item.stat().st_mtime,
            reverse=True,
        )[:200]

    def preparar(self, ator_id: int, origem: Path) -> str:
        with self.fabrica() as sessao:
            self.auth.exigir_permissao(sessao, ator_id, "backup.restaurar")
        return self.backup.verificar(origem)
