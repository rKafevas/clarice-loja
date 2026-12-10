"""Consultas de usuários."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from loja.db.models import Usuario


class UsuarioRepository:
    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def por_login(self, login_normalizado: str) -> Usuario | None:
        return self.sessao.scalar(
            select(Usuario).where(Usuario.login_normalizado == login_normalizado)
        )

    def por_id(self, usuario_id: int) -> Usuario | None:
        return self.sessao.get(Usuario, usuario_id)
