"""Fotos e miniaturas dos produtos.

Revision ID: a71f50c6d932
Revises: f0c72d918a55
"""

import sqlalchemy as sa
from alembic import op

revision = "a71f50c6d932"
down_revision = "f0c72d918a55"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("produtos", sa.Column("foto", sa.LargeBinary(), nullable=True))
    op.add_column("produtos", sa.Column("foto_miniatura", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    op.drop_column("produtos", "foto_miniatura")
    op.drop_column("produtos", "foto")
