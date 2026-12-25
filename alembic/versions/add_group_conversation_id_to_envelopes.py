"""Add group_conversation_id to envelopes for group message support.

Revision ID: a1b2c3d4e5f6
Revises: 9dc5c6ee3682
Branch Labels: None
Depends On: None

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e5f6'
down_revision = '9dc5c6ee3682'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add group_conversation_id column to envelopes table."""
    op.add_column(
        "envelopes",
        sa.Column(
            "group_conversation_id",
            sa.String(36),
            nullable=True,
        ),
    )


def downgrade() -> None:
    """Remove group_conversation_id column from envelopes table."""
    op.drop_column("envelopes", "group_conversation_id")
