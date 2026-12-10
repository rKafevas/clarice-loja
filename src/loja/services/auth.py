"""Autenticação e autorização por perfil e permissão."""

import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from loja.db.models import Perfil, PerfilPermissao, Permissao, Usuario
from loja.repositories.usuarios import UsuarioRepository
from loja.services.auditoria import AuditoriaService
from loja.utils.tempo import agora_utc


class CredenciaisInvalidas(ValueError):
    pass


class PermissaoNegada(PermissionError):
    pass


@dataclass(frozen=True)
class FuncionarioResumo:
    id: int
    login: str
    nome: str
    ativo: bool


def normalizar_login(login: str) -> str:
    return unicodedata.normalize("NFKC", login.strip()).casefold()


class AuthService:
    def __init__(self, fabrica: Callable[[], Session]) -> None:
        self.fabrica = fabrica
        self.hasher = PasswordHasher()
        self.auditoria = AuditoriaService()

    def criar_usuario(
        self, login: str, nome: str, senha: str, perfil_codigo: str, ator_id: int | None = None
    ) -> int:
        if not login.strip():
            raise ValueError("O login não pode ficar vazio.")
        if not nome.strip():
            raise ValueError("O nome não pode ficar vazio.")
        if len(senha) < 8:
            raise ValueError("A senha precisa ter pelo menos 8 caracteres.")
        try:
            return self._criar_usuario(login, nome, senha, perfil_codigo, ator_id)
        except IntegrityError as erro:
            raise ValueError("Este login já está em uso.") from erro

    def _criar_usuario(
        self, login: str, nome: str, senha: str, perfil_codigo: str, ator_id: int | None
    ) -> int:
        with self.fabrica() as sessao, sessao.begin():
            if ator_id is None:
                if (
                    sessao.scalar(select(Usuario.id).limit(1)) is not None
                    or perfil_codigo != "dono"
                ):
                    raise PermissaoNegada("O primeiro usuário deve ser a dona.")
            else:
                self.exigir_permissao(sessao, ator_id, "usuarios.gerenciar")
            perfil = sessao.scalar(select(Perfil).where(Perfil.codigo == perfil_codigo))
            if perfil is None:
                raise ValueError("Perfil desconhecido.")
            instante = agora_utc()
            usuario = Usuario(
                login=login.strip(),
                login_normalizado=normalizar_login(login),
                nome=nome.strip(),
                senha_hash=self.hasher.hash(senha),
                perfil_id=perfil.id,
                ativo=1,
                criado_em=instante,
                alterado_em=instante,
            )
            sessao.add(usuario)
            sessao.flush()
            self.auditoria.registrar(
                sessao,
                usuario_id=ator_id,
                entidade="usuarios",
                entidade_id=usuario.id,
                acao="criar",
                depois={"login": usuario.login, "perfil": perfil_codigo},
            )
            return usuario.id

    def pode_gerenciar(self, ator_id: int) -> bool:
        with self.fabrica() as sessao:
            try:
                self.exigir_permissao(sessao, ator_id, "usuarios.gerenciar")
            except PermissaoNegada:
                return False
            return True

    def listar_funcionarios(self, ator_id: int) -> list[FuncionarioResumo]:
        with self.fabrica() as sessao:
            self.exigir_permissao(sessao, ator_id, "usuarios.gerenciar")
            usuarios = sessao.scalars(
                select(Usuario)
                .join(Perfil)
                .where(Perfil.codigo == "funcionario")
                .order_by(Usuario.nome)
            ).all()
            return [FuncionarioResumo(u.id, u.login, u.nome, bool(u.ativo)) for u in usuarios]

    def atualizar_funcionario(
        self,
        ator_id: int,
        funcionario_id: int,
        *,
        nome: str | None = None,
        senha: str | None = None,
        ativo: bool | None = None,
    ) -> None:
        if nome is not None and not nome.strip():
            raise ValueError("O nome não pode ficar vazio.")
        if senha is not None and len(senha) < 8:
            raise ValueError("A senha precisa ter pelo menos 8 caracteres.")
        with self.fabrica() as sessao, sessao.begin():
            self.exigir_permissao(sessao, ator_id, "usuarios.gerenciar")
            usuario = sessao.get(Usuario, funcionario_id)
            perfil = sessao.get(Perfil, usuario.perfil_id) if usuario is not None else None
            if usuario is None or perfil is None or perfil.codigo != "funcionario":
                raise ValueError("Funcionário não encontrado.")
            antes = {"nome": usuario.nome, "ativo": bool(usuario.ativo)}
            if nome is not None:
                usuario.nome = nome.strip()
            if senha is not None:
                usuario.senha_hash = self.hasher.hash(senha)
            if ativo is not None:
                usuario.ativo = int(ativo)
            usuario.alterado_em = agora_utc()
            self.auditoria.registrar(
                sessao,
                usuario_id=ator_id,
                entidade="usuarios",
                entidade_id=funcionario_id,
                acao="atualizar",
                antes=antes,
                depois={
                    "nome": usuario.nome,
                    "ativo": bool(usuario.ativo),
                    "senha_alterada": senha is not None,
                },
            )

    def autenticar(self, login: str, senha: str) -> int:
        with self.fabrica() as sessao, sessao.begin():
            usuario = UsuarioRepository(sessao).por_login(normalizar_login(login))
            valido = False
            if usuario and usuario.ativo:
                try:
                    valido = self.hasher.verify(usuario.senha_hash, senha)
                except (VerificationError, InvalidHashError):
                    pass
            self.auditoria.registrar(
                sessao,
                usuario_id=usuario.id if usuario else None,
                entidade="usuarios",
                entidade_id=usuario.id if usuario else None,
                acao="login" if valido else "login_falhou",
            )
            if not valido or usuario is None:
                # O log da falha precisa ser confirmado antes de lançar a exceção.
                erro = CredenciaisInvalidas("Usuário ou senha inválidos.")
            else:
                erro = None
                usuario_id = usuario.id
        if erro:
            raise erro
        return usuario_id

    def exigir_permissao(self, sessao: Session, usuario_id: int, codigo: str) -> None:
        usuario = UsuarioRepository(sessao).por_id(usuario_id)
        if usuario is None or not usuario.ativo:
            raise PermissaoNegada("Usuário inativo ou inexistente.")
        permitido = sessao.scalar(
            select(Permissao.id)
            .join(PerfilPermissao)
            .where(PerfilPermissao.perfil_id == usuario.perfil_id, Permissao.codigo == codigo)
        )
        if permitido is None:
            raise PermissaoNegada("Você não tem permissão para esta operação.")
