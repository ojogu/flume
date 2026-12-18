"""make user_id NOT NULL on jobs and uploads

Tightens the column added in f4a7c1d92b3e now that every row has an owner. Ship this
only after the backfill (scripts/backfill_user_id.py) has been applied, and re-run
once more after the code that writes user_id is live. Its dry run must report nothing
left to fill and nothing skipped.

Revision ID: a9c3e5b7d1f2
Revises: f4a7c1d92b3e
Create Date: 2026-12-18 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a9c3e5b7d1f2'
down_revision: Union[str, Sequence[str], None] = 'f4a7c1d92b3e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Set user_id NOT NULL on jobs and uploads. Refuses to run if any row has no owner."""
    conn = op.get_bind()
    for table in ('jobs', 'uploads'):
        empty = conn.execute(sa.text(f'SELECT count(*) FROM {table} WHERE user_id IS NULL')).scalar_one()
        if empty:
            raise RuntimeError(
                f'{empty} row(s) in {table} have no user_id. '
                'Run `python -m scripts.backfill_user_id --apply` first; '
                'rows with neither api_key_id nor user_id need an owner or removal.'
            )
        op.alter_column(table, 'user_id', existing_type=sa.UUID(), nullable=False)


def downgrade() -> None:
    """Allow user_id to be empty again."""
    for table in ('uploads', 'jobs'):
        op.alter_column(table, 'user_id', existing_type=sa.UUID(), nullable=True)
