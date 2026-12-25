# Phase 11B.1 — Backend Integration Architecture and Technical Design

**Date:** 2026-12-03  
**Status:** Design complete. No implementation performed.  
**Prerequisites:** Phase 11A POC verified; Phase 10E assessments accepted.

---

## 1. Current Architecture Summary

### 1.1 Existing Components (Verified)

| Component | Technology | Status |
|-----------|------------|--------|
| **Frontend** | React 19 + TypeScript + Vite | ✅ Working |
| **Backend API** | FastAPI + SQLAlchemy 2.0 + SQLite | ✅ Working |
| **WebSocket** | `/api/ws/conversations/{id}?participant_id={id}` | ✅ Working |
| **Database** | `data/entrochat_chat.db` — 4 tables | ✅ Working |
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
```

### 1.3 Phase 11A SDK Relayer Interface (Verified)

The POC implements a subset of `SignalProtocolRelayServer`:

```typescript
interface SignalProtocolRelayServer {
  // Envelope delivery
  send(envelope: Envelope): Promise<SendResult>;
  subscribe(userId: string, deviceId: number, onEnvelope: (envelope: Envelope) => void): () => void;
  markDelivered(envelopeId: string): Promise<void>;

  // Device registry
  registerDevice(userId: string, device: DeviceRegistration): Promise<number>;
  removeDevice(userId: string, deviceId: number): Promise<void>;
  getDevices(userId: string): Promise<DeviceInfo[]>;
  getActiveDevices(userId: string): Promise<Array<{ userId: string; deviceId: number }>>;

  // Prekey management
  uploadPreKeys(userId: string, deviceId: number, keys: PreKeyUpload[], identityType?: string): Promise<void>;
  fetchPreKeyBundle(userId: string, deviceId: number, fetcherUserId?: string, identityType?: string): Promise<PreKeyBundle>;
  getPreKeyCount(userId: string, deviceId: number, type: 'ec' | 'kem', identityType?: string): Promise<number>;
  getPreKeyInventory(userId: string, deviceId: number, identityType?: string): Promise<PreKeyInventory>;
  clearStaleKemPreKeys(userId: string, deviceId: number, identityType?: string): Promise<{ cleared: number }>;
  publishPlannedPreKeys(userId: string, deviceId: number, plan: PreKeyPublicationPlan, identityType?: string): Promise<void>;

  // Identity management
  provisionIdentityKey(request: AccountIdentityProvisioning): Promise<void>;
  rotateIdentityKey(request: AccountIdentityRotation): Promise<void>;
  getIdentityKey(userId: string, identityType?: string): Promise<CompositeIdentityV1>;

  // Connection state
  relayConnectionState: SignalProtocolRelayConnectionState;
  subscribeRelayConnectionState(listener: (state: SignalProtocolRelayConnectionState) => void): () => void;

  // Group/Sealed Sender (not required for 1:1 MVP)
  groupServer?: GroupServer;
  // ...
}
```

---

## 2. Backend Architecture as Ciphertext-Only Relay

### 2.1 Design Principle

The FastAPI backend functions **exclusively as an untrusted ciphertext relay**. It:

| MUST Do | MUST NOT Do |
|---------|-------------|
| Route encrypted envelopes between devices | Generate or store client private identity keys |
| Store and serve public prekey bundles | Generate or store session keys |
| Validate device registration IDs (STALE_DEVICE check) | Receive plaintext messages |
| Enforce device-set comparison (DEVICE_SET_MISMATCH) | Decrypt encrypted envelopes |
| Manage envelope persistence and delivery | Derive messaging encryption keys |
| Issue short-lived device authentication tokens | Use camera-derived entropy in key generation |

### 2.2 Component Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              FASTAPI BACKEND                                     │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌────────────────────┐  │
│  │   REST API   │  │  WebSocket   │  │  Auth &      │  │  Envelope          │  │
│  │  (Devices,   │  │  Manager     │  │  Device      │  │  Router &          │  │
│  │   Prekeys,   │  │  (Connection │  │  Tokens      │  │  Persistence       │  │
│  │   Identity,  │  │   Manager)   │  │  (15-min     │  │  (REST + WS push,  │  │
│  │   Envelopes) │  │              │  │   expiry)    │  │   offline queue)   │  │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  └─────────┬──────────┘  │
│         │                 │                 │                    │             │
│         └─────────────────┼─────────────────┼────────────────────┘             │
│                           ▼                 ▼                                  │
│                    ┌──────────────────────────────────┐                        │
│                    │       SQLAlchemy 2.0 + SQLite    │                        │
│                    │  ┌─────────┐ ┌────────┐ ┌──────┐  │                        │
│                    │  │ devices │ │ prekeys │ │msgs │  │                        │
│                    │  └─────────┘ └────────┘ └──────┘  │                        │
│                    └──────────────────────────────────┘                        │
└─────────────────────────────────────────────────────────────────────────────────┘
          │                    │                    │                    │
          ▼                    ▼                    ▼                    ▼
    ┌──────────┐        ┌──────────┐        ┌──────────┐        ┌──────────┐
    │ Alice    │        │ Bob      │        │ Alice    │        │ Bob      │
    │ Device 1 │        │ Device 1 │        │ Device 2 │        │ Device 2 │
    │ (browser)│        │ (browser)│        │ (mobile) │        │ (desktop)│
    └──────────┘        └──────────┘        └──────────┘        └──────────┘
```

### 2.3 Data Flow for 1:1 Encrypted Messaging

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│ Alice        │     │ FastAPI      │     │ Bob          │     │ FastAPI      │
│ (sender)     │     │ Backend      │     │ (recipient)  │     │ Backend      │
└──────┬───────┘     └──────┬───────┘     └──────┬───────┘     └──────┬───────┘
       │                    │                    │                    │
       │ 1. fetchPreKeyBundle(bob, device=1)    │                    │
       │───────────────────>│                    │                    │
       │<───────────────────│                    │                    │
       │                    │                    │                    │
       │ 2. establishSession() locally          │                    │
       │ (PQXDH key agreement, no network)      │                    │
       │                    │                    │                    │
       │ 3. send(Envelope{ciphertext, prekey_bundle, ...})          │
       │───────────────────>│                    │                    │
       │                    │                    │                    │
       │                    │ 4. Store envelope, push to Bob's WS    │
       │                    │───────────────────>│                    │
       │                    │<───────────────────│                    │
       │                    │                    │                    │
       │                    │                    │ 5. processIncomingEnvelope() locally
       │                    │                    │ (decrypt, verify MAC, ratchet)
       │                    │                    │                    │
       │                    │ 6. markDelivered(envelopeId)          │
       │                    │<───────────────────│                    │
       │                    │                    │                    │
       │ 7. send(Envelope{ciphertext, ...})                        │
       │<───────────────────│───────────────────│                    │
```

---

## 3. Backend Responsibilities

### 3.1 Participant Authentication

| Aspect | Design |
|--------|--------|
| **Current** | Unauthenticated UUID + display name |
| **Required** | Short-lived device tokens (JWT or opaque) issued after participant credential verification |
| **Token Lifetime** | 15 minutes (renewable) |
| **Storage** | In-memory token store with TTL; or signed JWT with participant_id + device_id claims |
| **WebSocket Handshake** | Token passed as query param `?device_token={token}`; validated on connect |

### 3.2 Device Registration

| Aspect | Design |
|--------|--------|
| **Registration Flow** | 1. Client calls `POST /api/v1/devices` with participant credentials → device token<br>2. Client calls `POST /api/v1/devices/{user_id}` with `DeviceRegistration` (deviceId, deviceType, encryptedDeviceName)<br>3. Backend assigns/validates `deviceId` (1-5), stores device record<br>4. Client calls `provisionIdentityKey` with identity + registrationId<br>5. Client uploads prekeys via `uploadPreKeys` |
| **Device ID Allocation** | Client proposes `deviceId` (1-5); backend accepts if available, else returns next available |
| **Registration ID** | Client-generated (1-16383); backend validates and stores |
| **Max Devices** | 5 per participant (per SDK limit) |
| **Device Status** | `enabled`, `last_seen_at`, `created_at` |

### 3.3 Device Identity Management

| Aspect | Design |
|--------|--------|
| **Identity Provisioning** | `POST /api/v1/identity/{user_id}/{device_id}` with `AccountIdentityProvisioning` (composite identity + registrationId) |
| **Identity Verification** | Backend enforces SDK contract: creates absent identity, accepts exact tuple match for linked devices, rejects different tuple without mutation |
| **Identity Rotation** | `PUT /api/v1/identity/{user_id}/{device_id}` with `AccountIdentityRotation` (compare-and-swap with `expectedCurrentCommitment`) |
| **Identity Retrieval** | `GET /api/v1/identity/{user_id}` returns primary device identity |

### 3.4 Prekey Management

| Aspect | Design |
|--------|--------|
| **Upload** | `POST /api/v1/prekeys/{user_id}/{device_id}` — batch upload of `PreKeyUpload[]` |
| **Fetch Bundle** | `GET /api/v1/prekeys/{user_id}/{device_id}/bundle?fetcherUserId=...` — atomic consume of one-time prekeys |
| **Atomic Consumption** | Single DB transaction: SELECT FOR UPDATE → mark consumed → return bundle |
| **Inventory** | `GET /api/v1/prekeys/{user_id}/{device_id}/inventory` — counts + signed/last-resort metadata |
| **Stale KEM Cleanup** | `POST /api/v1/prekeys/{user_id}/{device_id}/clear-stale-kem` |
| **Planned Publication** | `POST /api/v1/prekeys/{user_id}/{device_id}/planned` — client provides `PreKeyPublicationPlan` callback result |

### 3.5 Encrypted Envelope Submission

| Aspect | Design |
|--------|--------|
| **REST Endpoint** | `POST /api/v1/envelopes` with full `Envelope` |
| **Validation** | 1. Device token auth<br>2. `senderUserId` matches authenticated device<br>3. `recipientRegistrationId` matches stored device registration ID (STALE_DEVICE check)<br>4. `declaredDeviceIds` matches stored device list (DEVICE_SET_MISMATCH check) |
| **Idempotency** | `clientMessageId` deduplication (return existing if duplicate) |
| **Response** | `{ messageId, serverTimestamp, duplicate: boolean, expiresAt, deviceSetChecked: true }` |

### 3.6 Encrypted Envelope Delivery

| Aspect | Design |
|--------|--------|
| **WebSocket** | `/api/ws/conversations/{conversation_id}?device_token={token}` |
| **Push** | On envelope receipt, immediately push to all subscribed recipient device sockets |
| **Pull** | `GET /api/v1/envelopes/pull?since={timestamp}&device_id={id}` for reconnection sync |
| **Acknowledgement** | `POST /api/v1/envelopes/{envelope_id}/delivered` — marks envelope acknowledged |
| **Offline Storage** | Unacknowledged envelopes persisted for 30 days |

### 3.7 Delivery Acknowledgement

| Aspect | Design |
|--------|--------|
| **Client → Server** | `markDelivered(envelopeId)` via WebSocket or REST |
| **Server Behavior** | Marks envelope `acknowledged = true`; stops redelivery attempts |
| **Deduplication** | Duplicate acks are idempotent |

### 3.8 Device Discovery and Device-Set Comparison

| Aspect | Design |
|--------|--------|
| **Device List** | `GET /api/v1/devices/{user_id}` returns all devices with `deviceId`, `enabled`, `registrationId` |
| **Active Devices** | `GET /api/v1/devices/{user_id}/active` returns enabled devices for fan-out |
| **Device-Set Comparison** | On every `send()`, relay compares `declaredDeviceIds` (sorted) vs stored enabled device IDs (sorted)<br>Mismatch → `409 DEVICE_SET_MISMATCH` with declared vs actual in response |
| **Client Repair** | SDK receives `DEVICE_SET_MISMATCH`, re-fetches device list, rebuilds session, retries |

### 3.9 WebSocket Connection Management

| Aspect | Design |
|--------|--------|
| **Connection URL** | `ws://host/api/ws/conversations/{conversation_id}?device_token={token}` |
| **Authentication** | Device token validated on handshake; invalid → close 1008 |
| **Room Model** | Per-conversation rooms; participant can have multiple device connections |
| **Reconnection** | Exponential backoff (500ms → 10s max); pending messages re-sent on reconnect |
| **Connection State** | Broadcasts `connection_state` events (connected, reconnecting, stopped) |

### 3.10 Message Persistence

| Aspect | Design |
|--------|--------|
| **E2EE Messages** | Stored as opaque `envelope` BLOB + metadata; `is_e2ee = true`; `content` column unused for E2EE |
| **Plaintext Messages** | Existing `content` column preserved for backward compatibility; `is_e2ee = false` |
| **Retention** | 30 days for unacknowledged envelopes; acknowledged envelopes can be purged |
| **Indexes** | `(conversation_id, recipient_device_id)`, `(client_message_id)`, `(sender_device_id)` |

---

## 4. Security Boundaries

### 4.1 Data the Backend MUST NEVER Receive

| Forbidden Data | Enforcement |
|----------------|-------------|
| Private identity keys | Relay interface has no private key fields |
| Prekey private keys | Only public keys uploaded via `uploadPreKeys()` |
| Session keys | Generated client-side; never leave device |
| Message plaintext | Only `ciphertext` (opaque bytes) in `Envelope` |
| Shared secrets | Derived client-side only |
| Safety numbers | Computed client-side only |

### 4.2 Data the Backend DOES Receive

| Data | Purpose | Exposure |
|------|---------|----------|
| Composite identity public keys | `provisionIdentityKey`, `getIdentityKey` | Public |
| Prekey bundles (public) | `fetchPreKeyBundle`, `uploadPreKeys` | Public |
| Envelope ciphertext | `send()`, `subscribe()` | Opaque; metadata visible |
| Envelope metadata | Routing, timing, size, device IDs | Visible |
| Device registration IDs | `STALE_DEVICE` validation | Public |
| Device-set declarations | `declaredDeviceIds` in envelope | Visible |
| Device tokens | WebSocket handshake | Bearer auth |

---

## 5. Reusable vs. New Components

### 5.1 Reusable (Minimal Changes)

| Component | Changes Required |
|-----------|------------------|
| `Database` class | Add new models; keep session management |
| `ConnectionManager` | Extend for device-aware rooms; keep broadcast logic |
| `ChatRepository` | Add device/prekey/envelope methods; keep participant/conversation methods |
| `ParticipantService` | Keep for participant CRUD; add device token issuance |
| `ConversationService` | Keep for conversation management |
| WebSocket handshake | Add device token validation |
| Frontend `useChatSocket` | Replace plaintext send with envelope send; keep reconnection logic |
| Frontend `api.ts` | Add new endpoint functions; keep existing |

### 5.2 New Components (Required)

| Component | Purpose |
|-----------|---------|
| `Device` model + `DeviceService` | Device registry, identity, registration ID |
| `PreKey` model + `PreKeyService` | Prekey CRUD, atomic bundle fetch, inventory |
| `Envelope` model + `EnvelopeService` | Envelope persistence, routing, ack, pull |
| `DeviceToken` service | Short-lived JWT/opaque token issuance + validation |
| Device-set comparison middleware | Validates `declaredDeviceIds` on every send |
| STALE_DEVICE validation middleware | Validates `recipientRegistrationId` on every send |
| New REST endpoints | `/api/v1/devices`, `/api/v1/prekeys`, `/api/v1/identity`, `/api/v1/envelopes` |
| New WebSocket message types | `send_envelope`, `new_envelope`, `mark_delivered`, `pull_envelopes` |
| Frontend `useCryptoSocket` (new hook) | SDK initialization, envelope encryption/decryption, verification UI |

### 5.3 Components to Replace

| Component | Replacement |
|-----------|-------------|
| `MessageService.create()` plaintext path | `EnvelopeService.submit()` + `EnvelopeService.deliver()` |
| `MessageRead` schema | `EnvelopeRead` (opaque) + `ChatMessageRead` (decrypted, client-only) |
| WebSocket `send_message` handler | `send_envelope` handler |
| `chat_disclaimer` in UI | Per-conversation E2EE status indicator |

---

## 6. Configuration

### 6.1 Environment Variables

```bash
# Existing
ENTROCHAT_CHAT_DATABASE_URL=sqlite:///./data/entrochat_chat.db

# New
ENTROCHAT_DEVICE_TOKEN_SECRET=<32-byte base64>
ENTROCHAT_DEVICE_TOKEN_TTL_MINUTES=15
ENTROCHAT_ENVELOPE_RETENTION_DAYS=30
ENTROCHAT_MAX_DEVICES_PER_PARTICIPANT=5
```

### 6.2 Vite CSP (Frontend)

```typescript
// vite.config.ts
export default defineConfig({
  server: {
    headers: {
      'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self' ws: wss:; worker-src 'self' blob:;",
    },
  },
});
```

---

## 7. Migration Strategy (Preserving Existing Data)

### 7.1 Database Migrations

1. **Add `devices` table** — no foreign key to existing `participants` initially (add after data migration)
2. **Add `prekeys` table** — references `devices`
3. **Extend `messages` table** — add nullable columns: `sender_device_id`, `recipient_device_id`, `envelope` (BLOB), `is_e2ee`, `message_type`, `server_timestamp`, `declared_device_ids`, `recipient_registration_id`
4. **Migrate existing participants** — create default device (deviceId=1) for each existing participant
5. **Add foreign keys** — after data migration, add FK constraints

### 7.2 Backward Compatibility

- Existing plaintext messages remain readable via `GET /api/conversations/{id}/messages`
- New `is_e2ee` flag distinguishes E2EE vs plaintext
- Frontend shows warning banner for non-E2EE conversations
- Plaintext WebSocket endpoint preserved at `/api/ws/conversations/{id}?participant_id={id}` (legacy)

---

*End of PHASE11B1_BACKEND_ARCHITECTURE.md*