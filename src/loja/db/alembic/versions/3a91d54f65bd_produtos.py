"""Permissão de manutenção de produtos.

Revision ID: 3a91d54f65bd
Revises: 2b0b5981a0ee
"""

from alembic import op

revision = "3a91d54f65bd"
down_revision = "2b0b5981a0ee"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO permissoes (codigo, nome) VALUES ('produtos.gerenciar', 'Gerenciar produtos')"
    )
    op.execute(
        "INSERT INTO perfil_permissoes (perfil_id, permissao_id) "
        "SELECT p.id, x.id FROM perfis p, permissoes x "
        "WHERE p.codigo = 'dono' AND x.codigo = 'produtos.gerenciar'"
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM perfil_permissoes WHERE permissao_id IN "
        "(SELECT id FROM permissoes WHERE codigo = 'produtos.gerenciar')"
    )
    op.execute("DELETE FROM permissoes WHERE codigo = 'produtos.gerenciar'")
