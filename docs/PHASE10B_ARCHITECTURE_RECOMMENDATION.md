# Phase 10B — Architecture Recommendation

**Date:** 2026-12-02  
**Status:** Recommendation for controlled implementation prototype.  
**Decision:** **CONDITIONAL GO** for `@open-e2ee/signal-protocol-sdk` (pending license clarification).

---

## 1. Recommended Candidate

### `@open-e2ee/signal-protocol-sdk` (v2.0.x)

**Primary rationale:** Best fit for EntroChat's 1:1 chat with custom FastAPI relay.

| Factor | Assessment |
|--------|------------|
| **Protocol fit** | Signal Protocol designed for asynchronous 1:1; native optimization |
| **Abstraction level** | High-level client SDK (handles sessions, ratchets, rotation) |
| **Browser integration** | Pure TypeScript, Vite-compatible, no WASM |
| **Relay integration** | Explicit `SignalProtocolRelayServer` adapter contract |
| **Storage** | `webSqliteStore` (SQLCipher WASM) or custom adapter |
| **Verification** | Safety numbers built-in (60-digit comparison) |
| **Post-quantum** | PQXDH + ML-KEM-768 default, fails closed |
| **License** | **BLOCKER:** npm says AGPL-3.0-or-later; GitHub says MIT/Apache-2.0 |

---

## 2. Independent Security Evidence

| Evidence | Status | Notes |
|----------|--------|-------|
| **Independent firm audit** | ❌ NONE | "Reviewed continuously by adversarial AI agents; not audited by any independent firm" |
| **Academic protocol proofs** | ✅ INDIRECT | Signal Protocol (X3DH, Double Ratchet) has extensive formal verification; PQXDH analysis exists |
| **Implementation review** | ❌ NONE | Engineering tests private; methodology published |
| **Vulnerability disclosure** | ✅ YES | SECURITY.md defines private reporting process |
| **OpenE2EE Relay audit** | ❌ NONE | Not applicable (self-hosted relay) |

**Assessment:** Acceptable for **research prototype only**. Not sufficient for production deployment without independent audit.

---

## 3. Required Architectural Changes

### 3.1 Backend (FastAPI)

#### New REST Endpoints (`SignalProtocolRelayServer` implementation)

```
POST   /api/v1/devices/{user_id}/prekey-bundle          # Upload signed prekey bundle
GET    /api/v1/devices/{user_id}/prekey-bundle          # Fetch bundle for session init
POST   /api/v1/envelopes                                # Deliver envelope (to device)
GET    /api/v1/envelopes?user_id={id}&since={seq}       # Pull missed envelopes
DELETE /api/v1/devices/{user_id}/stale                  # Cleanup stale devices
```

#### WebSocket Changes

- **`send_message` payload:** Add `recipient_device_id`, `sender_device_id`, `envelope` (opaque base64)
- **`new_message` payload:** Include envelope + sender device ID
- **`message_ack` payload:** Include envelope digest for deduplication

#### Database Schema Migration

```sql
-- New columns on messages table
ALTER TABLE messages ADD COLUMN sender_device_id TEXT;
ALTER TABLE messages ADD COLUMN recipient_device_id TEXT;
ALTER TABLE messages ADD COLUMN envelope BLOB;  -- replaces content for E2EE messages
ALTER TABLE messages ADD COLUMN is_e2ee BOOLEAN DEFAULT FALSE;

-- New device registry
CREATE TABLE devices (
    user_id TEXT NOT NULL REFERENCES participants(id),
    device_id TEXT NOT NULL,
    identity_key_public BLOB NOT NULL,
    prekey_bundle BLOB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    PRIMARY KEY (user_id, device_id)
);

-- Index for envelope delivery
CREATE INDEX idx_envelopes_recipient ON envelopes(recipient_user_id, recipient_device_id, sequence);
```

#### Membership Model

- **Participant** (existing) = human identity (UUID + display name)
- **Device** (new) = cryptographic identity per browser/profile
- **Conversation** (existing) = 1:1 chat between two participants
- **Session** = Signal Protocol session between two devices

### 3.2 Frontend (React + Vite)

#### New Dependencies

```json
{
  "@open-e2ee/signal-protocol-sdk": "^2.0.0",
  "idb": "^8.0.0"  // for webSqliteStore OPFS/IndexedDB
}
```

#### CSP Configuration (vite.config.ts)

```typescript
// Required for webSqliteStore SQLCipher WASM
server: {
  headers: {
    'Content-Security-Policy': "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:;"
  }
}
```

#### Storage Adapter

```typescript
// src/crypto/storage.ts
import { webSqliteStore } from '@open-e2ee/signal-protocol-sdk/local/store/web-sqlite';

export async function createStorage() {
  return await webSqliteStore({
    databaseName: 'entrochat-signal-protocol',
    // vault: browser Web Crypto or platform-specific
  });
}
```

#### Relay Adapter

```typescript
// src/crypto/relay.ts
import type { SignalProtocolRelayServer } from '@open-e2ee/signal-protocol-sdk/remote/relay/types';

export function createRelayAdapter(apiBase: string): SignalProtocolRelayServer {
  return {
    async registerDevice(userId, params) {
      await fetch(`${apiBase}/devices/${userId}/prekey-bundle`, {
        method: 'POST',
        body: JSON.stringify(params),
      });
    },
    async fetchPreKeyBundle(userId) {
      const res = await fetch(`${apiBase}/devices/${userId}/prekey-bundle`);
      return res.json();
    },
    async sendEnvelope(envelope) {
      await fetch(`${apiBase}/envelopes`, {
        method: 'POST',
        body: JSON.stringify(envelope),
      });
    },
    async pullEnvelopes(userId, since) {
      const res = await fetch(`${apiBase}/envelopes?user_id=${userId}&since=${since}`);
      return res.json();
    },
    // ... other interface methods
  };
}
```

#### Client Initialization

```typescript
// src/crypto/client.ts
import { createSignalProtocolClient } from '@open-e2ee/signal-protocol-sdk';
import { createStorage } from './storage';
import { createRelayAdapter } from './relay';

export async function createEntrochatSignalClient(
  participantId: string,
  deviceId: string
) {
  const storage = await createStorage();
  const relay = createRelayAdapter('/api/v1');

  const client = await createSignalProtocolClient({
    identity: { userId: participantId, deviceId },
    adapters: { storage, relay },
  });

  // Register this device
  await client.syncToServer();

  return client;
}
```

#### ChatScreen Integration

```typescript
// Modified sendMessage in useChatSocket or ChatScreen
async function sendEncryptedMessage(client, recipientParticipantId, content) {
  // recipientParticipantId → resolve to deviceId(s) via relay
  const result = await client.send(recipientParticipantId, new TextEncoder().encode(content));
  // result.envelope sent via WebSocket send_message
}

// Incoming envelope handling
client.registerHook('onMessageDecrypted', (message) => {
  // message: { senderUserId, senderDeviceId, plaintext, timestamp }
  // Append to React state for rendering
});
```

### 3.3 Verification UI

```tsx
// SafetyNumberDisplay.tsx
function SafetyNumberDisplay({ client, contactUserId }) {
  const [safetyNumber, setSafetyNumber] = useState<string>();
  
  useEffect(() => {
    client.getSafetyNumber(contactUserId).then(setSafetyNumber);
  }, [client, contactUserId]);

  return (
    <div className="safety-number">
      <p>Verify with contact:</p>
      <code>{safetyNumber?.match(/.{1,5}/g)?.join(' ')}</code>
      <button onClick={() => client.markVerified(contactUserId)}>
        Mark Verified
      </button>
    </div>
  );
}
```

---

## 4. Backend as Ciphertext-Only Relay — Confirmed

| Data | Backend Receives | Backend Stores |
|------|------------------|----------------|
| Message plaintext | ❌ NEVER | ❌ NEVER |
| Device private keys | ❌ NEVER | ❌ NEVER |
| Session keys | ❌ NEVER | ❌ NEVER |
| Identity private keys | ❌ NEVER | ❌ NEVER |
| Prekey bundles (public) | ✅ YES | ✅ YES |
| Envelopes (opaque) | ✅ YES | ✅ YES |
| Envelope metadata | ✅ YES (routing, timing, size) | ✅ YES |
| Safety numbers | ❌ NEVER | ❌ NEVER |

**Verification:** The `SignalProtocolRelayServer` interface has no private-key fields. All cryptographic operations occur in client SDK.

---

## 5. Remaining Risks

| Risk | Severity | Mitigation |
|------|----------|------------|
| **License ambiguity** | CRITICAL | Contact maintainers; obtain written clarification before any integration |
| **No independent audit** | HIGH | Document as research prototype; plan audit before production |
| **Browser crypto limitations** | MEDIUM | Acknowledge in threat model (no constant-time, same-process leakage) |
| **SQLCipher WASM CSP** | MEDIUM | Configure `wasm-unsafe-eval`; test in target browsers |
| **Device loss/recovery** | HIGH | Design offline/transfer behavior per OpenE2EE guide; no built-in escrow |
| **Multi-device sync** | MEDIUM | SESAME supported; implement later phase |
| **Relay availability** | MEDIUM | Implement envelope persistence + pull for offline delivery |
| **Prekey exhaustion** | LOW | SDK handles replenishment; monitor via headless task |

---

## 6. Exact Next Task

**Task:** Resolve license discrepancy and create minimal integration prototype.

### Step 1: License Clarification (BLOCKER)
- Open GitHub issue on `open-e2ee/signal-protocol-js` requesting license clarification
- Reference: npm shows AGPL-3.0-or-later; README shows MIT/Apache-2.0
- **Do not proceed** until written confirmation received

### Step 2: Minimal Prototype (if license permits)
1. Add `@open-e2ee/signal-protocol-sdk` + `idb` to frontend `package.json`
2. Configure Vite CSP for `wasm-unsafe-eval`
3. Implement `inMemoryStore` + `inMemoryRelay` prototype (no backend changes)
4. Verify Alice/Bob encryption/decryption in browser console
5. Implement `SignalProtocolRelayServer` on FastAPI
6. Migrate SQLite schema (devices, envelopes, is_e2ee flag)
7. Wire WebSocket envelope delivery
8. Build safety number verification UI
9. Run full Alice→Bob→Alice E2E test through custom relay

### Step 3: Security Validation
- Verify no plaintext in backend logs, SQLite, WebSocket frames
- Test untrusted identity error handling
- Test reconnection with pending envelopes
- Document threat model boundaries

---

## 7. Decision Summary

| Decision | Rationale |
|----------|-----------|
| **CONDITIONAL GO** for `@open-e2ee/signal-protocol-sdk` | Best 1:1 fit, SDK abstraction, browser-native, custom relay support |
| **NO-GO** for `ts-mls` | Group-oriented, low-level API, no storage/relay abstraction, no verification UX |
| **NO-GO** for OpenMLS (WASM) | Experimental WASM, high integration effort, no TS bindings, group-oriented |

**Final recommendation:** Proceed with `@open-e2ee/signal-protocol-sdk` **only after** license resolves to MIT/Apache-2.0. If license is AGPL-3.0, **NO-GO** — evaluate commercial license or alternative.

---

*End of PHASE10B_ARCHITECTURE_RECOMMENDATION.md*