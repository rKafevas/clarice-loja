"""Categorias financeiras de venda e estorno.

Revision ID: e66a10c743d2
Revises: c04e9a2b7f31
"""

from alembic import op

revision = "e66a10c743d2"
down_revision = "c04e9a2b7f31"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO categorias_financeiras (codigo, nome, direcao, ativo) VALUES "
        "('venda', 'Venda', 'entrada', 1), "
        "('estorno_venda', 'Estorno de venda', 'saida', 1)"
    )


def downgrade() -> None:
    op.execute("DELETE FROM categorias_financeiras WHERE codigo IN ('venda', 'estorno_venda')")
