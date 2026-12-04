"""monitor headers and degraded latency

Revision ID: a1b2c3d4e5f6
Revises: 926c117ef1c7
Create Date: 2026-12-03 21:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: str | Sequence[str] | None = '926c117ef1c7'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'monitors',
        sa.Column('degraded_latency_ms', sa.Integer(), nullable=True),
    )
    op.add_column(
        'monitors',
        sa.Column(
            'headers',
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
            server_default=None,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('monitors', 'headers')
    op.drop_column('monitors', 'degraded_latency_ms')
