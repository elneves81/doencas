"""add plano_id cidade unidade to avaliacoes

Revision ID: 48123c195983
Revises: 48fac6409644
Create Date: 2026-03-19 12:16:13.394656

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


# revision identifiers, used by Alembic.
revision = '48123c195983'
down_revision = '48fac6409644'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = inspect(bind)
    cols = {c["name"] for c in insp.get_columns("avaliacoes_doencas")}

    if "plano_id" not in cols:
        op.add_column("avaliacoes_doencas", sa.Column("plano_id", sa.Integer(), nullable=True))
    if "cidade" not in cols:
        op.add_column("avaliacoes_doencas", sa.Column("cidade", sa.String(length=100), nullable=True))
    if "unidade_saude_form" not in cols:
        op.add_column("avaliacoes_doencas", sa.Column("unidade_saude_form", sa.String(length=300), nullable=True))

    # SQLite nao suporta add FK via ALTER TABLE de forma portavel.
    if bind.dialect.name != "sqlite":
        fk_names = {fk.get("name") for fk in insp.get_foreign_keys("avaliacoes_doencas")}
        if "fk_avaliacoes_doencas_plano_id" not in fk_names:
            op.create_foreign_key(
                "fk_avaliacoes_doencas_plano_id",
                "avaliacoes_doencas",
                "planos_formulario",
                ["plano_id"],
                ["id"],
            )


def downgrade():
    bind = op.get_bind()
    insp = inspect(bind)
    cols = {c["name"] for c in insp.get_columns("avaliacoes_doencas")}

    if bind.dialect.name != "sqlite":
        fk_names = {fk.get("name") for fk in insp.get_foreign_keys("avaliacoes_doencas")}
        if "fk_avaliacoes_doencas_plano_id" in fk_names:
            op.drop_constraint("fk_avaliacoes_doencas_plano_id", "avaliacoes_doencas", type_="foreignkey")

    if "unidade_saude_form" in cols:
        op.drop_column("avaliacoes_doencas", "unidade_saude_form")
    if "cidade" in cols:
        op.drop_column("avaliacoes_doencas", "cidade")
    if "plano_id" in cols:
        op.drop_column("avaliacoes_doencas", "plano_id")
