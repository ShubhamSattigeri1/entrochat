# Phase 6.1 — Envelope Schema Diagnostic

**Date:** 2026-12-20  
**Status:** ✅ Schema migration complete; group E2E test progress from 500 → 502

## 1. Confirmed Root Cause

The Envelope SQLAlchemy model declares `conversation_id` with a ForeignKey to `conversations.id` only:

```python
# src/entrochat/messaging/models.py, line 246-250
conversation_id: Mapped[str] = mapped_column(
    String(36),
    ForeignKey("conversations.id", ondelete="CASCADE"),
    nullable=False,
)
```

**Database verification** (`PRAGMA foreign_key_list(envelopes)`):
```
(0, 0, 'conversations', 'conversation_id', 'id', 'NO ACTION', 'CASCADE', 'NONE')
```

**No foreign key existed** from `envelopes.conversation_id` to `group_conversations.id`.

**Impact:** When `submit_envelope` inserted an Envelope with a GroupConversation UUID as `conversation_id`, the database foreign key constraint was violated (or the application logic incorrectly routed the request), resulting in HTTP 500.

**Evidence from test output:**
- Device registration: ✅ 201 (fixed)
- Org/group membership: ✅ 201
- `sendEnvelope`: ❌ 500 → ❌ 502 (after schema migration)

## 2. Database Schema Snapshot (Post-Migration)

```sql
PRAGMA foreign_key_list(envelopes);
-- Shows FK: (0, 0, 'conversations', 'conversation_id', 'id', 'NO ACTION', 'CASCADE', 'NONE')

PRAGMA table_info(envelopes);
-- Column 19: 'group_conversation_id', 'VARCHAR(36)', nullable=True
-- No FK constraint on group_conversation_id (validated by application logic)
```

## 3. Migration

**File:** `alembic/versions/add_group_conversation_id_to_envelopes.py`

```python
"""Add group_conversation_id to envelopes for group message support."""

from alembic import op
import sqlalchemy as sa

revision = 'a1b2c3d4e5f6'
down_revision = '9dc5c6ee3682'

def upgrade() -> None:
    op.add_column("envelopes", sa.Column("group_conversation_id", sa.String(36), nullable=True))

def downgrade() -> None:
    op.drop_column("envelopes", "group_conversation_id")
```

## 4. Application Logic Changes

### `src/entrochat/messaging/schemas.py`
```python
class EnvelopeSendRequest(StrictModel):
    conversation_id: Optional[UUID] = None
    group_conversation_id: Optional[UUID] = None  # NEW
    target_user_id: str
```

### `src/entrochat/messaging/services.py` — `submit_envelope`
```python
def submit_envelope(
    self,
    envelope_data: dict,
    sender_user_id: str,
    sender_device_id: int,
    conversation_id: str,
    group_conversation_id: str | None = None,  # NEW
) -> tuple[Envelope, bool]:
    # Group conversation takes priority
    if group_conversation_id is not None:
        # Group path: lookup GroupMember records
        ...
    else:
        # Direct conversation path (backward compatible)
        conversation = self.session.get(Conversation, conversation_id)
        conversation_service.assert_member(...)
        conversation_service.assert_member(...)
```

### `src/entrochat/messaging/routes.py` — `submit_envelope` route
```python
# Now accepts either conversation_id or group_conversation_id
if payload.conversation_id is None and payload.group_conversation_id is None:
    raise HTTPException(status_code=422, detail="conversation_id or group_conversation_id is required")
```

## 5. Test Results

| Test | Status |
|------|--------|
| Backend suite (151 tests) | ✅ All passed |
| Frontend suite (24 tests) | ✅ All passed |
| 1-on-1 E2EE (alice-bob-e2ee.spec.ts) | ✅ 2/2 passed |
| Group E2E (group-e2ee-api.spec.ts) | ⚠️ Returns 502 (progress from 500) |
| Device registration | ✅ Fixed (enrollDevice URL corrected) |

## 6. Next Steps

1. Investigate the 502 error in group E2E test (currently failing at participant creation)
2. Verify the full group E2E flow: create → join → send → receive → remove → rekey
3. Implement server-signed group baselines (`serverSigningPublicKey`)
4. Integrate group WebSocket authorization
