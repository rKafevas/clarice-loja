"""Permissões e categorias para lançamentos financeiros manuais.

Revision ID: f0c72d918a55
Revises: e66a10c743d2
"""

from alembic import op

revision = "f0c72d918a55"
down_revision = "e66a10c743d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO permissoes (codigo, nome) VALUES "
        "('financeiro.consultar', 'Consultar financeiro'), "
        "('financeiro.gerenciar', 'Gerenciar financeiro')"
    )
    op.execute(
        "INSERT INTO perfil_permissoes (perfil_id, permissao_id) "
        "SELECT p.id, x.id FROM perfis p, permissoes x "
        "WHERE p.codigo = 'dono' AND x.codigo IN ('financeiro.consultar', 'financeiro.gerenciar')"
    )
    op.execute(
        "INSERT INTO categorias_financeiras (codigo, nome, direcao, ativo) VALUES "
        "('outras_entradas', 'Outras entradas', 'entrada', 1), "
        "('outras_saidas', 'Outras saídas', 'saida', 1)"
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM perfil_permissoes WHERE permissao_id IN "
        "(SELECT id FROM permissoes WHERE codigo LIKE 'financeiro.%')"
    )
    op.execute("DELETE FROM permissoes WHERE codigo LIKE 'financeiro.%'")
    op.execute(
        "DELETE FROM categorias_financeiras WHERE codigo IN ('outras_entradas', 'outras_saidas')"
    )
