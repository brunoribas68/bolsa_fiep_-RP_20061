"""amostras de campo (ensaios sem resultado) e tinta da coleta

Revision ID: r002
Revises: r001
"""
import sqlalchemy as sa
from alembic import op

revision = 'r002'
down_revision = 'r001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('coletas') as b:
        b.add_column(sa.Column('tinta', sa.String(length=120), nullable=True))
    with op.batch_alter_table('ensaios') as b:
        b.drop_constraint(op.f('ck_ensaios_tipo'), type_='check')
        b.create_check_constraint(op.f('ck_ensaios_tipo'), "tipo IN ('branco', 'rna', 'amostra')")


def downgrade() -> None:
    op.execute("DELETE FROM ensaios WHERE tipo = 'amostra'")
    with op.batch_alter_table('ensaios') as b:
        b.drop_constraint(op.f('ck_ensaios_tipo'), type_='check')
        b.create_check_constraint(op.f('ck_ensaios_tipo'), "tipo IN ('branco', 'rna')")
    with op.batch_alter_table('coletas') as b:
        b.drop_column('tinta')
