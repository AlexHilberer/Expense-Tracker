"""upload stage and added_by

Revision ID: 7c1d2e3f4a5b
Revises: 49e3bbb9c0ba
Create Date: 2026-12-10 09:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '7c1d2e3f4a5b'
down_revision: Union[str, Sequence[str], None] = '49e3bbb9c0ba'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # existing uploads are finished; new ones get 'queued' from the model default
    op.add_column('uploads', sa.Column('stage', sa.String(length=20), nullable=False, server_default='done'))
    for table in ('uploads', 'receipts'):
        op.add_column(table, sa.Column('added_by_sub', sa.String(length=200), nullable=True))
        op.add_column(table, sa.Column('added_by_name', sa.String(length=200), nullable=True))


def downgrade() -> None:
    for table in ('uploads', 'receipts'):
        op.drop_column(table, 'added_by_name')
        op.drop_column(table, 'added_by_sub')
    op.drop_column('uploads', 'stage')
