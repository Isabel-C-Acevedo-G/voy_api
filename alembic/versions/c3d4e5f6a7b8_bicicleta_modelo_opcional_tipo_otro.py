"""bicicleta: modelo opcional y tipo_otro

Revision ID: c3d4e5f6a7b8
Revises: a1b2c3d4e5f6
Create Date: 2026-12-09 16:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("bicicletas", schema=None) as batch_op:
        batch_op.add_column(sa.Column("tipo_otro", sa.String(length=50), nullable=True))
        batch_op.alter_column(
            "modelo",
            existing_type=sa.String(length=50),
            nullable=True,
        )


def downgrade() -> None:
    with op.batch_alter_table("bicicletas", schema=None) as batch_op:
        batch_op.alter_column(
            "modelo",
            existing_type=sa.String(length=50),
            nullable=False,
        )
        batch_op.drop_column("tipo_otro")
