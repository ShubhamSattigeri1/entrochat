# E2EE Architecture Documentation

## Overview

This document describes the end-to-end encryption (E2EE) architecture implemented in EntroChat using `@open-e2ee/signal-protocol-sdk@15.0.0`.

## System Components

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           ENTROCHAT E2EE ARCHITECTURE                        │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────┐     ┌─────────────────────┐     ┌────────────────────┐  │
│  │  Alice's     │     │    FastAPI Relay    │     │   Bob's            │  │
│  │  Browser     │     │    (Untrusted)      │     │   Browser          │  │
│  ├──────────────┤     ├─────────────────────┤     ├────────────────────┤  │
│  │              │     │                     │     │                    │  │
│  │ ┌──────────┐ │     │ ┌────────────────┐  │     │ ┌──────────────┐  │  │
│  │ │Signal    │ │     │ │ Device Token   │  │     │ │Signal        │  │  │
│  │ │Protocol  │ │     │ │ Service        │  │     │ │Protocol      │  │  │
│  │ │Client    │ │     │ └────────────────┘  │     │ │Client        │  │  │
│  │ └────┬─────┘ │     │ ┌────────────────┐  │     │ └────┬─────────┘  │  │
│  │      │       │     │ │ Device Service │  │     │      │           │  │
│  │ ┌────▼─────┐ │     │ └────────────────┘  │     │ ┌────▼─────────┐  │  │
│  │ │IndexedDB │ │     │ ┌────────────────┐  │     │ │ IndexedDB    │  │  │
│  │ │Storage   │ │     │ │ PreKey Service │  │     │ │ Storage      │  │  │
│  │ │(Isolated)│ │     │ └────────────────┘  │     │ │ (Isolated)   │  │  │
│  │ └──────────┘ │     │ ┌────────────────┐  │     │ └──────────────┘  │  │
│  │              │     │ │ Identity       │  │     │                 │  │  │
│  │ ┌──────────┐ │     │ │ Service        │  │     │ ┌──────────────┐  │  │
│  │ │Relay     │ │     │ └────────────────┘  │     │ │ Relay        │  │  │
│  │ │Adapter   │─┼────▶│ ┌────────────────┐  │◀───▶│ │ Adapter      │  │  │
│  │ └──────────┘ │     │ │ Envelope       │  │     │ └──────────────┘  │  │
│  │              │     │ │ Service        │  │     │                 │  │  │
│  │ ┌──────────┐ │     │ └────────────────┘  │     │ ┌──────────────┐  │  │
│  │ │WebSocket │ │     │ ┌────────────────┐  │     │ │ WebSocket    │  │  │
│  │ │Connection│─┼────▶│ │ SQLite DB      │  │◀───▶│ │ Connection   │  │  │
│  │ └──────────┘ │     │ │ (Ciphertext    │  │     │ └──────────────┘  │  │
│  └──────────────┘     │ │  Only)         │  │     └──────────────────┘  │  │
│                       │ └────────────────┘  │                           │  │
│                       └─────────────────────┘                           │  │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Trust Boundaries

### Client Device (Trusted)
- Private identity keys (Ed25519, X25519)
- Private prekey keys (EC, KEM)
- Session keys (chain keys, message keys)
- Shared secrets (PQXDH SK, ratchet secrets)
- Message plaintext
- Safety numbers / fingerprints

### FastAPI Relay (Untrusted)
- Public identity keys
- Public prekey bundles
- Envelope ciphertext (opaque)
- Envelope metadata (routing, timing, device IDs)
- Device tokens (hashed)

**The backend MUST NEVER receive:** Private keys, session keys, plaintext, shared secrets.

## Cryptographic Protocol

### Signal Protocol Configuration
- **Post-Quantum**: PQXDH (ML-KEM-1024 + X25519) — Required
- **Ratchet**: Double Ratchet + SPQR (Braid mode) — Required
- **Content Recovery**: `allow-co-located-key` (14-day retention)
- **Identity**: Composite Identity V1 (X25519 + Ed25519)

### Key Hierarchy

```
Identity Key Pair (Long-term)
├── X25519 (DH) — Key agreement
└── Ed25519 (Signing) — Authentication

Prekeys (Medium-term)
├── EC Signed Prekey (rotates ~weekly)
├── EC One-Time Prekeys (consumed once)
├── KEM Last-Resort Prekey (PQ, single use)
└── KEM One-Time Prekeys (PQ, consumed once)

Session Keys (Ephemeral)
├── Root Key (from PQXDH)
├── Chain Keys (sending/receiving)
└── Message Keys (per-message)
```

## Device Registration Flow

```
1. Client → POST /api/v1/auth/device-token
   Input: { user_id, device_id, credentials }
   Output: { device_token, expires_in_seconds: 900 }

2. Client → POST /api/v1/devices/{user_id}
   Input: { device_id?, device_type, encrypted_device_name_b64? }
   Output: { device_id, registered: true }

3. Client → POST /api/v1/identity/{user_id}/{device_id}
   Input: { identity: { x25519, ed25519 }, registration_id, identity_type }
   Output: { provisioned: true }

4. Client → POST /api/v1/prekeys/{user_id}/{device_id}
   Input: [ { type, key_id, public_key, signature? } ]
   Output: { uploaded: N }

5. Client → initializeCryptoClient() → syncToServer() → startRelaySubscription()
```

## Prekey Management

### Prekey Types
| Type | Algorithm | Lifetime | Consumption |
|------|-----------|----------|-------------|
| `ecSignedPreKey` | X25519 + Ed25519 sig | ~7 days | Not consumed |
| `ecPreKey` (OT) | X25519 | Single use | Atomic consume |
| `kemLastResortPreKey` | ML-KEM-1024 + Ed25519 sig | ~7 days | Not consumed |
| `kemOneTimePreKey` | ML-KEM-1024 | Single use | Atomic consume |

### Atomic Bundle Fetch
```
GET /api/v1/prekeys/{user_id}/{device_id}/bundle?fetcher={fetcher_user_id}

Transaction:
1. SELECT FOR UPDATE all prekeys for device
2. Find unconsumed EC one-time → mark consumed
3. Find unconsumed KEM one-time → mark consumed
4. Get EC signed prekey (not consumed)
5. Get KEM last-resort prekey (not consumed)
6. Return PreKeyBundle
7. COMMIT
```

## Envelope Relay

### Envelope Structure
```typescript
interface Envelope {
  targetUserId: string;
  targetDeviceId: number;
  senderUserId: string;
  senderDeviceId: number;
  ciphertext: string;           // base64
  messageType: 'ciphertext' | 'prekey_bundle' | 'sender_key' | 'unidentified_sender' | 'retry_request';
  deliveryClass: 'user-visible' | 'background-sync' | 'ephemeral';
  contentKind?: 'message' | 'receipt';
  timestamp: number;            // client timestamp (ms)
  clientMessageId?: string;     // UUID for idempotency
  declaredDeviceIds?: number[]; // sorted enabled device IDs
  recipientRegistrationId?: number; // for STALE_DEVICE check
  contentHint?: 'Default' | 'Resendable' | 'Implicit';
}
```

### Validation Pipeline
```
POST /api/v1/envelopes
1. Verify device token (auth)
2. Validate sender_user_id matches authenticated device
3. Validate recipient device exists and enabled
4. STALE_DEVICE: recipient_registration_id == stored registration_id
5. DEVICE_SET_MISMATCH: declared_device_ids == stored enabled device IDs
6. Idempotency: client_message_id not already stored
7. Store envelope (status: pending)
8. Broadcast to recipient WebSocket connections
9. Return { message_id, server_timestamp, duplicate, expires_at, ... }
```

### Delivery Acknowledgment
```
POST /api/v1/envelopes/{envelope_id}/delivered
or WebSocket: { type: 'mark_delivered', envelope_id }

→ Marks envelope status = 'acknowledged', acknowledged_at = now()
→ Stops redelivery attempts
→ Idempotent
```

### Reconnection Sync
```
GET /api/v1/envelopes/pull?since={timestamp}&device_id={id}&limit=100

Returns: { envelopes: Envelope[], next_since?: number }
```

## WebSocket Protocol

### Client → Server
```typescript
// Authenticate
WS /api/v1/ws/conversations/{conv_id}?device_token={token}

// Send envelope
{ type: 'send_envelope', envelope: Envelope }

// Mark delivered
{ type: 'mark_delivered', envelope_id: string }
```

### Server → Client
```typescript
// Connected
{ type: 'connected', conversation_id, user_id, device_id }

// New envelope
{ type: 'new_envelope', envelope: Envelope }

// Envelope ack
{ type: 'envelope_ack', client_message_id, duplicate, message_id, server_timestamp }

// Connection state
{ type: 'connection_state', state: 'connected' | 'reconnecting' | 'stopped', reason? }

// Error
{ type: 'error', code: string, detail: string }
```

## Database Schema

### devices
```sql
CREATE TABLE devices (
    user_id VARCHAR(36) NOT NULL,
    device_id INTEGER NOT NULL CHECK (device_id BETWEEN 1 AND 5),
    registration_id INTEGER NOT NULL CHECK (registration_id BETWEEN 1 AND 16383),
    identity_key_b64 TEXT NOT NULL,
    device_type VARCHAR(20) DEFAULT 'web',
    encrypted_device_name_b64 TEXT,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL,
    last_seen_at DATETIME,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (user_id, device_id),
    FOREIGN KEY (user_id) REFERENCES participants(id) ON DELETE CASCADE
);
```

### prekeys
```sql
CREATE TABLE prekeys (
    user_id VARCHAR(36) NOT NULL,
    device_id INTEGER NOT NULL,
    key_type VARCHAR(30) NOT NULL,
    key_id INTEGER NOT NULL,
    public_key_b64 TEXT NOT NULL,
    signature_b64 TEXT,
    created_at DATETIME NOT NULL,
    expires_at DATETIME NOT NULL,
    consumed BOOLEAN NOT NULL DEFAULT FALSE,
    consumed_at DATETIME,
    consumed_by_fetcher_id VARCHAR(36),
    PRIMARY KEY (user_id, device_id, key_type, key_id),
    FOREIGN KEY (user_id, device_id) REFERENCES devices(user_id, device_id) ON DELETE CASCADE
);
```

### envelopes
```sql
CREATE TABLE envelopes (
    id VARCHAR(36) PRIMARY KEY,
    conversation_id VARCHAR(36) NOT NULL,
    sender_user_id VARCHAR(36) NOT NULL,
    sender_device_id INTEGER NOT NULL,
    target_user_id VARCHAR(36) NOT NULL,
    target_device_id INTEGER NOT NULL,
    payload JSON NOT NULL,
    status VARCHAR(20) DEFAULT 'pending',
    delivery_class VARCHAR(30) DEFAULT 'user-visible',
    content_kind VARCHAR(20),
    message_type VARCHAR(30) NOT NULL,
    client_message_id VARCHAR(36),
    declared_device_ids TEXT,
    recipient_registration_id INTEGER,
    created_at DATETIME NOT NULL,
    server_timestamp DATETIME NOT NULL,
    delivered_at DATETIME,
    acknowledged_at DATETIME,
    expires_at DATETIME NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);
```

### device_tokens
```sql
CREATE TABLE device_tokens (
    token_hash VARCHAR(64) PRIMARY KEY,  -- SHA-256 hex
    user_id VARCHAR(36) NOT NULL,
    device_id INTEGER NOT NULL,
    issued_at DATETIME NOT NULL,
    expires_at DATETIME NOT NULL,
    revoked BOOLEAN NOT NULL DEFAULT FALSE,
    FOREIGN KEY (user_id, device_id) REFERENCES devices(user_id, device_id) ON DELETE CASCADE
);
```

### messages (extended)
```sql
-- Added columns:
sender_device_id INTEGER,
recipient_device_id INTEGER,
envelope BLOB,
is_e2ee BOOLEAN DEFAULT FALSE,
message_type VARCHAR(30),
server_timestamp DATETIME,
delivery_class VARCHAR(30),
content_kind VARCHAR(20),
declared_device_ids TEXT,
recipient_registration_id INTEGER
```

## Security Considerations

### Content Recovery Mode
- **Mode**: `allow-co-located-key`
- **Storage**: IndexedDB with record-cipher (AES-256-GCM)
- **Key Custody**: Same-origin (key stored in same database)
- **Protection Level**: `co-located`
- **Threats Mitigated**: Network eavesdropping, server compromise, relay compromise
- **Threats NOT Mitigated**: XSS, malicious extensions, compromised OS/user account

### Device Token Security
- Opaque token: `secrets.token_urlsafe(32)`
- Stored: `SHA-256(token)` as `token_hash`
- TTL: 15 minutes
- Revoked on: Device removal, explicit revocation, expiry
- Transport: Bearer header (REST), query param (WebSocket)

### Identity Verification
- Safety numbers: 60-digit numeric + emoji fingerprint
- Generated via `client.verify(userId)` → `SafetyNumber`
- Confirmed via `client.confirmSafetyNumber(confirmation)`
- Pinned on first verification; changes trigger `onIdentityChanged` hook

---

*End of E2EE_ARCHITECTURE.md*