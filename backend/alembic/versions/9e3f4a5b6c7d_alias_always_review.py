"""alias always_review

Revision ID: 9e3f4a5b6c7d
Revises: 8d2e3f4a5b6c
Create Date: 2026-12-10 15:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '9e3f4a5b6c7d'
down_revision: Union[str, Sequence[str], None] = '8d2e3f4a5b6c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('product_aliases', sa.Column('always_review', sa.Boolean(), server_default='false', nullable=False))


def downgrade() -> None:
    op.drop_column('product_aliases', 'always_review')
