"""Consultas de saldo e histórico sem alteração direta de estoque."""

from typing import cast

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from loja.db.models import Fornecedor, ItemCompra, MovimentacaoEstoque, Produto, Usuario
from loja.domain.estoque import FornecedorResumo, MovimentoResumo, SaldoProduto
from loja.domain.produto import texto_busca


class EstoqueRepository:
    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def saldo(self, produto_id: int) -> int:
        valor = self.sessao.scalar(
            select(func.coalesce(func.sum(MovimentacaoEstoque.quantidade), 0)).where(
                MovimentacaoEstoque.produto_id == produto_id
            )
        )
        return int(valor or 0)

    def listar_saldos(
        self, busca: str, incluir_inativos: bool, limite: int = 200
    ) -> tuple[list[SaldoProduto], bool]:
        saldos = (
            select(
                MovimentacaoEstoque.produto_id.label("produto_id"),
                func.sum(MovimentacaoEstoque.quantidade).label("saldo"),
            )
            .group_by(MovimentacaoEstoque.produto_id)
            .subquery()
        )
        consulta = (
            select(Produto, func.coalesce(saldos.c.saldo, 0))
            .outerjoin(saldos, saldos.c.produto_id == Produto.id)
            .order_by(Produto.nome_busca, Produto.id)
        )
        if not incluir_inativos:
            consulta = consulta.where(Produto.ativo == 1)
        termo = texto_busca(busca)
        if termo:
            consulta = consulta.where(
                or_(
                    Produto.nome_busca.contains(termo, autoescape=True),
                    Produto.sku.contains(busca.strip().upper(), autoescape=True),
                )
            )
        linhas = cast(
            list[tuple[Produto, int]],
            self.sessao.execute(consulta.limit(limite + 1)).all(),
        )
        return [
            SaldoProduto(
                id=produto.id,
                nome=produto.nome,
                sku=produto.sku,
                saldo=int(saldo),
                minimo=produto.estoque_minimo,
                custo_centavos=produto.custo_atual_centavos,
                ativo=bool(produto.ativo),
            )
            for produto, saldo in linhas[:limite]
        ], len(linhas) > limite

    def historico(
        self, produto_id: int, antes_id: int | None = None, limite: int = 200
    ) -> tuple[list[MovimentoResumo], bool]:
        consulta = (
            select(MovimentacaoEstoque, Usuario.nome, ItemCompra.compra_id)
            .join(Usuario, Usuario.id == MovimentacaoEstoque.usuario_id)
            .outerjoin(ItemCompra, ItemCompra.id == MovimentacaoEstoque.item_compra_id)
            .where(MovimentacaoEstoque.produto_id == produto_id)
            .order_by(MovimentacaoEstoque.id.desc())
        )
        if antes_id is not None:
            consulta = consulta.where(MovimentacaoEstoque.id < antes_id)
        linhas = self.sessao.execute(consulta.limit(limite + 1)).all()
        movimentos = [
            MovimentoResumo(
                id=movimento.id,
                data_hora=movimento.data_hora,
                tipo=movimento.tipo,
                quantidade=movimento.quantidade,
                motivo=movimento.motivo,
                usuario=nome,
                referencia=(f"Compra #{compra_id}" if compra_id else ""),
            )
            for movimento, nome, compra_id in linhas[:limite]
        ]
        return movimentos, len(linhas) > limite

    def fornecedores(self) -> list[FornecedorResumo]:
        consulta = select(Fornecedor).where(Fornecedor.ativo == 1).order_by(Fornecedor.nome_busca)
        return [
            FornecedorResumo(id=item.id, nome=item.nome) for item in self.sessao.scalars(consulta)
        ]
