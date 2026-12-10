"""Chave única para evitar finalização repetida de venda.

Revision ID: b6d9f8140c27
Revises: a71f50c6d932
"""

import sqlalchemy as sa
from alembic import op

revision = "b6d9f8140c27"
down_revision = "a71f50c6d932"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("vendas", sa.Column("chave_finalizacao", sa.String(64), nullable=True))
    op.add_column("vendas", sa.Column("assinatura_finalizacao", sa.String(64), nullable=True))
    op.create_index("uq_vendas_chave_finalizacao", "vendas", ["chave_finalizacao"], unique=True)


def downgrade() -> None:
    op.drop_index("uq_vendas_chave_finalizacao", table_name="vendas")
    op.drop_column("vendas", "assinatura_finalizacao")
    op.drop_column("vendas", "chave_finalizacao")
