"""remove_device_tokens_foreign_key

Revision ID: 0634d323d43f
Revises: 141841aa7a34
Create Date: 2026-12-04 17:58:33.382576

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0634d323d43f'
down_revision: Union[str, Sequence[str], None] = '141841aa7a34'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema - Remove foreign key constraint from device_tokens."""
    # SQLite doesn't support DROP CONSTRAINT directly, so we need to recreate the table
    op.create_table(
        'device_tokens_new',
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('device_id', sa.Integer(), nullable=False),
        sa.Column('issued_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked', sa.Boolean(), nullable=False, default=False),
        sa.PrimaryKeyConstraint('token_hash')
    )
    op.create_index('ix_device_tokens_new_user', 'device_tokens_new', ['user_id', 'device_id'], unique=False)
    op.create_index('ix_device_tokens_new_expires', 'device_tokens_new', ['expires_at'], unique=False)
    
    # Copy data
    op.execute("""
        INSERT INTO device_tokens_new (token_hash, user_id, device_id, issued_at, expires_at, revoked)
        SELECT token_hash, user_id, device_id, issued_at, expires_at, revoked
        FROM device_tokens
    """)
    
    # Drop old table and rename new one
    op.drop_table('device_tokens')
    op.rename_table('device_tokens_new', 'device_tokens')
    
    # Rename indexes to match expected names
    op.execute("DROP INDEX IF EXISTS ix_device_tokens_new_user")
    op.execute("DROP INDEX IF EXISTS ix_device_tokens_new_expires")
    op.create_index('idx_device_tokens_user', 'device_tokens', ['user_id', 'device_id'], unique=False)
    op.create_index('idx_device_tokens_expires', 'device_tokens', ['expires_at'], unique=False)


def downgrade() -> None:
    """Downgrade schema - Restore foreign key constraint."""
    # Recreate with foreign key
    op.create_table(
        'device_tokens_old',
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('device_id', sa.Integer(), nullable=False),
        sa.Column('issued_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked', sa.Boolean(), nullable=False, default=False),
        sa.ForeignKeyConstraint(['user_id', 'device_id'], ['devices.user_id', 'devices.device_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('token_hash')
    )
    op.create_index('ix_device_tokens_old_user', 'device_tokens_old', ['user_id', 'device_id'], unique=False)
    op.create_index('ix_device_tokens_old_expires', 'device_tokens_old', ['expires_at'], unique=False)
    
    # Copy data
    op.execute("""
        INSERT INTO device_tokens_old (token_hash, user_id, device_id, issued_at, expires_at, revoked)
        SELECT token_hash, user_id, device_id, issued_at, expires_at, revoked
        FROM device_tokens
    """)
    
    op.drop_table('device_tokens')
    op.rename_table('device_tokens_old', 'device_tokens')
    
    # Rename indexes
    op.execute("DROP INDEX IF EXISTS ix_device_tokens_old_user")
    op.execute("DROP INDEX IF EXISTS ix_device_tokens_old_expires")
    op.create_index('idx_device_tokens_user', 'device_tokens', ['user_id', 'device_id'], unique=False)
    op.create_index('idx_device_tokens_expires', 'device_tokens', ['expires_at'], unique=False)