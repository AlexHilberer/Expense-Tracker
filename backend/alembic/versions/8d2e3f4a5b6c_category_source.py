"""category source, confirmed, created_by_name

Revision ID: 8d2e3f4a5b6c
Revises: 7c1d2e3f4a5b
Create Date: 2026-12-10 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '8d2e3f4a5b6c'
down_revision: Union[str, Sequence[str], None] = '7c1d2e3f4a5b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('categories', sa.Column('source', sa.String(length=20), server_default='yaml', nullable=False))
    op.add_column('categories', sa.Column('confirmed', sa.Boolean(), server_default='true', nullable=False))
    op.add_column('categories', sa.Column('created_by_name', sa.String(length=200), nullable=True))


def downgrade() -> None:
    op.drop_column('categories', 'created_by_name')
    op.drop_column('categories', 'confirmed')
    op.drop_column('categories', 'source')
