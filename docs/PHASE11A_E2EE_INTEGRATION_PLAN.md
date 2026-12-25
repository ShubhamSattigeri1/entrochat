# Phase 11A — E2EE Integration Plan

**Date:** 2026-12-02  
**Status:** Architecture planning only. No implementation performed.  
**Subject:** Integrating `@open-e2ee/signal-protocol-sdk@15.0.0` into EntroChat

---

## 1. Executive Summary

This document presents the complete architecture plan for integrating the `@open-e2ee/signal-protocol-sdk@15.0.0` into EntroChat to achieve genuine end-to-end encryption (E2EE) for the Alice–Bob one-to-one chat.

**Current state:**
- Phase 9: Functional plaintext chat (REST + WebSocket + SQLite persistence)
- Phase 10E: CONDITIONAL GO for SDK v15.0.0 (MIT OR Apache-2.0 license)
- SDK implements "IndependentProfileV1" — post-quantum PQXDH (ML-KEM-1024) + SPQR (ML-KEM-768 Braid)
- Not wire-compatible with Signal Messenger or libsignal

**Integration approach:**
- Backend becomes ciphertext-only relay (FastAPI implements `SignalProtocolRelayServer`)
- Frontend uses SDK for all cryptographic operations (storage + relay adapters)
- Device identity separate from participant UUID
- Safety numbers for verification (60-digit composite, QR v4)

**Decision:** CONDITIONAL GO per Phase 10E — proceed with controlled implementation prototype.

---

## 2. Actual Repository Architecture

### 2.1 Frontend Structure (`frontend/src/`)

| File | Purpose |
|------|---------|
| `main.tsx` | App entry point, React 19 + Vite |
| `App.tsx` | Root component, participant state, routing |
| `App.css` | Global styles |
| `api.ts` | REST API client (`createParticipant`, `listConversations`, `createConversation`, `joinConversation`, `leaveConversation`, `getConversationHistory`, `conversationSocketUrl`) |
| `types.ts` | TypeScript interfaces (`Participant`, `Conversation`, `ChatMessage`, `ConnectionStatus`) |
| `hooks/useChatSocket.ts` | WebSocket hook with reconnection, pending message queue, message merge |
| `components/WelcomeScreen.tsx` | Participant creation UI |
| `components/ConversationHub.tsx` | Conversation list, create/join UI |
| `components/ChatScreen.tsx` | Chat UI, message list, composer, connection status |
| `components/Brand.tsx` | Logo component |
| `vite.config.ts` | Vite config (proxies `/api` and WebSocket) |
| `tsconfig*.json` | TypeScript config (ES modules, strict) |

**Entry point:** `main.tsx` → `App.tsx` → routes to `WelcomeScreen` / `ConversationHub` / `ChatScreen`

**State management:** React `useState` in `App.tsx` for participant/conversation; `useChatSocket` hook manages WebSocket connection, message queue, reconnection.

### 2.2 Backend Structure (`src/entrochat/messaging/`)

| File | Purpose |
|------|---------|
| `main.py` | FastAPI app factory (`create_app`), lifespan, routers, error handler |
| `database.py` | SQLAlchemy engine/session factory, SQLite with FK enforcement |
| `models.py` | SQLAlchemy models: `Participant`, `Conversation`, `ConversationParticipant`, `Message` |
| `schemas.py` | Pydantic models for API validation (`ParticipantCreate`, `MessageSend`, `MessageRead`, etc.) |
| `routes.py` | REST endpoints: `/api/participants`, `/api/conversations`, `/api/conversations/{id}/messages` |
| `websocket_routes.py` | WebSocket `/api/ws/conversations/{id}?participant_id={id}` — `send_message`/`new_message`/`message_ack` |
| `connection_manager.py` | In-memory WebSocket room management (per conversation) |
| `services.py` | Business logic: `ParticipantService`, `ConversationService`, `MessageService` |
| `repository.py` | DB queries (not shown but imported) |
| `errors.py` | Custom exceptions (`ChatError`, `ConversationNotFound`, etc.) |

**Database:** SQLite at `data/entrochat_chat.db` — tables: `participants`, `conversations`, `conversation_participants`, `messages`

**Authentication:** None — participant UUID chosen by client, no credentials

### 2.3 Existing Message Flow (Plaintext)

```
Alice (browser)                          FastAPI Backend                          Bob (browser)
     |                                        |                                        |
     |--- WebSocket send_message ------------>|                                        |
     |           {type, client_message_id, content}          |                                        |
     |                                        |--- persist to SQLite ----------------->|
     |                                        |                                        |
     |                                        |--- WebSocket new_message ------------->|
     |                                        |           {type, message: {content}}   |
     |                                        |                                        |
     |<-- WebSocket message_ack --------------|                                        |
     |                                        |                                        |
```

**Persistence:** `Message.content` = plaintext; `Message.id` + `client_message_id` for idempotency

---

## 3. Existing Message-Flow Analysis

### 3.1 Current Data Models

**Participant:**
```python
id (UUID), display_name, created_at
```

**Conversation:**
```python
id (UUID), created_at
```

**ConversationParticipant (many-to-many):**
```python
conversation_id, participant_id, joined_at
```

**Message:**
```python
id, conversation_id, sender_id, client_message_id, content (plaintext), created_at
```

### 3.2 Current API Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/participants` | Create participant |
| GET | `/api/conversations` | List conversations |
| POST | `/api/conversations` | Create conversation |
| POST | `/api/conversations/{id}/join` | Join conversation |
| DELETE | `/api/conversations/{id}/participants/{pid}` | Leave conversation |
| GET | `/api/conversations/{id}/messages` | Message history (with participant_id) |

### 3.3 WebSocket Protocol

**Connect:** `/api/ws/conversations/{conversation_id}?participant_id={participant_id}`

**Client → Server:**
```json
{"type": "send_message", "client_message_id": "uuid", "content": "hello"}
```

**Server → Client:**
```json
{"type": "new_message", "message": {...}}
{"type": "message_ack", "client_message_id": "uuid", "duplicate": false, "message": {...}}
{"type": "error", "code": "...", "detail": "..."}
{"type": "connected", "conversation_id": "...", "participant_id": "..."}
```

---

## 4. SDK API Verification (v15.0.0)

### 4.1 Core Client API

**Entry point:** `createSignalProtocolClient(config)` or `DefaultSignalProtocolClient.create(userId, config)`

**Config shape (`SignalProtocolClientConfig`):**
```typescript
interface SignalProtocolClientConfig {
  identity: { userId: string; deviceId?: number; identityType?: 'aci' | 'pni' };
  adapters: {
    storage: SignalProtocolLocalStore;      // REQUIRED
    relay?: SignalProtocolRelayServer;      // For relay-backed delivery
    remoteObjectStore?: SignalProtocolRemoteObjectStore;
    contentAdapter?: SignalProtocolContentAdapter;
  };
  protocol?: {
    postQuantum: 'required';                // ONLY value allowed
    braid: 'required' | 'disabled';         // Default 'required' (Braid mode)
  };
  contentRecovery?: ContentRecoveryPolicy;  // Default: require-protected
  sealedSender?: SealedSenderConfig;
  senderKeys?: SenderKeysConfig;
  onProgress?: ProgressCallback;
  logger?: Logger;
  ratchetConfig?: DoubleRatchetConfig;
}
```

### 4.2 Storage Adapters (Browser)

| Adapter | Import | Key Custody | Content Recovery | CSP Requirement |
|---------|--------|-------------|------------------|-----------------|
| `webSqliteStore` | `@open-e2ee/signal-protocol-sdk/local/store/web-sqlite` | Same-origin (co-located) | Off unless `allow-co-located-key` | `'wasm-unsafe-eval'` |
| `IndexedDbSignalProtocolStore` | `@open-e2ee/signal-protocol-sdk/local/store/web` | Same-origin (co-located) | Off unless `allow-co-located-key` | None |
| `InMemorySignalProtocolStore` | `@open-e2ee/signal-protocol-sdk/local/store` | None | Off (lost at restart) | None |
| `KeyValueSignalProtocolStore` | `@open-e2ee/signal-protocol-sdk/local/store/key-value` | App-provided vault | From vault | None |

**Recommendation:** `IndexedDbSignalProtocolStore` for MVP (no CSP weakening). Use `webSqliteStore` only if OPFS needed.

### 4.3 Relay Adapter Interface (`SignalProtocolRelayServer`)

**Core methods (must implement):**
```typescript
interface SignalProtocolRelayServer {
  // Envelope delivery
  send(envelope: Envelope): Promise<{messageId, serverTimestamp, duplicate?, expiresAt?, deviceSetChecked?, needsSync?}>;
  subscribe(userId, deviceId, onEnvelope, options?): Unsubscribe;
  markDelivered(envelopeId): Promise<void>;

  // Device registry
  registerDevice(userId, device): Promise<number>;
  removeDevice(userId, deviceId): Promise<void>;
  getDevices(userId): Promise<DeviceInfo[]>;
  getActiveDevices(userId): Promise<GroupMemberDevice[]>;

  // Prekey management
  uploadPreKeys(userId, deviceId, keys: PreKeyUpload[], identityType?): Promise<void>;
  fetchPreKeyBundle(userId, deviceId, fetcherUserId?, identityType?): Promise<PreKeyBundle | null>;
  getPreKeyCount(userId, deviceId, type: 'ec' | 'kem', identityType?): Promise<number>;
  getPreKeyInventory(userId, deviceId, identityType?): Promise<PreKeyInventory>;
  clearStaleKemPreKeys(userId, deviceId, identityType?): Promise<{cleared: number}>;
  publishPlannedPreKeys(userId, deviceId, plan: PreKeyPublicationPlan, identityType?): Promise<void>;

  // Identity management
  provisionIdentityKey(request: AccountIdentityProvisioning): Promise<void>;
  rotateIdentityKey(request: AccountIdentityRotation): Promise<void>;
  getIdentityKey(userId, identityType?): Promise<CompositeIdentityV1 | null>;

  // Device-set comparison (mandatory for security)
  // Envelope.send() includes declaredDeviceIds; relay must compare
}
```

### 4.4 Envelope Format (Wire Protocol)

```typescript
interface Envelope {
  targetUserId: string;
  targetDeviceId: number;
  senderUserId: string;
  senderDeviceId: number;
  ciphertext: string | Uint8Array;  // base64 or bytes
  messageType: 'ciphertext' | 'prekey_bundle' | 'sender_key' | 'unidentified_sender' | 'retry_request';
  deliveryClass: 'user-visible' | 'background-sync' | 'ephemeral';
  contentKind?: 'message' | 'receipt';
  id?: string;                    // server-assigned
  serverTimestamp?: number;
  timestamp: number;              // client timestamp (pre-encryption)
  clientMessageId?: string;       // UUID for idempotency
  operationEpochMilliseconds?: number;
  declaredDeviceIds?: readonly number[];  // for device-set comparison
  recipientRegistrationId?: number;       // for STALE_DEVICE check
  contentHint?: 'Default' | 'Resendable' | 'Implicit';
}
```

### 4.5 Client Methods (Verified)

| Method | Purpose |
|--------|---------|
| `createSignalProtocolClient(config)` | Factory — returns initialized client |
| `client.syncToServer()` | Upload prekey bundle to relay |
| `client.send(recipientId, content, options?)` | Encrypt + send (handles SESAME fanout) |
| `client.processIncomingEnvelope(envelope, options?)` | Decrypt + commit receive record |
| `client.processIncomingEnvelopes(envelopes[])` | Batch process (sorts prekey first) |
| `client.receiveIncomingEnvelopes(envelopes[])` | Subscription path — calls `onMessageDecrypted` |
| `client.verify(userId)` | Generate safety number (60-digit composite) |
| `client.confirmSafetyNumber(confirmation)` | Mark contact as VERIFIED |
| `client.checkContactKeyTransparency(userId)` | Key transparency check |
| `client.acceptIdentityRotation(userId, identity)` | Accept identity rotation |
| `client.registerHook(name, callback)` | Register hooks: `onMessageDecrypted`, `onSendOutcome`, `onIdentityChanged`, `onKeyTransparencyFailure`, `onDeliveryError`, `onRetryTerminal` |
| `client.startRelaySubscription()` | Start WebSocket subscription |
| `client.stop()` | Clean shutdown |
| `client.encryptMessage(address, plaintext)` / `decryptMessage(address, ciphertext)` | Low-level encrypt/decrypt |
| `client.establishSession(address, bundle)` | Manual session establishment |
| `client.syncToServer()` | Upload prekeys |

### 4.5 Configuration Constants (Verified)

| Constant | Value | Source |
|----------|-------|--------|
| `postQuantum: 'required'` | Only allowed value | `PostQuantumPolicy.Required` |
| `braid: 'required'` | Default (Braid mode) | `BraidPolicy.Required` |
| `braid: 'disabled'` | Direct ML-KEM-768 mode | `BraidPolicy.Disabled` |
| `contentRecovery.mode` | Default `require-protected` | `ContentRecoveryPolicy` |
| `DEFAULT_DEVICE_ID` | 1 | `types/protocol-constants.ts` |
| `MAX_REGISTRATION_ID` | 16383 | `types/protocol-constants.ts` |
| `MAX_MESSAGE_KEYS` | 2000 per chain | `internal/protocol/double-ratchet` |
| `MAX_RECEIVER_CHAINS` | 5 | `internal/protocol/double-ratchet` |

---

## 5. Backend Integration Architecture

### 5.1 Database Schema Changes

#### 5.1.1 New `devices` Table

```sql
CREATE TABLE devices (
    user_id TEXT NOT NULL REFERENCES participants(id),
    device_id INTEGER NOT NULL,
    identity_key BLOB NOT NULL,           -- CompositeIdentityV1 (67 bytes)
    prekey_bundle BLOB NOT NULL,          -- Serialized PreKeyBundle (JSON)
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

#### 5.1.2 Extended `messages` Table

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

CREATE INDEX idx_messages_conversation_device ON messages(conversation_id, recipient_device_id);
CREATE INDEX idx_messages_client_msg_id ON messages(client_message_id);
```

#### 5.1.3 Prekey Storage Table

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

### 5.2 New REST API Endpoints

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
| `/api/v1/auth/device-token` | POST | Issue device token | WebSocket auth |

### 5.3 WebSocket Protocol Changes

**Connection URL:**
```
/api/ws/conversations/{conversation_id}?participant_id={user_id}&device_id={device_id}
```

**Authentication:** Device token (15-min expiry) sent at handshake; REST uses Bearer token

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
{"type": "mark_delivered", "envelopeId": "server-msg-id"}
```

### 5.4 Device-Set Comparison (Mandatory)

**Relay logic on `send()`:**
1. Extract `declaredDeviceIds` from envelope
2. Compare with stored device list for `targetUserId`
3. If mismatch → return `DEVICE_SET_MISMATCH` (409) with missing/extra device IDs
4. If registration ID mismatch → return `STALE_DEVICE` (410) with stale device IDs
5. If match → set `deviceSetChecked: true` in response

**Client behavior on mismatch:** Re-fetch device list, archive stale sessions, re-encrypt for new device set, retry

### 5.5 Atomic Prekey Fetch + Consume

**Critical:** `fetchPreKeyBundle` must atomically consume one EC and one KEM one-time prekey in a single DB transaction.

```sql
BEGIN TRANSACTION;
SELECT * FROM prekeys WHERE user_id=? AND device_id=? AND key_type='ecOneTimePreKey' AND consumed=FALSE LIMIT 1;
SELECT * FROM prekeys WHERE user_id=? AND device_id=? AND key_type='kemOneTimePreKey' AND consumed=FALSE LIMIT 1;
UPDATE prekeys SET consumed=TRUE WHERE ...;
COMMIT;
```

### 5.6 Device Authentication

| Layer | Mechanism |
|-------|-----------|
| **WebSocket handshake** | Device token (15-min expiry) issued via `POST /api/v1/auth/device-token` |
| **REST endpoints** | Bearer token (device token) in `Authorization` header |
| **Device token** | Issued by `POST /api/v1/auth/device-token` with participant credentials (display_name + participant_id) |
| **Token expiry** | 15 minutes; renewed on WebSocket reconnect |

---

## 6. Frontend Integration Architecture

### 6.1 SDK Initialization Location

**New file:** `frontend/src/crypto/client.ts`

```typescript
import { createSignalProtocolClient } from '@open-e2ee/signal-protocol-sdk';
import { IndexedDbSignalProtocolStore } from '@open-e2ee/signal-protocol-sdk/local/store/web';
import { createRelayAdapter } from './relay';

export async function createEntrochatSignalClient(
  participantId: string,
  deviceId: number = 1
) {
  const storage = await IndexedDbSignalProtocolStore.create({
    databaseName: `entrochat-signal-${participantId}`,
  });

  const relay = createRelayAdapter('/api/v1');

  const client = await createSignalProtocolClient({
    identity: { userId: participantId, deviceId },
    adapters: { storage, relay },
    protocol: { postQuantum: 'required', braid: 'required' },
    contentRecovery: {
      mode: 'require-protected',
      retentionMs: 14 * 24 * 60 * 60 * 1000, // 14 days
      isCurrentMember: async (userId) => true, // For 1:1, always true
    },
    onProgress: ({ stage, percent, message }) => {
      console.log(`[Signal] ${stage}: ${percent}% - ${message}`);
    },
  });

  // Register hooks
  client.registerHook('onMessageDecrypted', handleMessageDecrypted);
  client.registerHook('onSendOutcome', handleSendOutcome);
  client.registerHook('onIdentityChanged', handleIdentityChanged);
  client.registerHook('onKeyTransparencyFailure', handleKeyTransparencyFailure);
  client.registerHook('onDeliveryError', handleDeliveryError);

  return client;
}
```

### 6.2 Storage Adapter Selection

| Option | Pros | Cons | Recommendation |
|--------|------|------|----------------|
| `IndexedDbSignalProtocolStore` | No CSP changes; native browser; AES-256-GCM record cipher | Metadata key names in cleartext; co-located key custody | **MVP choice** — no CSP weakening |
| `WebSQLiteSignalProtocolStore` | SQLCipher file cipher; OPFS support | Same-origin key custody | Requires `'wasm-unsafe-eval'` CSP | Future if OPFS needed |

**Decision:** Use `IndexedDbSignalProtocolStore` for MVP. No CSP weakening, simpler deployment.

### 6.3 Key Custody Boundaries

| Component | Location | Access |
|-----------|----------|--------|
| Identity key pair (X25519 + Ed25519) | IndexedDB (encrypted) | SDK only |
| Prekeys (EC + KEM) | IndexedDB (encrypted) | SDK only |
| Session records (ratchet state) | IndexedDB (encrypted) | SDK only |
| Safety numbers | Computed on-demand | SDK + UI |
| Device token | Memory (15-min) | Relay adapter only |

**SDK guarantees:** Private keys never leave `storage` adapter; relay adapter only sees public keys and opaque ciphertext.

### 6.4 Relay Adapter Implementation

**File:** `frontend/src/crypto/relay.ts`

```typescript
import type { SignalProtocolRelayServer } from '@open-e2ee/signal-protocol-sdk/remote/signal-relay/types';

export function createRelayAdapter(apiBase: string, getToken: () => string): SignalProtocolRelayServer {
  const authHeaders = () => ({
    'Authorization': `Bearer ${getToken()}`,
    'Content-Type': 'application/json',
  });

  return {
    // Envelope delivery
    async send(envelope) {
      const res = await fetch(`${apiBase}/envelopes`, {
        method: 'POST',
        headers: authHeaders(),
        body: JSON.stringify(envelope),
      });
      if (!res.ok) throw new Error(await res.text());
      return res.json();
    },

    subscribe(userId, deviceId, onEnvelope, options) {
      const ws = new WebSocket(
        `${apiBase.replace('http', 'ws')}/ws/conversations/${envelope.targetUserId}?participant_id=${userId}&device_id=${deviceId}`
      );
      ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        if (data.type === 'new_envelope') onEnvelope(data.envelope);
      };
      return () => ws.close();
    },

    async markDelivered(envelopeId) {
      await fetch(`${apiBase}/envelopes/${envelopeId}/delivered`, {
        method: 'POST',
        headers: authHeaders(),
      });
    },

    // Device registry
    async registerDevice(userId, device) { ... },
    async removeDevice(userId, deviceId) { ... },
    async getDevices(userId) { ... },
    async getActiveDevices(userId) { ... },

    // Prekey management
    async uploadPreKeys(userId, deviceId, keys, identityType) { ... },
    async fetchPreKeyBundle(userId, deviceId, fetcherUserId, identityType) { ... },
    async getPreKeyCount(userId, deviceId, type, identityType) { ... },
    async getPreKeyInventory(userId, deviceId, identityType) { ... },
    async clearStaleKemPreKeys(userId, deviceId, identityType) { ... },
    async publishPlannedPreKeys(userId, deviceId, plan, identityType) { ... },

    // Identity management
    async provisionIdentityKey(request) { ... },
    async rotateIdentityKey(request) { ... },
    async getIdentityKey(userId, identityType) { ... },

    // Key rotation metadata
    async getEcSignedPreKeyMetadata(userId, deviceId, identityType) { ... },
    async getKemLastResortPreKeyMetadata(userId, deviceId, identityType) { ... },
  };
}
```

### 6.5 Device Registration Workflow

1. **App bootstrap:** `App.tsx` creates participant (existing) → gets `participantId`
2. **Device ID:** Generate deterministic device ID from `participantId` + browser fingerprint, or use `1` for primary
3. **Create client:** `createEntrochatSignalClient(participantId, deviceId)`
4. **Client initialization:** `createSignalProtocolClient` generates identity keys if not in storage
5. **Auto-sync:** `client.syncToServer()` uploads prekey bundle to relay
6. **Start subscription:** `client.startRelaySubscription()` → WebSocket connection

### 6.6 Prekey Upload and Replenishment

- **Initial registration:** 100 EC + 1 signed + 100 KEM + 1 last-resort (auto via `syncToServer()`)
- **Replenishment:** When count < 10, SDK calls `publishPlannedPreKeys()` automatically
- **Monitoring:** `client.registerHook('onPreKeyRotation', ...)` for UI notifications

### 6.7 Session Establishment

- **Automatic:** `client.send(recipientId, content)` triggers `establishSession()` internally
- **Manual (if needed):** `client.establishSession(address, bundle)`
- **PQXDH mandatory:** Fails with `PQXDH_REQUIRED` if peer has no ML-KEM prekey

### 6.8 Message Encryption/Decryption

**Send path:**
```typescript
// In ChatScreen.tsx or useChatSocket
const result = await signal.send(recipientParticipantId, draftText, {
  contentHint: 'Resendable',  // Keep plaintext for retry requests
});
// result: { messageId, timestamp, deviceCount }
```

**Receive path (hook):**
```typescript
client.registerHook('onMessageDecrypted', (event) => {
  // event: { messageId, conversationId, senderId, senderDeviceId, plaintext, timestamp, groupContext? }
  appendMessages([{ id: event.messageId, content: event.plaintext, ... }]);
});
```

**Explicit receive (if not using subscription):**
```typescript
const outcome = await signal.processIncomingEnvelope(envelope);
if (outcome === 'processed') {
  const content = await signal.completeReceive(envelope.id);
}
```

### 6.9 Identity Verification UI

**Safety number display:**
```typescript
const safetyNum = await signal.verify(contactUserId);
// safetyNum.numeric: 60-digit string
// safetyNum.fingerprint: Uint8Array for QR
// safetyNum.emoji: emoji fingerprint (~half entropy)
```

**Verification flow:**
1. Both users view each other's safety number (60-digit or QR v4)
2. Compare out-of-band (voice call, in-person)
3. Both call `confirmSafetyNumber({ userId: contactId, confirmed: true })`
4. Trust state → `VERIFIED`

**Identity change handling:**
```typescript
client.registerHook('onIdentityChanged', (event) => {
  // event: { userId, untrustedAddress, identity, trustState: 'pending_verification' }
  showWarning(`Identity changed for ${event.userId}. Verify new safety number.`);
  // Send blocks until confirmSafetyNumber() called
});
```

### 6.10 Error Handling and Recovery

| Hook | Purpose | Recovery Action |
|------|---------|-----------------|
| `onMessageDecrypted` | Deliver plaintext to UI | Auto-retry on network error |
| `onSendOutcome` | Track delivery status | Resend on failure |
| `onIdentityChanged` | Block send + show warning | `confirmSafetyNumber()` unblocks |
| `onKeyTransparencyFailure` | Log warning | Auto-recheck in 2h |
| `onDeliveryError` | Retry request sent | Auto-resend when content available |
| `onRetryTerminal` | Retry request exhausted | Session reset, notify user |

---

## 7. Database Migration Design

### 7.1 Migration Strategy

**Tool:** Manual SQL scripts (no Alembic currently). Apply in order:

1. `001_devices_table.sql`
2. `002_extend_messages.sql`
3. `003_prekeys_table.sql`
4. `004_add_indexes.sql`

### 7.2 Migration Scripts

**001_devices_table.sql:**
```sql
CREATE TABLE devices (
    user_id TEXT NOT NULL REFERENCES participants(id),
    device_id INTEGER NOT NULL,
    identity_key BLOB NOT NULL,
    prekey_bundle BLOB NOT NULL,
    registration_id INTEGER NOT NULL,
    identity_type TEXT DEFAULT 'aci',
    enabled BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    last_seen_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (user_id, device_id)
);
CREATE INDEX idx_devices_user ON devices(user_id);
CREATE INDEX idx_devices_enabled ON devices(user_id, enabled);
```

**002_extend_messages.sql:**
```sql
ALTER TABLE messages ADD COLUMN sender_device_id INTEGER;
ALTER TABLE messages ADD COLUMN recipient_device_id INTEGER;
ALTER TABLE messages ADD COLUMN envelope BLOB;
ALTER TABLE messages ADD COLUMN is_e2ee BOOLEAN DEFAULT FALSE;
ALTER TABLE messages ADD COLUMN message_type TEXT;
ALTER TABLE messages ADD COLUMN client_message_id TEXT;
ALTER TABLE messages ADD COLUMN server_timestamp TIMESTAMP WITH TIME ZONE;
ALTER TABLE messages ADD COLUMN delivery_class TEXT;
ALTER TABLE messages ADD COLUMN content_kind TEXT;
ALTER TABLE messages ADD COLUMN declared_device_ids TEXT;
ALTER TABLE messages ADD COLUMN recipient_registration_id INTEGER;

CREATE INDEX idx_messages_conversation_device ON messages(conversation_id, recipient_device_id);
CREATE INDEX idx_messages_client_msg_id ON messages(client_message_id);
```

**003_prekeys_table.sql:**
```sql
CREATE TABLE prekeys (
    user_id TEXT NOT NULL,
    device_id INTEGER NOT NULL,
    key_type TEXT NOT NULL,
    key_id INTEGER NOT NULL,
    public_key BLOB NOT NULL,
    signature BLOB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    expires_at TIMESTAMP WITH TIME ZONE,
    consumed BOOLEAN DEFAULT FALSE,
    PRIMARY KEY (user_id, device_id, key_type, key_id),
    FOREIGN KEY (user_id, device_id) REFERENCES devices(user_id, device_id)
);
CREATE INDEX idx_prekeys_device_type ON prekeys(user_id, device_id, key_type);
CREATE INDEX idx_prekeys_unconsumed ON prekeys(user_id, device_id, key_type, consumed);
```

**004_add_indexes.sql:**
```sql
CREATE INDEX idx_messages_conversation_device ON messages(conversation_id, recipient_device_id);
CREATE INDEX idx_messages_client_msg_id ON messages(client_message_id);
CREATE INDEX idx_devices_user ON devices(user_id);
CREATE INDEX idx_devices_enabled ON devices(user_id, enabled);
CREATE INDEX idx_prekeys_device_type ON prekeys(user_id, device_id, key_type);
CREATE INDEX idx_prekeys_unconsumed ON prekeys(user_id, device_id, key_type, consumed);
```

### 7.3 Migration Execution

```bash
# Apply in order
sqlite3 data/entrochat_chat.db < migrations/001_devices_table.sql
sqlite3 data/entrochat_chat.db < migrations/002_extend_messages.sql
sqlite3 data/entrochat_chat.db < migrations/003_prekeys_table.sql
sqlite3 data/entrochat_chat.db < migrations/004_add_indexes.sql
```

**Rollback:** Not needed for research prototype. Document that E2EE migration is one-way.

---

## 8. Security Threat Model

Based on Phase 10E findings and SDK security model.

| # | Threat | Attack Scenario | Existing Protection | Missing Protection | Proposed Mitigation | Required Test |
|---|--------|-----------------|---------------------|-------------------|---------------------|---------------|
| 1 | Malicious relay | Relay operator reads/modifies/drops envelopes | Envelope ciphertext opaque; device-set comparison | No sealing; metadata visible | Device-set comparison mandatory; document metadata exposure | Relay cannot decrypt test envelope |
| 2 | Database compromise | Attacker steals SQLite file | `require-protected` content recovery (co-located key) | Co-located key in IndexedDB | Document limitation; future: `webSqliteStore` with OPFS | Encrypted DB unreadable without key |
| 3 | Network interception | MITM reads WebSocket frames | TLS/WSS required in production | None (dev on localhost) | Enforce HTTPS/WSS in prod; document | Wireshark shows only ciphertext |
| 4 | Replay attack | Attacker resends old envelope | 7-day skipped-key expiry; processedChains map; clientMessageId idempotency | 7-day window for out-of-order | Document 7-day limit; monitor | Replay >7 days rejected |
| 5 | Unauthorized device registration | Attacker registers device as user | Device token auth (15-min) | No proof of possession at registration | Document; future: add PoP at app layer | Unauthorized registration rejected |
| 6 | Identity substitution | Relay serves wrong prekey bundle | Key transparency (ECVRF); TOFU + pendingVerification | No independent audit | UI warning on identity change; confirmSafetyNumber required | Identity change blocks send |
| 7 | Prekey exhaustion | Attacker drains one-time prekeys | Auto-replenishment at <10; batch upload | DoS via rapid session initiation | Rate-limit prekey fetch; monitor counts | Exhaustion triggers replenishment |
| 8 | Ratchet state rollback | Backup restore reverts ratchet | SDK warning: "don't restore backup" | No anti-rollback mechanism | Document prohibition; detect version mismatch | Restore fails to decrypt |
| 9 | XSS / same-origin compromise | Malicious script steals keys/plaintext | SDK stores keys in IndexedDB (same-origin) | No isolation from same-origin scripts | CSP headers; dependency review; document | XSS cannot extract keys |
| 10 | Malicious dependency | Supply chain attack | `npm audit` in CI; noble deps audited | Single maintainer (bus factor) | Pin versions; monitor advisories | Dependency audit passes |
| 11 | Browser storage compromise | IndexedDB stolen from unlocked device | AES-256-GCM record cipher | Key in same origin | Future: `webSqliteStore` with OPFS | Encrypted DB unreadable |
| 12 | Device removal / identity rotation | Removed device still receives | Device-set comparison; MAXLATENCY 30d | Clock skew caveat | Document; monitor | Removed device blocked |

---

## 9. Implementation Roadmap

### Milestone 11A: Repository Reconnaissance & Architecture Plan ✅
- **Status:** COMPLETE (this document)
- **Files:** `docs/PHASE11A_E2EE_INTEGRATION_PLAN.md`

### Milestone 11B: Database & Device Infrastructure
- **Dependencies:** 11A
- **Files to create/modify:**
  - `migrations/001_devices_table.sql`
  - `migrations/002_extend_messages.sql`
  - `migrations/003_prekeys_table.sql`
  - `migrations/004_add_indexes.sql`
  - `src/entrochat/messaging/models.py` (add Device, Prekey models)
  - `src/entrochat/messaging/database.py` (migration runner)
- **Tasks:**
  1. Create migration SQL files
  2. Add `Device`, `Prekey` SQLAlchemy models
  3. Add migration runner to `Database.create_schema()`
  4. Test migrations on fresh DB
- **Acceptance:** Fresh DB has all tables; existing data intact
- **Security tests:** Verify FK constraints; no plaintext in new columns

### Milestone 11C: Prekey & Identity Management
- **Dependencies:** 11B
- **Files to create/modify:**
  - `src/entrochat/messaging/routes_devices.py` (new)
  - `src/entrochat/messaging/routes_prekeys.py` (new)
  - `src/entrochat/messaging/routes_identity.py` (new)
  - `src/entrochat/messaging/services.py` (add device/prekey/identity services)
  - `src/entrochat/messaging/schemas.py` (add Pydantic models)
- **Tasks:**
  1. Device registry CRUD endpoints
  2. Prekey upload/fetch/inventory endpoints (atomic fetch+consume)
  3. Identity provisioning/rotation endpoints (CAS)
  4. Device token auth (`POST /api/v1/auth/device-token`)
- **Acceptance:** All endpoints return 200/201; atomic prekey fetch verified
- **Security tests:** Prekey double-consumption rejected; CAS rotation works

### Milestone 11D: Encrypted Envelope Relay
- **Dependencies:** 11C
- **Files to create/modify:**
  - `src/entrochat/messaging/routes_envelopes.py` (new)
  - `src/entrochat/messaging/websocket_routes_e2ee.py` (new)
  - `src/entrochat/messaging/connection_manager_e2ee.py` (new)
  - `src/entrochat/messaging/services.py` (add envelope services)
  - `src/entrochat/messaging/schemas.py` (add Envelope schemas)
- **Tasks:**
  1. `POST /api/v1/envelopes` — send envelope with device-set comparison
  2. `GET /api/v1/envelopes/pull` — pull missed envelopes
  3. WebSocket `/api/ws/conversations/{id}?participant_id={id}&device_id={id}` with envelope format
  3. Device-set comparison middleware (compare `declaredDeviceIds`)
  4. `markDelivered` endpoint + WebSocket ack
  5. Device token auth middleware (15-min expiry)
- **Acceptance:** Envelope round-trip through relay; device-set comparison enforced
- **Security tests:** Device-set mismatch returns 409; STALE_DEVICE returns 410; no plaintext in DB

### Milestone 11E: Frontend SDK Integration
- **Dependencies:** 11D (relay endpoints ready)
- **Files to create/modify:**
  - `frontend/package.json` (add `@open-e2ee/signal-protocol-sdk@^15.0.0`, `idb`)
  - `frontend/vite.config.ts` (CSP if needed)
  - `frontend/src/crypto/client.ts` (new — SDK initialization)
  - `frontend/src/crypto/relay.ts` (new — `SignalProtocolRelayServer` impl)
  - `frontend/src/crypto/hooks.ts` (new — hook handlers)
  - `frontend/src/hooks/useChatSocket.ts` (replace with SDK-backed)
  - `frontend/src/components/ChatScreen.tsx` (integrate SDK hooks)
  - `frontend/src/App.tsx` (initialize SDK on participant creation)
  - `frontend/src/crypto/verification.tsx` (new — safety number UI)
- **Tasks:**
  1. Install SDK + `idb`
  2. Implement `IndexedDbSignalProtocolStore` adapter
  3. Implement `SignalProtocolRelayServer` adapter against new endpoints
  4. Wire `createSignalProtocolClient` in `App.tsx` on participant creation
  5. Register hooks: `onMessageDecrypted`, `onSendOutcome`, `onIdentityChanged`, `onKeyTransparencyFailure`
  6. Update `ChatScreen` to use SDK for send/receive
  7. Build safety number verification UI
- **Acceptance:** Alice sends encrypted message → Bob decrypts → safety numbers match
- **Security tests:** Ciphertext in DB is opaque; modified ciphertext rejected; replay rejected

### Milestone 11F: Identity Verification
- **Dependencies:** 11E
- **Files to create/modify:**
  - `frontend/src/components/SafetyNumberDisplay.tsx` (new)
  - `frontend/src/components/VerificationPrompt.tsx` (new)
  - `frontend/src/crypto/verification.ts` (expand)
  - `frontend/src/components/ChatScreen.tsx` (integrate verification status)
- **Tasks:**
  1. Safety number display (60-digit + QR v4 + emoji)
  2. Verification comparison flow (`confirmSafetyNumber`)
  3. `onIdentityChanged` hook → `pendingVerification` UI blocking
  4. Key transparency check UI (`checkContactKeyTransparency`)
- **Acceptance:** Alice/Bob verify safety numbers match; identity change blocks send
- **Security tests:** Identity change blocks send until confirmed; mismatched numbers detected

### Milestone 11G: Alice-to-Bob E2E Testing
- **Dependencies:** 11F
- **Files to create/modify:**
  - `tests/test_e2ee_integration.py` (new)
  - `tests/test_e2ee_frontend.test.tsx` (new)
  - `tests/test_security_properties.py` (new)
- **Tasks:**
  1. Full Alice→Bob encrypted message flow (backend + frontend)
  2. Reconnection test (pending messages delivered)
  3. Device linking test (if multi-device)
  4. Identity rotation test
  5. Prekey exhaustion/replenishment test
  6. Modified ciphertext rejection
  7. Replay rejection
  8. Device removal test
- **Acceptance:** All tests pass; no plaintext in DB; ciphertext only
- **Security tests:** All negative tests pass

### Milestone 11H: Security Testing & Documentation
- **Dependencies:** 11G
- **Files to create/modify:**
  - `docs/SECURITY_MODEL.md` (update with E2EE specifics)
  - `docs/THREAT_MODEL_E2EE.md` (new)
  - `docs/INTEGRATION_GUIDE.md` (new)
- **Tasks:**
  1. Document all accepted limitations (Phase 10E conditions)
  2. Threat model update with E2EE specifics
  3. Integration guide for future developers
  4. Run `npm audit` and `pip-audit`
  5. Commission independent audit (future)
- **Acceptance:** Documentation complete; all tests pass; audit commissioned

---

## 10. Testing and Acceptance Criteria

### 10.1 Unit Tests

| Test | Description |
|------|-------------|
| `test_device_registry.py` | CRUD + device-set comparison logic |
| `test_prekey_management.py` | Upload/fetch/consume atomicity; replenishment |
| `test_identity_management.py` | Provisioning, rotation (CAS), invalidation |
| `test_envelope_relay.py` | Send/pull/markDelivered; device-set comparison |
| `test_websocket_e2ee.py` | Envelope format; connection state; ack |

### 10.2 Integration Tests

| Test | Description |
|------|-------------|
| `test_alice_bob_e2e.py` | Full Alice→Bob encrypted flow |
| `test_reconnection.py` | Pending messages delivered after reconnect |
| `test_device_linking.py` | Multi-device (if implemented) |
| `test_identity_rotation.py` | Rotation + verification gating |
| `test_prekey_exhaustion.py` | Auto-replenishment at <10 |
| `test_device_removal.py` | Removed device blocked; MAXLATENCY |

### 10.3 Cryptographic Known-Answer Tests

| Test | Description |
|------|-------------|
| `test_pqxdh_vectors.py` | PQXDH shared secret matches SDK reference |
| `test_double_ratchet_vectors.py` | Ratchet step matches spec |
| `test_spqr_vectors.py` | SPQR epoch secret matches reference |
| `test_safety_number_vectors.py` | Safety number matches SDK `verify()` |

### 10.4 Negative Security Tests (Explicit)

| Test | Expected Behavior |
|------|-------------------|
| `test_modified_ciphertext_rejected.py` | Modified envelope throws `INVALID_CIPHERTEXT` |
| `test_replay_rejected.py` | Replay >7 days rejected; within window accepted once |
| `test_invalid_identity_rejected.py` | Wrong identity key throws `UntrustedIdentityError` |
| `test_plaintext_not_in_db.py` | `messages.content` is NULL/empty for E2EE; `envelope` BLOB present |
| `test_device_set_mismatch.py` | Relay returns 409 on mismatch |
| `test_stale_device_rejected.py` | Relay returns 410 on registration mismatch |
| `test_prekey_double_consume.py` | Second fetch returns different prekey |
| `test_backup_restore_fails.py` | Restored ratchet state fails to decrypt |
| `test_identity_change_blocks_send.py` | `pendingVerification` blocks `send()` |

### 10.5 Acceptance Criteria for Phase 11

| Criterion | Verification |
|-----------|--------------|
| Alice sends encrypted message to Bob | Bob receives and decrypts exact plaintext |
| No plaintext in database | `messages.content` empty; `envelope` BLOB populated |
| Ciphertext only on wire | Wireshark shows only base64 ciphertext |
| Modified ciphertext rejected | `INVALID_CIPHERTEXT` thrown |
| Replay rejected | Duplicate `clientMessageId` → `duplicate: true`; old envelope rejected |
| Identity verification works | Safety numbers match; `confirmSafetyNumber` unblocks |
| Identity change detected | `onIdentityChanged` fires; send blocked until confirm |
| Device-set comparison enforced | Relay returns 409 on mismatch |
| Prekey atomic fetch+consume | No double-use; inventory consistent |
| Reconnection delivers pending | Messages sent offline delivered on reconnect |
| Safety numbers match | Alice's 60-digit = Bob's 60-digit |

---

## 11. Risks and Unresolved Questions

### 11.1 Technical Risks

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| SDK breaking changes between 15.0.x | Medium | High | Pin exact version `15.0.0`; test before upgrade |
| IndexedDB storage limits | Low | Medium | Monitor quota; implement cleanup |
| WebSocket connection storms | Medium | Medium | Exponential backoff; deduplication |
| Prekey race conditions | High | Medium | Atomic DB transactions; test concurrently |
| Identity rotation race | Low | High | CAS with expected commitment |
| Browser CSP for web-sqlite | Medium | Low | Use IndexedDB for MVP |

### 11.2 Unresolved Questions

1. **Device ID assignment:** How to deterministically assign device IDs per browser? (Option: hash of participantId + user agent + salt, stored in localStorage)
2. **Device token auth:** Where to store device token? (Option: memory + localStorage for persistence across reloads)
3. **Content recovery policy:** Default `require-protected` means IndexedDB store (co-located) won't keep resendable content. Acceptable for research?
3. **Group chat:** Explicitly deferred per Phase 10E. SDK supports independent group design but requires significant backend.
4. **Sealed sender:** Requires `groupServer` for tokens. Deferred for 1:1 MVP.
4. **Key transparency:** Requires relay log tree. Not implemented in custom relay yet. Deferred.

---

## 12. Recommended First Implementation Task

**Start with Milestone 11B: Database & Device Infrastructure**

**Rationale:** All subsequent milestones depend on the new schema. This is the lowest-risk, highest-foundation task.

**Exact steps:**
1. Create `migrations/` directory with 4 SQL files
2. Add `Device` and `Prekey` SQLAlchemy models to `models.py`
3. Extend `Database.create_schema()` to run migrations
4. Test on fresh SQLite DB — verify all tables, indexes, FKs
5. Verify existing `participants`, `conversations`, `messages` data intact

**Once complete:** Proceed to 11C (Prekey & Identity) with working schema.

---

## 13. Discrepancies with Phase 10E

| Phase 10E Finding | This Plan | Resolution |
|-------------------|-----------|------------|
| Web SQLite store recommended for `require-protected` | Using IndexedDB for MVP | IndexedDB is `co-located` — content recovery off unless `allow-co-located-key`. Acceptable for research. |
| `webSqliteStore` needs `wasm-unsafe-eval` | Not used | Avoided by using IndexedDB |
| Device token 15-min expiry | Implemented | Standard JWT with short expiry |
| Content recovery default `require-protected` | Configured | IndexedDB store won't keep resendable content — acceptable for research |
| Braid mode not FIPS 203 | Documented | Direct mode available if needed |

---

*End of PHASE11A_E2EE_INTEGRATION_PLAN.md*