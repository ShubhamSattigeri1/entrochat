# Phase 11B.1 — Database Schema Design

**Date:** 2026-12-03  
**Status:** Design complete. No implementation performed.  
**Prerequisites:** Phase 11A POC verified; Phase 10E assessments accepted.

---

## 1. Current Schema (Verified)

```sql
-- Existing tables (do not modify data)
CREATE TABLE participants (
    id VARCHAR(36) NOT NULL PRIMARY KEY,
    display_name VARCHAR(40) NOT NULL,
    created_at DATETIME NOT NULL
);

CREATE TABLE conversations (
    id VARCHAR(36) NOT NULL PRIMARY KEY,
    created_at DATETIME NOT NULL
);

CREATE TABLE conversation_participants (
    conversation_id VARCHAR(36) NOT NULL,
    participant_id VARCHAR(36) NOT NULL,
    joined_at DATETIME NOT NULL,
    PRIMARY KEY (conversation_id, participant_id),
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
    FOREIGN KEY (participant_id) REFERENCES participants(id) ON DELETE CASCADE
);

CREATE TABLE messages (
    id VARCHAR(36) NOT NULL PRIMARY KEY,
    conversation_id VARCHAR(36) NOT NULL,
    sender_id VARCHAR(36) NOT NULL,
    client_message_id VARCHAR(36) NOT NULL,
    content TEXT NOT NULL,
    created_at DATETIME NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
    FOREIGN KEY (sender_id) REFERENCES participants(id) ON DELETE RESTRICT,
    UNIQUE (conversation_id, sender_id, client_message_id)
);

CREATE INDEX idx_messages_conversation ON messages(conversation_id);
CREATE INDEX idx_messages_sender ON messages(sender_id);
```

---

## 2. Proposed Schema Extensions

### 2.1 New `devices` Table

```sql
CREATE TABLE devices (
    -- Primary key: composite of user_id + device_id
    user_id VARCHAR(36) NOT NULL,
    device_id INTEGER NOT NULL CHECK (device_id BETWEEN 1 AND 5),
    
    -- SDK registration ID (client-generated, 1-16383)
    registration_id INTEGER NOT NULL CHECK (registration_id BETWEEN 1 AND 16383),
    
    -- Composite identity key (67 bytes: version + X25519 + Ed25519)
    -- Stored as base64 string for JSON compatibility
    identity_key_b64 TEXT NOT NULL,
    
    -- Device metadata
    device_type VARCHAR(20) DEFAULT 'web',  -- 'web', 'mobile', 'desktop', 'tablet'
    encrypted_device_name_b64 TEXT,          -- Optional, AES-256-CTR + HMAC
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    
    -- Timestamps
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at DATETIME,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    
    PRIMARY KEY (user_id, device_id),
    FOREIGN KEY (user_id) REFERENCES participants(id) ON DELETE CASCADE
);

-- Indexes
CREATE INDEX idx_devices_user ON devices(user_id);
CREATE INDEX idx_devices_enabled ON devices(user_id, enabled);
CREATE INDEX idx_devices_last_seen ON devices(last_seen_at);
```

### 2.2 New `prekeys` Table

```sql
CREATE TABLE prekeys (
    user_id VARCHAR(36) NOT NULL,
    device_id INTEGER NOT NULL,
    key_type VARCHAR(30) NOT NULL,  -- 'ecPreKey' | 'ecSignedPreKey' | 'kemOneTimePreKey' | 'kemLastResortPreKey'
    key_id INTEGER NOT NULL,
    
    -- Public key material (base64 encoded)
    public_key_b64 TEXT NOT NULL,
    signature_b64 TEXT,              -- Required for signed prekeys
    
    -- Metadata
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at DATETIME NOT NULL,    -- 30 days from creation
    consumed BOOLEAN NOT NULL DEFAULT FALSE,
    consumed_at DATETIME,
    consumed_by_fetcher_id VARCHAR(36),  -- For audit trail
    
    PRIMARY KEY (user_id, device_id, key_type, key_id),
    FOREIGN KEY (user_id, device_id) REFERENCES devices(user_id, device_id) ON DELETE CASCADE
);

-- Indexes
CREATE INDEX idx_prekeys_device_type ON prekeys(user_id, device_id, key_type);
CREATE INDEX idx_prekeys_unconsumed ON prekeys(user_id, device_id, key_type, consumed) WHERE consumed = FALSE;
CREATE INDEX idx_prekeys_expires ON prekeys(expires_at);
```

### 2.3 Extended `messages` Table (Backward Compatible)

```sql
-- Add new nullable columns to existing messages table
ALTER TABLE messages ADD COLUMN sender_device_id INTEGER;
ALTER TABLE messages ADD COLUMN recipient_device_id INTEGER;
ALTER TABLE messages ADD COLUMN envelope BLOB;              -- Opaque ciphertext (AES-256-GCM encrypted by SDK)
ALTER TABLE messages ADD COLUMN is_e2ee BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE messages ADD COLUMN message_type VARCHAR(30);   -- 'ciphertext' | 'prekey_bundle' | 'sender_key' | 'retry_request'
ALTER TABLE messages ADD COLUMN server_timestamp DATETIME;
ALTER TABLE messages ADD COLUMN delivery_class VARCHAR(30); -- 'user-visible' | 'background-sync' | 'ephemeral'
ALTER TABLE messages ADD COLUMN content_kind VARCHAR(20);   -- 'message' | 'receipt'
ALTER TABLE messages ADD COLUMN declared_device_ids TEXT;   -- JSON array of device IDs
ALTER TABLE messages ADD COLUMN recipient_registration_id INTEGER;

-- Indexes for E2EE message routing
CREATE INDEX idx_messages_conv_recipient_device ON messages(conversation_id, recipient_device_id);
CREATE INDEX idx_messages_client_msg_id ON messages(client_message_id);
CREATE INDEX idx_messages_sender_device ON messages(sender_device_id);
CREATE INDEX idx_messages_is_e2ee ON messages(is_e2ee);
```

### 2.4 New `envelopes` Table (For Offline Delivery Queue)

```sql
CREATE TABLE envelopes (
    id VARCHAR(36) NOT NULL PRIMARY KEY,
    conversation_id VARCHAR(36) NOT NULL,
    sender_user_id VARCHAR(36) NOT NULL,
    sender_device_id INTEGER NOT NULL,
    target_user_id VARCHAR(36) NOT NULL,
    target_device_id INTEGER NOT NULL,
    
    -- Opaque envelope payload (JSON-serialized Envelope from SDK)
    payload JSON NOT NULL,
    
    -- Delivery tracking
    status VARCHAR(20) NOT NULL DEFAULT 'pending',  -- 'pending' | 'delivered' | 'acknowledged' | 'expired' | 'failed'
    delivery_class VARCHAR(30) NOT NULL DEFAULT 'user-visible',
    content_kind VARCHAR(20),                       -- 'message' | 'receipt'
    message_type VARCHAR(30) NOT NULL,              -- 'ciphertext' | 'prekey_bundle' | 'sender_key' | 'retry_request'
    
    -- Idempotency
    client_message_id VARCHAR(36),
    
    -- Device-set comparison
    declared_device_ids TEXT,                       -- JSON array
    recipient_registration_id INTEGER,
    
    -- Timestamps
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    server_timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    delivered_at DATETIME,
    acknowledged_at DATETIME,
    expires_at DATETIME NOT NULL,                   -- 30 days from created_at
    
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

-- Indexes
CREATE INDEX idx_envelopes_target ON envelopes(target_user_id, target_device_id, status);
CREATE INDEX idx_envelopes_conversation ON envelopes(conversation_id, target_device_id, status);
CREATE INDEX idx_envelopes_client_msg_id ON envelopes(client_message_id);
CREATE INDEX idx_envelopes_expires ON envelopes(expires_at) WHERE status IN ('pending', 'delivered');
```

### 2.5 New `device_tokens` Table (Auth)

```sql
CREATE TABLE device_tokens (
    token_hash VARCHAR(64) NOT NULL PRIMARY KEY,  -- SHA-256 of opaque token
    user_id VARCHAR(36) NOT NULL,
    device_id INTEGER NOT NULL,
    issued_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at DATETIME NOT NULL,
    revoked BOOLEAN NOT NULL DEFAULT FALSE,
    FOREIGN KEY (user_id, device_id) REFERENCES devices(user_id, device_id) ON DELETE CASCADE
);

CREATE INDEX idx_device_tokens_user ON device_tokens(user_id, device_id);
CREATE INDEX idx_device_tokens_expires ON device_tokens(expires_at) WHERE revoked = FALSE;
```

---

## 3. SQLAlchemy 2.0 Models

### 3.1 Device Model

```python
# src/entrochat/messaging/models.py additions

from datetime import datetime, timezone
from sqlalchemy import (
    DateTime, ForeignKey, Integer, String, Text, Boolean, CheckConstraint,
    UniqueConstraint, Index, func
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base  # or DeclarativeBase


class Device(Base):
    __tablename__ = "devices"
    
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("participants.id", ondelete="CASCADE"),
        primary_key=True
    )
    device_id: Mapped[int] = mapped_column(
        Integer, primary_key=True
    )
    registration_id: Mapped[int] = mapped_column(Integer, nullable=False)
    identity_key_b64: Mapped[str] = mapped_column(Text, nullable=False)
    device_type: Mapped[str] = mapped_column(String(20), default="web")
    encrypted_device_name_b64: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )
    
    # Relationships
    participant: Mapped["Participant"] = relationship(back_populates="devices")
    prekeys: Mapped[list["PreKey"]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )
    envelopes_sent: Mapped[list["Envelope"]] = relationship(
        back_populates="sender_device", foreign_keys="Envelope.sender_device_id"
    )
    envelopes_received: Mapped[list["Envelope"]] = relationship(
        back_populates="recipient_device", foreign_keys="Envelope.target_device_id"
    )
    tokens: Mapped[list["DeviceToken"]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )
    
    __table_args__ = (
        CheckConstraint("device_id BETWEEN 1 AND 5", name="ck_device_id_range"),
        CheckConstraint("registration_id BETWEEN 1 AND 16383", name="ck_registration_id_range"),
        Index("idx_devices_user", "user_id"),
        Index("idx_devices_enabled", "user_id", "enabled"),
        Index("idx_devices_last_seen", "last_seen_at"),
    )


# Add to Participant model:
# devices: Mapped[list["Device"]] = relationship(
#     back_populates="participant", cascade="all, delete-orphan"
# )
```

### 3.2 PreKey Model

```python
class PreKey(Base):
    __tablename__ = "prekeys"
    
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("devices.user_id", ondelete="CASCADE"),
        primary_key=True
    )
    device_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("devices.device_id", ondelete="CASCADE"),
        primary_key=True
    )
    key_type: Mapped[str] = mapped_column(String(30), primary_key=True)
    key_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_key_b64: Mapped[str] = mapped_column(Text, nullable=False)
    signature_b64: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consumed_by_fetcher_id: Mapped[str | None] = mapped_column(String(36))
    
    # Relationship
    device: Mapped["Device"] = relationship(back_populates="prekeys")
    
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "device_id"],
            ["devices.user_id", "devices.device_id"],
            ondelete="CASCADE"
        ),
        Index("idx_prekeys_device_type", "user_id", "device_id", "key_type"),
        Index("idx_prekeys_unconsumed", "user_id", "device_id", "key_type", "consumed"),
        Index("idx_prekeys_expires", "expires_at"),
    )
```

### 3.3 Envelope Model (Offline Queue)

```python
class Envelope(Base):
    __tablename__ = "envelopes"
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    sender_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    sender_device_id: Mapped[int] = mapped_column(Integer, nullable=False)
    target_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    target_device_id: Mapped[int] = mapped_column(Integer, nullable=False)
    
    # Opaque envelope payload (SDK Envelope serialized as JSON)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    
    status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False
    )  # pending | delivered | acknowledged | expired | failed
    delivery_class: Mapped[str] = mapped_column(
        String(30), default="user-visible", nullable=False
    )
    content_kind: Mapped[str | None] = mapped_column(String(20))  # message | receipt
    message_type: Mapped[str] = mapped_column(String(30), nullable=False)
    client_message_id: Mapped[str | None] = mapped_column(String(36))
    declared_device_ids: Mapped[str | None] = mapped_column(Text)  # JSON array
    recipient_registration_id: Mapped[int | None] = mapped_column(Integer)
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    server_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    
    # Relationships (for navigation, not FK since multi-device)
    sender_device: Mapped["Device"] = relationship(
        foreign_keys=[sender_user_id, sender_device_id],
        primaryjoin="and_(Envelope.sender_user_id==Device.user_id, Envelope.sender_device_id==Device.device_id)"
    )
    recipient_device: Mapped["Device"] = relationship(
        foreign_keys=[target_user_id, target_device_id],
        primaryjoin="and_(Envelope.target_user_id==Device.user_id, Envelope.target_device_id==Device.device_id)"
    )
    
    __table_args__ = (
        Index("idx_envelopes_target", "target_user_id", "target_device_id", "status"),
        Index("idx_envelopes_conversation", "conversation_id", "target_device_id", "status"),
        Index("idx_envelopes_client_msg_id", "client_message_id"),
        Index("idx_envelopes_expires", "expires_at"),
    )
```

### 3.4 DeviceToken Model

```python
import hashlib
import secrets

class DeviceToken(Base):
    __tablename__ = "device_tokens"
    
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    device_id: Mapped[int] = mapped_column(Integer, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    
    device: Mapped["Device"] = relationship(back_populates="tokens")
    
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "device_id"],
            ["devices.user_id", "devices.device_id"],
            ondelete="CASCADE"
        ),
        Index("idx_device_tokens_user", "user_id", "device_id"),
        Index("idx_device_tokens_expires", "expires_at"),
    )
    
    @classmethod
    def create_token(cls, user_id: str, device_id: int, ttl_minutes: int = 15) -> tuple[str, str]:
        """Returns (opaque_token, token_hash)"""
        opaque = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(opaque.encode()).hexdigest()
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)
        return opaque, token_hash
    
    @classmethod
    def verify_token(cls, session: Session, opaque_token: str) -> "DeviceToken | None":
        token_hash = hashlib.sha256(opaque_token.encode()).hexdigest()
        token = session.get(DeviceToken, token_hash)
        if token and not token.revoked and token.expires_at > datetime.now(timezone.utc):
            return token
        return None
```

### 3.5 Extended Message Model

```python
# Add to existing Message model:
sender_device_id: Mapped[int | None] = mapped_column(Integer)
recipient_device_id: Mapped[int | None] = mapped_column(Integer)
envelope: Mapped[bytes | None] = mapped_column(LargeBinary)  # Opaque ciphertext
is_e2ee: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
message_type: Mapped[str | None] = mapped_column(String(30))
server_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
delivery_class: Mapped[str | None] = mapped_column(String(30))
content_kind: Mapped[str | None] = mapped_column(String(20))
declared_device_ids: Mapped[str | None] = mapped_column(Text)  # JSON array
recipient_registration_id: Mapped[int | None] = mapped_column(Integer)

__table_args__ = (
    # ... existing constraints ...
    Index("idx_messages_conv_recipient_device", "conversation_id", "recipient_device_id"),
    Index("idx_messages_client_msg_id", "client_message_id"),
    Index("idx_messages_sender_device", "sender_device_id"),
    Index("idx_messages_is_e2ee", "is_e2ee"),
)
```

---

## 4. Migration Strategy

### 4.1 Migration Sequence (Preserving Existing Data)

```python
# alembic migration script (conceptual)

def upgrade():
    # 1. Create devices table
    op.create_table(
        "devices",
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("device_id", sa.Integer, nullable=False),
        sa.Column("registration_id", sa.Integer, nullable=False),
        sa.Column("identity_key_b64", sa.Text, nullable=False),
        sa.Column("device_type", sa.String(20), default="web"),
        sa.Column("encrypted_device_name_b64", sa.Text, nullable=True),
        sa.Column("enabled", sa.Boolean, default=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("user_id", "device_id"),
        sa.ForeignKeyConstraint(["user_id"], ["participants.id"], ondelete="CASCADE"),
    )
    op.create_index("idx_devices_user", "devices", ["user_id"])
    op.create_index("idx_devices_enabled", "devices", ["user_id", "enabled"])
    
    # 2. Create prekeys table
    op.create_table(
        "prekeys",
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("device_id", sa.Integer, nullable=False),
        sa.Column("key_type", sa.String(30), nullable=False),
        sa.Column("key_id", sa.Integer, nullable=False),
        sa.Column("public_key_b64", sa.Text, nullable=False),
        sa.Column("signature_b64", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed", sa.Boolean, default=False, nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consumed_by_fetcher_id", sa.String(36), nullable=True),
        sa.PrimaryKeyConstraint("user_id", "device_id", "key_type", "key_id"),
        sa.ForeignKeyConstraint(["user_id", "device_id"], ["devices.user_id", "devices.device_id"], ondelete="CASCADE"),
    )
    op.create_index("idx_prekeys_device_type", "prekeys", ["user_id", "device_id", "key_type"])
    op.create_index("idx_prekeys_unconsumed", "prekeys", ["user_id", "device_id", "key_type", "consumed"])
    
    # 3. Create envelopes table (offline queue)
    op.create_table(
        "envelopes",
        # ... columns as defined above ...
    )
    
    # 4. Create device_tokens table
    op.create_table(
        "device_tokens",
        # ... columns as defined above ...
    )
    
    # 5. Extend messages table (nullable columns for backward compatibility)
    with op.batch_alter_table("messages") as batch_op:
        batch_op.add_column(sa.Column("sender_device_id", sa.Integer, nullable=True))
        batch_op.add_column(sa.Column("recipient_device_id", sa.Integer, nullable=True))
        batch_op.add_column(sa.Column("envelope", sa.LargeBinary, nullable=True))
        batch_op.add_column(sa.Column("is_e2ee", sa.Boolean, default=False, nullable=False))
        batch_op.add_column(sa.Column("message_type", sa.String(30), nullable=True))
        batch_op.add_column(sa.Column("server_timestamp", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("delivery_class", sa.String(30), nullable=True))
        batch_op.add_column(sa.Column("content_kind", sa.String(20), nullable=True))
        batch_op.add_column(sa.Column("declared_device_ids", sa.Text, nullable=True))
        batch_op.add_column(sa.Column("recipient_registration_id", sa.Integer, nullable=True))
    
    op.create_index("idx_messages_conv_recipient_device", "messages", ["conversation_id", "recipient_device_id"])
    op.create_index("idx_messages_client_msg_id", "messages", ["client_message_id"])
    op.create_index("idx_messages_sender_device", "messages", ["sender_device_id"])
    op.create_index("idx_messages_is_e2ee", "messages", ["is_e2ee"])
    
    # 6. Migrate existing participants to have device_id=1
    # This requires a data migration step after tables exist
    connection = op.get_bind()
    participants = connection.execute(sa.text("SELECT id FROM participants")).fetchall()
    for (participant_id,) in participants:
        # Generate a registration ID for existing participants
        # In production, this would be done when they first register a device
        connection.execute(sa.text("""
            INSERT INTO devices (user_id, device_id, registration_id, identity_key_b64, enabled, created_at, updated_at)
            VALUES (:user_id, 1, 1, '', TRUE, :now, :now)
            ON CONFLICT (user_id, device_id) DO NOTHING
        """), {"user_id": participant_id, "now": datetime.now(timezone.utc)})

def downgrade():
    # Reverse in opposite order
    op.drop_table("device_tokens")
    op.drop_table("envelopes")
    op.drop_table("prekeys")
    op.drop_table("devices")
    # Remove added columns from messages
    with op.batch_alter_table("messages") as batch_op:
        batch_op.drop_column("sender_device_id")
        batch_op.drop_column("recipient_device_id")
        batch_op.drop_column("envelope")
        batch_op.drop_column("is_e2ee")
        batch_op.drop_column("message_type")
        batch_op.drop_column("server_timestamp")
        batch_op.drop_column("delivery_class")
        batch_op.drop_column("content_kind")
        batch_op.drop_column("declared_device_ids")
        batch_op.drop_column("recipient_registration_id")
```

---

## 5. Sensitive Data Handling

### 5.1 Data That Must NEVER Be Stored

| Field | Reason |
|-------|--------|
| Private identity keys (Ed25519, X25519) | Client-side only; never leave device |
| Prekey private keys (EC, KEM) | Client-side only; only public keys uploaded |
| Session keys (chain keys, message keys) | Derived client-side; never leave device |
| Shared secrets (SK, AD, HKDF outputs) | Client-side only |
| Message plaintext | Only ciphertext in `envelope` BLOB |
| Safety numbers | Computed client-side only |

### 5.2 Data Stored (With Protection Notes)

| Table | Sensitive Columns | Protection |
|-------|-------------------|------------|
| `devices` | `identity_key_b64` | Public composite identity; no private material |
| `prekeys` | `public_key_b64`, `signature_b64` | Public keys only; signatures are public |
| `messages` | `envelope` (BLOB) | Opaque ciphertext; AES-256-GCM encrypted by SDK |
| `envelopes` | `payload` (JSON) | Contains only public metadata + opaque ciphertext |
| `device_tokens` | `token_hash` | SHA-256 hash; opaque token never stored |

---

## 6. SQLite vs. PostgreSQL Compatibility

| Aspect | SQLite (Dev) | PostgreSQL (Prod) | Migration Notes |
|--------|--------------|-------------------|-----------------|
| `JSON` type | `TEXT` with `json1` extension | Native `JSONB` | Use `sa.JSON()` — SQLAlchemy handles both |
| `DATETIME(timezone=True)` | ISO 8601 TEXT | `TIMESTAMPTZ` | Use `sa.DateTime(timezone=True)` |
| `LargeBinary` | `BLOB` | `BYTEA` | Use `sa.LargeBinary` |
| Composite PK | Supported | Supported | No change |
| Partial indexes | `WHERE` clause | `WHERE` clause | Same syntax |
| Foreign keys | `PRAGMA foreign_keys=ON` | Native | Enable in `Database` class |

---

## 7. Retention and Cleanup

| Table | Retention Policy | Cleanup Mechanism |
|-------|------------------|-------------------|
| `participants` | Permanent | Manual admin only |
| `conversations` | Permanent | Manual admin only |
| `devices` | Permanent (soft delete via `enabled=FALSE`) | Periodic job: disable devices with `last_seen_at > 90 days` |
| `prekeys` | 30 days + consumed | Nightly job: `DELETE WHERE expires_at < NOW()` |
| `messages` | Permanent (chat history) | Archive to cold storage after 1 year |
| `envelopes` | 30 days max | Nightly job: `DELETE WHERE expires_at < NOW()` |
| `device_tokens` | 15 minutes | On access: reject expired; nightly: `DELETE WHERE expires_at < NOW()` |

---

*End of PHASE11B1_DATABASE_SCHEMA.md*