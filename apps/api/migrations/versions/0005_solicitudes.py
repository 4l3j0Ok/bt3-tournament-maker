"""Solicitudes públicas pendientes de revisión."""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "solicitud",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("torneo_id", sa.Integer(), sa.ForeignKey("torneo.id", ondelete="CASCADE"), nullable=False),
        sa.Column("apodo", sa.String(60), nullable=False),
        sa.Column("contacto", sa.String(120), nullable=False),
        sa.Column("origen", sa.String(600), nullable=False),
        sa.Column("bio", sa.Text()),
        sa.Column("personaje_id", sa.Integer(), sa.ForeignKey("personaje.id", ondelete="SET NULL")),
        sa.Column("foto_id", sa.Integer(), sa.ForeignKey("media.id", ondelete="SET NULL")),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("creada", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_solicitud_torneo_id", "solicitud", ["torneo_id"])


def downgrade():
    op.drop_index("ix_solicitud_torneo_id", table_name="solicitud")
    op.drop_table("solicitud")
