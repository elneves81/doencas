"""add doencas and planos_formulario

Revision ID: 48fac6409644
Revises: 
Create Date: 2026-03-19 11:55:19.868445

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


# revision identifiers, used by Alembic.
revision = '48fac6409644'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = inspect(bind)
    cols = {c["name"] for c in insp.get_columns("unidades_saude")}
    if "ip_origem" in cols:
        with op.batch_alter_table('unidades_saude', schema=None) as batch_op:
            batch_op.drop_column('ip_origem')


def downgrade():
    bind = op.get_bind()
    insp = inspect(bind)
    cols = {c["name"] for c in insp.get_columns("unidades_saude")}
    if "ip_origem" not in cols:
        with op.batch_alter_table('unidades_saude', schema=None) as batch_op:
            batch_op.add_column(sa.Column('ip_origem', sa.VARCHAR(length=45), nullable=True))
