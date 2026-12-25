"""Add participant enrollment and conversation join credentials.

Revision ID: a4c2f8d91e07
Revises: 0634d323d43f
Create Date: 2026-12-18
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a4c2f8d91e07"
down_revision: Union[str, Sequence[str], None] = "0634d323d43f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Nullable columns preserve every existing participant and conversation.
    # Legacy rows deliberately receive no new credential; the application does
    # not invent or expose credentials for them.
    op.add_column(
        "participants",
        sa.Column("enrollment_secret_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "conversations",
        sa.Column("join_token_hash", sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("conversations", "join_token_hash")
    op.drop_column("participants", "enrollment_secret_hash")
