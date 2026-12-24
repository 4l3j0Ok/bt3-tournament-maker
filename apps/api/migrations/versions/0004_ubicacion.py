"""ubicación del torneo en el mapa

Revision ID: 0004
Revises: 0003
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("torneo", schema=None) as batch_op:
        batch_op.add_column(sa.Column("latitud", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("longitud", sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("torneo", schema=None) as batch_op:
        batch_op.drop_column("longitud")
        batch_op.drop_column("latitud")
