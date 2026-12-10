"""markets: one per chain, stores point to one

Revision ID: a0f4b5c6d7e8
Revises: 9e3f4a5b6c7d
Create Date: 2026-12-10 14:13:22.190655

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a0f4b5c6d7e8'
down_revision: Union[str, Sequence[str], None] = '9e3f4a5b6c7d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('markets',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('name')
    )
    op.add_column('stores', sa.Column('market_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_stores_market_id'), 'stores', ['market_id'], unique=False)
    op.create_foreign_key('fk_stores_market_id', 'stores', 'markets', ['market_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    op.drop_constraint('fk_stores_market_id', 'stores', type_='foreignkey')
    op.drop_index(op.f('ix_stores_market_id'), table_name='stores')
    op.drop_column('stores', 'market_id')
    op.drop_table('markets')
