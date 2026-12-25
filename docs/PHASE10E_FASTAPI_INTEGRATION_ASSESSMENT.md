# Phase 10E — FastAPI Relay Integration Assessment

**Date:** 2026-12-02  
**Subject:** Integrating `@open-e2ee/signal-protocol-sdk@15.0.0` with EntroChat's FastAPI/WebSocket backend  
**Status:** Assessment complete. No implementation performed.

---

## 1. Current EntroChat Architecture

### 1.1 Existing Components

| Component | Technology | Status |
|-----------|------------|--------|
| **Frontend** | React 19 + TypeScript + Vite | ✅ Working |
| **Backend API** | FastAPI + SQLAlchemy + SQLite | ✅ Working |
| **WebSocket** | `/api/ws/conversations/{id}?participant_id={id}` | ✅ Working |
| **Database** | `data/entrochat_chat.db` (participants, conversations, messages) | ✅ Working |
| **Auth** | Unauthenticated UUID + display name | ⚠️ Prototype only |
| **Message format** | Plaintext `content` in `MessageSend` / `MessageRead` | ⚠️ No E2EE |

### 1.2 Current Message Flow

```
Alice (browser)                          FastAPI Backend                          Bob (browser)
     |                                        |                                        |
     |--- WebSocket send_message ------------>|                                        |
     |           (plaintext content)          |                                        |
     |                                        |--- persist to SQLite ----------------->|
     |                                        |                                        |
     |                                        |--- WebSocket new_message ------------->|
     |                                        |           (plaintext content)          |
     |                                        |                                        |
     |<-- WebSocket message_ack --------------|                                        |
     |                                        |                                        |
```

---

## 2. SDK Relay Interface Requirements

The SDK requires implementing `SignalProtocolRelayServer` (819-line TypeScript interface in `dist/remote/signal-relay/types.d.ts`).

### 2.1 Core Required Operations

| Category | Methods | Description |
|----------|---------|-------------|
| **Envelope Delivery** | `send()`, `subscribe()`, `markDelivered()` | Push/pull encrypted envelopes |
| **Device Registry** | `registerDevice()`, `removeDevice()`, `getDevices()`, `getActiveDevices()` | Multi-device management (max 5) |
| **Prekey Management** | `uploadPreKeys()`, `fetchPreKeyBundle()`, `getPreKeyCount()`, `getPreKeyInventory()`, `clearStaleKemPreKeys()`, `publishPlannedPreKeys()` | PQXDH key exchange |
| **Identity Management** | `provisionIdentityKey()`, `rotateIdentityKey()`, `getIdentityKey()` | Composite identity provisioning |
| **Device-Set Comparison** | `send()` with `declaredDeviceIds` | Relay compares declared vs stored device list |

### 2.2 Optional Operations (Groups/Sealed Sender)

| Category | Methods | Required for EntroChat? |
|----------|---------|------------------------|
| **Groups** | `createGroupState()`, `getGroupState()`, `submitGroupChange()`, `getGroupChanges()`, `issueAuthCredential()`, `issueProfileKeyCredential()` | ❌ Not for 1:1 MVP |
| **Sealed Sender** | `sendMultiRecipientUnidentified()`, `fetchSenderCertificate()` | ❌ Not for 1:1 MVP |

---

## 3. Envelope Format (Wire Protocol)

### 3.1 Envelope Structure

```typescript
interface Envelope {
  targetUserId: string;           // Recipient participant UUID
  targetDeviceId: number;         // Recipient device ID (1-5)
  senderUserId: string;           // Sender participant UUID
  senderDeviceId: number;         // Sender device ID (1-5)
  ciphertext: string | Uint8Array; // Base64 or bytes (opaque)
  messageType: 'ciphertext' | 'prekey_bundle' | 'sender_key' | 'unidentified_sender' | 'retry_request';
  deliveryClass: 'user-visible' | 'background-sync' | 'ephemeral';
  contentKind?: 'message' | 'receipt';
  id?: string;                     // Server-assigned
  serverTimestamp?: number;
  timestamp: number;               // Client timestamp (pre-encryption)
  clientMessageId?: string;        // UUID for idempotency
  operationEpochMilliseconds?: number;
  declaredDeviceIds?: readonly number[]; // Device-set declaration
  recipientRegistrationId?: number;      // For STALE_DEVICE check
  contentHint?: 'Default' | 'Resendable' | 'Implicit';
}
```

### 3.2 Message Types for 1:1 Chat

| Type | Direction | Purpose |
|------|-----------|---------|
| `prekey_bundle` | Alice → Bob | Session initiation (PQXDH) |
| `ciphertext` | Both | Encrypted message (Double Ratchet + SPQR) |
| `retry_request` | Bob → Alice | Request resend of undecryptable message |
| `delivery_receipt` | Bob → Alice | Encrypted inside `ciphertext` |

---

## 4. Backend Changes Required

### 4.1 Database Schema Changes

#### 4.1.1 New `devices` Table

```sql
CREATE TABLE devices (
    user_id TEXT NOT NULL REFERENCES participants(id),
    device_id INTEGER NOT NULL,
    identity_key BLOB NOT NULL,           -- CompositeIdentityV1 (67 bytes)
    prekey_bundle BLOB NOT NULL,          -- Serialized PreKeyBundle
    registration_id INTEGER NOT NULL,     -- [1, 16383]
    identity_type TEXT DEFAULT 'aci',     -- 'aci' or 'pni'
    enabled BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    last_seen_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (user_id, device_id)
);
CREATE INDEX idx_devices_user ON devices(user_id);
CREATE INDEX idx_devices_enabled ON devices(user_id, enabled);
```

#### 4.1.2 Extended `messages` Table

```sql
ALTER TABLE messages ADD COLUMN sender_device_id INTEGER;
ALTER TABLE messages ADD COLUMN recipient_device_id INTEGER;
ALTER TABLE messages ADD COLUMN envelope BLOB;           -- Opaque ciphertext
ALTER TABLE messages ADD COLUMN is_e2ee BOOLEAN DEFAULT FALSE;
ALTER TABLE messages ADD COLUMN message_type TEXT;       -- 'ciphertext', 'prekey_bundle', etc.
ALTER TABLE messages ADD COLUMN client_message_id TEXT;  -- UUID for idempotency
ALTER TABLE messages ADD COLUMN server_timestamp TIMESTAMP WITH TIME ZONE;
ALTER TABLE messages ADD COLUMN delivery_class TEXT;     -- 'user-visible', 'background-sync', 'ephemeral'
ALTER TABLE messages ADD COLUMN content_kind TEXT;       -- 'message', 'receipt'
ALTER TABLE messages ADD COLUMN declared_device_ids TEXT; -- JSON array of device IDs
ALTER TABLE messages ADD COLUMN recipient_registration_id INTEGER;

-- Indexes
CREATE INDEX idx_messages_conversation_device ON messages(conversation_id, recipient_device_id);
CREATE INDEX idx_messages_client_msg_id ON messages(client_message_id);
```

#### 4.1.3 Prekey Storage (can be in `devices` table or separate)

```sql
CREATE TABLE prekeys (
    user_id TEXT NOT NULL,
    device_id INTEGER NOT NULL,
    key_type TEXT NOT NULL,          -- 'ecPreKey', 'ecSignedPreKey', 'kemOneTimePreKey', 'kemLastResortPreKey'
    key_id INTEGER NOT NULL,
    public_key BLOB NOT NULL,
    signature BLOB,                  -- For signed keys only
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    expires_at TIMESTAMP WITH TIME ZONE,
    consumed BOOLEAN DEFAULT FALSE,
    PRIMARY KEY (user_id, device_id, key_type, key_id),
    FOREIGN KEY (user_id, device_id) REFERENCES devices(user_id, device_id)
);
CREATE INDEX idx_prekeys_device_type ON prekeys(user_id, device_id, key_type);
CREATE INDEX idx_prekeys_unconsumed ON prekeys(user_id, device_id, key_type, consumed);
```

### 4.2 New REST API Endpoints

| Endpoint | Method | Purpose | SDK Mapping |
|----------|--------|---------|-------------|
| `/api/v1/devices/{user_id}` | POST | Register device | `registerDevice()` |
| `/api/v1/devices/{user_id}/{device_id}` | DELETE | Remove device | `removeDevice()` |
| `/api/v1/devices/{user_id}` | GET | List devices | `getDevices()` |
| `/api/v1/devices/{user_id}/active` | GET | Active devices for fanout | `getActiveDevices()` |
| `/api/v1/identity/{user_id}` | POST | Provision identity | `provisionIdentityKey()` |
| `/api/v1/identity/{user_id}` | PUT | Rotate identity | `rotateIdentityKey()` |
| `/api/v1/identity/{user_id}` | GET | Fetch identity | `getIdentityKey()` |
| `/api/v1/prekeys/{user_id}/{device_id}` | POST | Batch upload prekeys | `uploadPreKeys()` |
| `/api/v1/prekeys/{user_id}/{device_id}` | GET | Fetch prekey bundle | `fetchPreKeyBundle()` |
| `/api/v1/prekeys/{user_id}/{device_id}/count` | GET | Get one-time key count | `getPreKeyCount()` |
| `/api/v1/prekeys/{user_id}/{device_id}/inventory` | GET | Get full inventory | `getPreKeyInventory()` |
| `/api/v1/prekeys/{user_id}/{device_id}/stale-kem` | POST | Clear stale KEM keys | `clearStaleKemPreKeys()` |
| `/api/v1/prekeys/{user_id}/{device_id}/planned` | POST | Publish planned keys | `publishPlannedPreKeys()` |
| `/api/v1/envelopes` | POST | Send envelope | `send()` |
| `/api/v1/envelopes/pull` | GET | Pull missed envelopes | `subscribe()` pull |

### 4.3 WebSocket Changes

#### 4.3.1 Connection URL

```
/api/ws/conversations/{conversation_id}?participant_id={user_id}&device_id={device_id}
```

#### 4.3.2 WebSocket Message Format

**Client → Server (send):**
```json
{
  "type": "send_envelope",
  "envelope": {
    "targetUserId": "bob-uuid",
    "targetDeviceId": 1,
    "senderUserId": "alice-uuid",
    "senderDeviceId": 1,
    "ciphertext": "base64...",
    "messageType": "ciphertext",
    "deliveryClass": "user-visible",
    "contentKind": "message",
    "timestamp": 1700000000000,
    "clientMessageId": "uuid-v4",
    "declaredDeviceIds": [1, 2],
    "recipientRegistrationId": 12345,
    "contentHint": "Resendable"
  }
}
```

**Server → Client (receive):**
```json
{
  "type": "new_envelope",
  "envelope": {
    "id": "server-msg-id",
    "serverTimestamp": 1700000001000,
    "targetUserId": "bob-uuid",
    "targetDeviceId": 1,
    "senderUserId": "alice-uuid",
    "senderDeviceId": 1,
    "ciphertext": "base64...",
    "messageType": "ciphertext",
    "deliveryClass": "user-visible",
    "contentKind": "message",
    "timestamp": 1700000000000,
    "clientMessageId": "uuid-v4",
    "recipientRegistrationId": 12345
  }
}
```

**Client → Server (ack):**
```json
{
  "type": "mark_delivered",
  "envelopeId": "server-msg-id"
}
```

**Server → Client (connection state):**
```json
{
  "type": "connection_state",
  "state": "connected" | "reconnecting" | "stopped",
  "reason": "handshake" | "protocol" | "closed" | "error" | "frame" | "authentication" | "silent" | ...
}
```

### 4.4 Authentication & Authorization

| Layer | Requirement |
|-------|-------------|
| **WebSocket handshake** | Device token (15-min expiry) issued via REST; sent at handshake |
| **REST endpoints** | Bearer token (device token) in Authorization header |
| **Device token** | Issued by `POST /api/v1/auth/device-token` with participant credentials |
| **Device-set comparison** | Relay compares `declaredDeviceIds` vs stored device list; returns `DEVICE_SET_MISMATCH` (409) or `STALE_DEVICE` (410) |
| **Recipient registration ID** | Validated on `send()`; mismatch → `STALE_DEVICE` |

---

## 5. Implementation Complexity Assessment

### 5.1 Backend Effort Estimate

| Component | Effort | Notes |
|-----------|--------|-------|
| Database migration | Medium | New tables, indexes, foreign keys |
| Device registry | Medium | CRUD + device-set comparison logic |
| Prekey management | High | Batch upload, atomic fetch+consume, inventory, rotation planning |
| Identity management | Medium | Provisioning, rotation (CAS), composite identity encoding |
| Envelope delivery (REST) | Medium | `send()` with idempotency, duplicate detection |
| Envelope delivery (WebSocket) | High | Subscription management, connection state, push/pull, ack |
| Device-set comparison | Medium | Compare declared vs stored; repair logic |
| Authentication (device tokens) | Medium | 15-min expiry, renewal, handshake |
| Device-set repair & retry | High | SDK handles client-side; relay just compares |
| Content recovery / retry | Medium | `retry_request` envelope type, content hint handling |

**Total estimate: 6-8 weeks for minimal 1:1 prototype**

### 5.2 Frontend Effort Estimate

| Component | Effort | Notes |
|-----------|--------|-------|
| Install SDK + `idb` | Low | `npm install @open-e2ee/signal-protocol-sdk@^15.0.0 idb` |
| Vite CSP config | Low | Add `wasm-unsafe-eval` for web-sqlite |
| Storage adapter | Medium | `webSqliteStore` (needs OPFS/IndexedDB) or `IndexedDbSignalProtocolStore` |
| Relay adapter | Medium | Implement `SignalProtocolRelayServer` against new FastAPI endpoints |
| Client initialization | Low | `createSignalProtocolClient({ identity, adapters: { storage, relay } })` |
| `syncToServer()` | Low | Registers device, uploads prekeys |
| Encrypt/decrypt hooks | Medium | `onMessageDecrypted`, `onSendOutcome`, `onIdentityChanged` |
| Verification UI | Medium | Safety number display/comparison; `pendingVerification` handling |
| Connection state UI | Low | Reuse existing `ConnectionStatus` component |

**Total estimate: 3-4 weeks for minimal 1:1 prototype**

---

## 6. Security Boundaries Verification

### 6.1 Data the Backend MUST NEVER Receive

| Forbidden Data | SDK Guarantee |
|----------------|---------------|
| Private identity keys | Relay interface has no private key fields |
| Prekey private keys | Only public keys uploaded via `uploadPreKeys()` |
| Session keys | Generated client-side; never leave device |
| Message plaintext | Only `ciphertext` (opaque bytes) in `Envelope` |
| Shared secrets | Derived client-side only |
| Safety numbers | Computed client-side only |

### 6.2 Data the Backend DOES Receive

| Data | Purpose | Exposure |
|------|---------|----------|
| Composite identity public keys | `provisionIdentityKey`, `getIdentityKey` | Public |
| Prekey bundles (public) | `fetchPreKeyBundle`, `uploadPreKeys` | Public |
| Envelope ciphertext | `send()`, `subscribe()` | Opaque; metadata visible |
| Envelope metadata | Routing, timing, size, device IDs | Visible |
| Device registration IDs | `STALE_DEVICE` validation | Public |
| Device-set declarations | `declaredDeviceIds` in envelope | Visible |
| Device tokens | WebSocket handshake | Bearer auth |

### 6.3 Backend Verification Checklist

- [ ] No `private_key`, `secret_key`, `session_key` fields in any API schema
- [ ] No plaintext `content` in message persistence for E2EE messages
- [ ] `Message.content` column replaced by `envelope` (BLOB) + `is_e2ee` flag
- [ ] WebSocket `send_message` payload replaced by envelope structure
- [ ] Device token auth middleware on all REST/WebSocket endpoints
- [ ] Device-set comparison middleware on envelope send
- [ ] `recipientRegistrationId` validation on envelope receive
- [ ] Audit logs never contain ciphertext or keys

---

## 6. Migration Strategy

### Phase 1: Infrastructure (Week 1-2)
1. Add database migrations (devices, prekeys, extended messages)
2. Implement device registry REST endpoints
3. Implement device token auth

### Phase 2: Prekey & Identity (Week 2-3)
1. Implement prekey upload/fetch endpoints
2. Implement identity provisioning/rotation
3. Implement device-set comparison logic

### Phase 3: Envelope Delivery (Week 3-5)
1. Implement envelope send/pull REST endpoints
2. Implement WebSocket envelope subscription
3. Implement device-set comparison on send
4. Implement mark-delivered / ack

### Phase 4: Frontend Integration (Week 4-6)
1. Add SDK dependency, configure CSP
2. Implement storage adapter (web-sqlite or IndexedDB)
3. Implement relay adapter against new endpoints
4. Wire `createSignalProtocolClient` in app bootstrap
4. Implement verification UI

### Phase 5: Testing & Hardening (Week 6-8)
1. Alice/Bob E2E test through custom relay
2. Reconnection/pending message tests
3. Device linking/removal tests
4. Identity rotation/verification tests
5. Load/concurrency tests

---

## 7. Compatibility Matrix

| EntroChat Feature | SDK Support | Notes |
|-------------------|-------------|-------|
| **1:1 chat** | ✅ Native | Core design |
| **Group chat** | ⚠️ Independent design | Requires group system implementation |
| **Multi-device** | ✅ Sesame | Max 5 devices; device transfer supported |
| **Message history** | ✅ Client-side decrypt | `require-protected` content recovery |
| **Reconnection** | ✅ SDK handles | Pending messages, replay, device-set repair |
| **Device linking** | ✅ Sesame | Device transfer copies identity key |
| **Identity verification** | ✅ Safety numbers | 60-digit composite; QR v4; emoji fingerprint |
| **Key transparency** | ✅ Extension | ECVRF-ED25519-SHA512-TAI; recheck on failure |
| **Sealed sender** | ⚠️ Optional | Anonymous delivery; requires `groupServer` for tokens |
| **Content recovery** | ✅ Configurable | `require-protected` / `allow-co-located-key` / `off` |
| **Web (browser)** | ✅ Native | Pure TS; web-sqlite needs CSP `wasm-unsafe-eval` |

---

## 8. Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| **Prekey fetch race conditions** | High | Medium | Atomic fetch+consume in single DB transaction |
| **Device-set comparison false positives** | Medium | High | Strict comparison; repair logic tested |
| **WebSocket connection storms** | Medium | Medium | Exponential backoff; subscription deduplication |
| **Prekey exhaustion** | Low | High | Auto-replenishment at <10; monitoring alerts |
| **Identity rotation race** | Low | High | CAS with expected commitment; invalidates all prekeys |
| **Content recovery policy misconfig** | Medium | Medium | Default `require-protected`; explicit opt-in for co-located |
| **Backup restore breaking ratchet** | Medium | High | Document prohibition; detect version mismatch |
| **CSP `wasm-unsafe-eval`** | Medium | Low | Acceptable for research; document |

---

## 9. Final Assessment

### Go/No-Go for FastAPI Integration

**CONDITIONAL GO** — The `SignalProtocolRelayServer` interface is well-defined and maps cleanly to a REST + WebSocket architecture. The SDK's design explicitly separates client-side cryptography from relay infrastructure.

**Conditions:**
1. Implement full `SignalProtocolRelayServer` interface (not partial)
2. Device-set comparison is mandatory for security (prevents stale device delivery)
3. Atomic prekey fetch+consume required (prevents double-use)
4. Device token auth with 15-min expiry for WebSocket handshake
5. Content recovery policy explicitly configured (`require-protected` default)

### Blockers
- None technical; purely implementation effort
- Requires ~6-8 weeks backend + 3-4 weeks frontend for minimal 1:1

### Recommended Next Step

**Phase 11 (conditional): Implement minimal relay prototype**
1. Database migrations (devices, prekeys, extended messages)
2. Device registry + prekey endpoints
3. Envelope send/pull + WebSocket subscription
4. Frontend: SDK install, storage adapter, relay adapter, verification UI
5. Alice/Bob E2E test through custom FastAPI relay

---

*End of PHASE10E_FASTAPI_INTEGRATION_ASSESSMENT.md*