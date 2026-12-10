"""Consulta do caixa e categorias de transferências internas.

Revision ID: c04e9a2b7f31
Revises: 8d7e86b432b1
"""

from alembic import op

revision = "c04e9a2b7f31"
down_revision = "8d7e86b432b1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO permissoes (codigo, nome) VALUES ('caixa.consultar', 'Consultar caixa')"
    )
    op.execute(
        "INSERT INTO perfil_permissoes (perfil_id, permissao_id) "
        "SELECT p.id, x.id FROM perfis p, permissoes x "
        "WHERE p.codigo IN ('dono', 'funcionario') AND x.codigo = 'caixa.consultar'"
    )
    op.execute(
        "INSERT INTO categorias_financeiras (codigo, nome, direcao, ativo) VALUES "
        "('sangria', 'Sangria de caixa', 'saida', 1), "
        "('suprimento', 'Suprimento de caixa', 'entrada', 1)"
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM perfil_permissoes WHERE permissao_id IN "
        "(SELECT id FROM permissoes WHERE codigo = 'caixa.consultar')"
    )
    op.execute("DELETE FROM permissoes WHERE codigo = 'caixa.consultar'")
    op.execute("DELETE FROM categorias_financeiras WHERE codigo IN ('sangria', 'suprimento')")
