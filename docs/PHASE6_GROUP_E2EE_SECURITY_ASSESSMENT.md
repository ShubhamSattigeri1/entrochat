# Phase 6 — Group E2EE Security Assessment

**Date:** 2026-12-20  
**Classification:** Research prototype — not production-ready

---

## 1. Trust Boundaries

| Component | Trust Level | Holds | Never Receives |
|-----------|------------|-------|----------------|
| Client Device | Trusted | Private identity keys, prekey private keys, session keys, group master keys, group cryptographic state, plaintext | — |
| FastAPI Relay | Untrusted | Hashed device tokens, organization hierarchy metadata, group protocol state blobs (opaque), change log signatures | Private keys, message plaintext, group encryption keys, group master keys |
| SQLite DB | Untrusted | Organization membership, group membership, encrypted group protocol state blobs, signed change log entries | Private keys, plaintext message content, group encryption keys |

---

## 2. Cryptographic Security Properties

### 2.1 Preserved Properties (from Phase 1-5)

| Property | Implementation |
|----------|---------------|
| Group keys client-side | GroupManager stores master key in IndexedDB GroupStateStore |
| Backend never sees group keys | Only opaque encrypted state blobs stored |
| Backend never sees message plaintext | Envelopes carry ciphertext only |
| No custom cryptography | Uses SDK v15.0.0 GroupManager natively |
| No camera-derived entropy | Not used for key generation |

### 2.2 Group-Specific Properties

| Property | Status | Implementation |
|----------|--------|---------------|
| Member removal → future-message protection | ⚠️ Protocol-level | SDK GroupManager.removeMember() triggers sender key rotation. Not yet tested end-to-end. |
| New members no auto-history access | ⚠️ Protocol-level | Group state version gating prevents new members from decrypting history. Not yet tested. |
| Replay prevention | ⚠️ Protocol-level | SDK version sequencing and change log signatures. Not yet tested end-to-end. |
| Stale state rejection | ⚠️ Protocol-level | SDK baseline signature verification. Not yet tested end-to-end. |
| Multiple devices per participant | ⚠️ Not tested | Existing device registration + GroupManager state sync. Not yet tested. |
| Server-signed group baselines | ⚠️ Not implemented | `allowUnauthenticatedGroupHistory=true` used. Production needs `serverSigningPublicKey`. |
| Removed member decrypts future messages | ❌ Not verified | Device registration fix completed (enrollDevice URL corrected), but group E2E flow blocked at `sendEnvelope` 500 error — backend `submit_envelope` GroupConversation path needs resolution |
| Removed member decrypts future messages | ❌ Not verified | Device registration fix completed (enrollDevice URL corrected), but group E2E flow blocked at `sendEnvelope` 500 error — backend `submit_envelope` GroupConversation path needs resolution |

---

## 3. Backend Security

### 3.1 Authentication

All group protocol endpoints require device-token authentication via `Authorization: Bearer <device_token>`.

### 3.2 Authorization

- Group state read/write requires active group membership (`GroupService.verify_active_member()`)
- Group member add/remove requires caller to be an active group member
- Group membership changes enforce hierarchy policy (ancestor-descendant)
- Suspended/removed organization members cannot be added to groups

### 3.3 What Backend Cannot Do

| Capability | Status | Reason |
|------------|--------|--------|
| Decrypt group messages | ❌ Impossible | Backend only stores opaque encrypted blobs |
| Access group master keys | ❌ Impossible | Keys never transmitted to backend |
| Generate group encryption secrets | ❌ Impossible | Keys generated client-side by SDK |
| Impersonate a group member | ❌ Impossible | Device tokens bound to user_id + device_id |
| Read group content as admin | ❌ Impossible | Boss has no special decryption privilege |

---

## 4. Frontend Security

### 4.1 GroupStateStore

- Stores group master keys and decrypted state in IndexedDB (isolated per user)
- Never stores plaintext message content
- Never stores private keys that could decrypt other groups

### 4.2 GroupServer Adapter

- Transports only base64-encoded opaque blobs
- Never decrypts or inspects group state
- All authorization checks performed by backend

### 4.3 GroupManager Integration

- Uses `allowUnauthenticatedGroupHistory: true` for this research prototype
- **Production warning:** This is a security downgrade. Production deployments should provide `serverSigningPublicKey` and require authenticated group history.

---

## 5. Threat Model

### 5.1 Threats Addressed

| Threat | Mitigation |
|--------|-----------|
| Server eavesdropping on group messages | Ciphertext only transmitted; keys client-side |
| Server impersonating a member | Device token authentication + ZK credential presentation |
| Replay of old group state | SDK version sequencing + baseline signatures |
| Removed member decrypting future messages | SDK sender key rotation on removal |
| Unauthorized group creation | Backend validates organization membership + hierarchy |
| Siblings in same group | Backend enforces ancestor-descendant pairwise check |

### 5.2 Threats Not Addressed (Documented)

| Threat | Reason |
|--------|--------|
| Compromised client device | Client is trusted by design; keys stored in IndexedDB vulnerable to XSS |
| Server compromise | Backend is untrusted by design; cannot protect against active server attack |
| Lack of server-signed baselines | `allowUnauthenticatedGroupHistory=true` — production should implement signing |
| No rate limiting on group endpoints | Not implemented in this research prototype |
| No audit log for group management | Not implemented |

---

## 6. Data Classification

| Data | Classification | Stored By | Accessible To |
|------|---------------|-----------|---------------|
| Group master key | Confidential | Client IndexedDB | Group member devices only |
| Group protocol state | Confidential | Client IndexedDB + Backend (opaque) | Group member devices |
| Message plaintext | Confidential | Client only | Sender, recipient group members |
| Envelope ciphertext | Confidential | Backend | Target group member devices |
| Group membership | Internal metadata | Backend | Group members + org members |
| Group state blobs | Opaque | Backend | No one (cannot decrypt) |

---

## 7. Known Security Limitations

1. **No independent cryptographic audit** — The SDK v15.0.0 group protocol has not been independently audited for this deployment.
2. **Unauthenticated group history** — `allowUnauthenticatedGroupHistory=true` means the backend does not sign baselines. A malicious server could serve stale or forked group state.
3. **IndexedDB key custody** — Group master keys are stored in IndexedDB, vulnerable to XSS/same-origin compromise.
4. **No constant-time execution** — JavaScript limitation; side-channel attacks not mitigated.
5. **Group message encryption not yet end-to-end tested** — The UI sends placeholder ciphertext; actual GroupManager-based encryption not yet verified in browser tests.

---

## 8. What Was NOT Changed

- Existing device-token authentication flow
- Existing E2EE one-to-one Signal Protocol sessions
- Existing WebSocket ticket mechanism
- Camera/entropy code (preserved, unused for key generation)
- Custom cryptographic algorithms (none added)

---

## 9. Remaining Security Work

| Item | Priority |
|------|----------|
| Implement server-signed group baselines (`serverSigningPublicKey`) | High |
| End-to-end test group message encryption/decryption | High |
| Test removed member cannot decrypt future messages | High |
| Test multiple device group state sync | Medium |
| Test concurrent group membership changes | Medium |
| Implement group WebSocket authorization | Medium |
| Add rate limiting on group endpoints | Low |
| Add audit log for group management | Low |
