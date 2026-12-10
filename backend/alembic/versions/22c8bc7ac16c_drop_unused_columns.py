"""drop unused columns

Revision ID: 22c8bc7ac16c
Revises: a0f4b5c6d7e8
Create Date: 2026-12-10 14:30:12.751097

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '22c8bc7ac16c'
down_revision: Union[str, Sequence[str], None] = 'a0f4b5c6d7e8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_column('categories', 'created_by_name')
    op.drop_column('item_discounts', 'source')


def downgrade() -> None:
    op.add_column('item_discounts', sa.Column('source', sa.VARCHAR(length=20), server_default='printed', nullable=False))
    op.add_column('categories', sa.Column('created_by_name', sa.VARCHAR(length=200), nullable=True))
