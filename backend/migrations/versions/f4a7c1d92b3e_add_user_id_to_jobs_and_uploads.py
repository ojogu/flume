"""add user_id to jobs and uploads; make api_key_id nullable

Jobs and uploads gain a direct owner (user_id). api_key_id becomes optional so
signed-in web jobs no longer need a hidden 'web' API key. user_id is added empty;
a separate backfill fills existing rows from api_keys.user_id.

Revision ID: f4a7c1d92b3e
Revises: b2c3d4e5f6a7
Create Date: 2026-12-16 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f4a7c1d92b3e'
down_revision: Union[str, Sequence[str], None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add nullable user_id (FK users, indexed) and relax api_key_id on jobs and uploads."""
    for table in ('jobs', 'uploads'):
        op.add_column(table, sa.Column('user_id', sa.UUID(), nullable=True))
        op.create_foreign_key(
            op.f(f'fk_{table}_user_id_users'), table, 'users',
            ['user_id'], ['id'], ondelete='CASCADE',
        )
        op.create_index(op.f(f'ix_{table}_user_id'), table, ['user_id'])
        op.alter_column(table, 'api_key_id', existing_type=sa.UUID(), nullable=True)


def downgrade() -> None:
    """Undo upgrade. Fails if any row has api_key_id NULL (web jobs written after the deploy)."""
    for table in ('uploads', 'jobs'):
        op.alter_column(table, 'api_key_id', existing_type=sa.UUID(), nullable=False)
        op.drop_index(op.f(f'ix_{table}_user_id'), table_name=table)
        op.drop_constraint(op.f(f'fk_{table}_user_id_users'), table, type_='foreignkey')
        op.drop_column(table, 'user_id')
