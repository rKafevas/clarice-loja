"""Consultas do agregado produto."""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from loja.db.models import Categoria, Produto
from loja.domain.produto import CategoriaResumo, ProdutoResumo, texto_busca


class ProdutoRepository:
    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def por_id(self, produto_id: int) -> Produto | None:
        return self.sessao.get(Produto, produto_id)

    def listar(
        self, busca: str, incluir_inativos: bool, limite: int = 200
    ) -> tuple[list[ProdutoResumo], bool]:
        consulta = (
            select(Produto, Categoria.nome, Produto.foto_miniatura)
            .outerjoin(Categoria)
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
                    Produto.codigo_barras == busca.strip(),
                )
            )
        linhas = self.sessao.execute(consulta.limit(limite + 1)).all()
        resultados = [
            ProdutoResumo(
                id=produto.id,
                nome=produto.nome,
                sku=produto.sku,
                codigo_barras=produto.codigo_barras,
                categoria_id=produto.categoria_id,
                categoria=categoria or "",
                custo_centavos=produto.custo_atual_centavos,
                preco_centavos=produto.preco_venda_centavos,
                estoque_minimo=produto.estoque_minimo,
                ativo=bool(produto.ativo),
                foto_miniatura=miniatura,
            )
            for produto, categoria, miniatura in linhas[:limite]
        ]
        return resultados, len(linhas) > limite

    def categorias(self) -> list[CategoriaResumo]:
        consulta = select(Categoria).where(Categoria.ativo == 1).order_by(Categoria.nome_busca)
        return [
            CategoriaResumo(id=item.id, nome=item.nome) for item in self.sessao.scalars(consulta)
        ]
