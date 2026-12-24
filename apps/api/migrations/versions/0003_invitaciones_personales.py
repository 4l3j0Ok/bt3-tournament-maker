"""invitaciones personales: destinatario, respuesta y vínculo con jugador e inscripción

Las invitaciones que ya existían (enlaces genéricos) pasan a ser invitaciones pendientes para «Invitado».

Revision ID: 0003
Revises: 0002
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

import app.db

revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("invitacion", schema=None) as batch_op:
        batch_op.add_column(sa.Column("destinatario", sa.String(length=60), nullable=False, server_default="Invitado"))
        batch_op.add_column(sa.Column("jugador_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("respuesta", sa.String(length=10), nullable=False, server_default="pendiente"))
        batch_op.add_column(sa.Column("respondida", app.db.FechaUTC(), nullable=True))
        batch_op.add_column(sa.Column("motivo", sa.String(length=200), nullable=True))
        batch_op.add_column(sa.Column("inscripcion_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key("fk_invitacion_jugador", "jugador", ["jugador_id"], ["id"], ondelete="SET NULL")
        batch_op.create_foreign_key(
            "fk_invitacion_inscripcion", "inscripcion", ["inscripcion_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("invitacion", schema=None) as batch_op:
        batch_op.drop_constraint("fk_invitacion_inscripcion", type_="foreignkey")
        batch_op.drop_constraint("fk_invitacion_jugador", type_="foreignkey")
        batch_op.drop_column("inscripcion_id")
        batch_op.drop_column("motivo")
        batch_op.drop_column("respondida")
        batch_op.drop_column("respuesta")
        batch_op.drop_column("jugador_id")
        batch_op.drop_column("destinatario")
