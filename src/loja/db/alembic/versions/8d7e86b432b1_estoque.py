"""Permissões de consulta e manutenção do estoque.

Revision ID: 8d7e86b432b1
Revises: 3a91d54f65bd
"""

from alembic import op

revision = "8d7e86b432b1"
down_revision = "3a91d54f65bd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO permissoes (codigo, nome) VALUES "
        "('estoque.consultar', 'Consultar estoque'), "
        "('estoque.gerenciar', 'Gerenciar estoque')"
    )
    op.execute(
        "INSERT INTO perfil_permissoes (perfil_id, permissao_id) "
        "SELECT p.id, x.id FROM perfis p, permissoes x "
        "WHERE p.codigo = 'dono' AND x.codigo IN ('estoque.consultar', 'estoque.gerenciar')"
    )
    op.execute(
        "INSERT INTO perfil_permissoes (perfil_id, permissao_id) "
        "SELECT p.id, x.id FROM perfis p, permissoes x "
        "WHERE p.codigo = 'funcionario' AND x.codigo = 'estoque.consultar'"
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM perfil_permissoes WHERE permissao_id IN "
        "(SELECT id FROM permissoes WHERE codigo LIKE 'estoque.%')"
    )
    op.execute("DELETE FROM permissoes WHERE codigo LIKE 'estoque.%'")
