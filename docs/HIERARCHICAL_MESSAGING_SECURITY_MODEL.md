# Hierarchical Messaging Security Model

**Date:** 2026-12-20  
**Status:** ✅ Backend security implemented  
**Classification:** Research prototype — not production-ready

---

## 1. Trust Boundaries

| Component | Trust Level | Holds | Never Receives |
|-----------|------------|-------|----------------|
| Client Device | Trusted | Private identity keys, prekey private keys, session keys, plaintext, group cryptographic state | — |
| FastAPI Relay | Untrusted | Hashed device tokens, organization hierarchy metadata, ciphertext envelopes | Private keys, message plaintext, group secrets |
| SQLite DB | Untrusted | Organization membership, ciphertext envelopes, routing metadata | Private keys, plaintext message content |

---

## 2. Authentication & Authorization

### 2.1 Device Token Authentication

All API and WebSocket endpoints require device-token authentication via
`Authorization: Bearer <device_token>`. Device tokens are:

- Bound to a specific (user_id, device_id) pair
- Issued only after successful enrollment (enrollment token verification)
- Short-lived (15-minute TTL)
- Revocable
- Checked on every request

### 2.2 Boss-Only Authorization

Organization management endpoints verify that the authenticated user is the
`owner_user_id` of the organization (`_require_organization_owner`). Non-owner
users receive `403 NotOrganizationOwner`.

### 2.3 Contact Authorization

The `ContactAuthorizationService.can_contact()` function enforces:

1. Both users belong to the same organization (when org-aware)
2. Both memberships are active
3. One user is an ancestor of the other (tree traversal)
4. Not self-contact

Enforced on:
- `POST /api/conversations/between` (conversation creation)
- Contact discovery endpoints
- WebSocket connections (via existing ticket mechanism + membership validation)

Backward compatibility: users not in any organization can contact each other.

---

## 3. Boss Limitations (Explicitly NOT Allowed)

The root boss **cannot**:

- Access another user's private messages (E2EE — backend never sees plaintext)
- Read private encryption keys (stored client-side in IndexedDB)
- Impersonate another user (device tokens are bound to user_id + device_id)
- Generate decryption keys for other participants (each device generates its own)
- Read group conversations merely because they are above participants in the hierarchy (group keys are client-side)

Management actions are auditable by design (organization metadata changes are
tracked in `organization_members.status` and `updated_at`), but no message
content or secrets are recorded in logs.

---

## 4. Group Security Properties

### 4.1 Planned (SDK v15 GroupManager)

- Group cryptographic state remains client-side
- Backend relays encrypted group state only
- Only current authorized members receive cryptographic material
- Member removal triggers group state rekeying (removed member cannot decrypt future messages)
- New members do not automatically access history
- Membership version incremented on every change

### 4.2 Not Yet Implemented

Group E2EE is confirmed feasible via `@open-e2ee/signal-protocol-sdk` v15.0.0
`GroupManager` API but not yet implemented in this codebase.

---

## 5. WebSocket Security

- Direct conversation access requires valid device token + conversation membership
- E2EE WebSocket uses single-use tickets (consumed on connect)
- Ticket expiration and replay protection intact
- Suspended/removed users cannot obtain new valid device tokens
- WebSocket subscriptions cannot bypass REST authorization (same device-token check)
- Conversation identifiers cannot be used to access another user's conversations
- Sender user_id and device_id validated per envelope

---

## 6. Data Classification

| Data | Classification | Stored By | Accessible To |
|------|---------------|-----------|---------------|
| Message plaintext | Confidential | Client only | Sender, recipient devices |
| Private keys | Confidential | Client IndexedDB | Owning device only |
| Organization hierarchy | Internal metadata | Backend | Org members (via API) |
| Group membership | Internal metadata | Backend | Group members |
| Device tokens | Confidential (hashed) | Backend (hash only) | Authenticated device |
| Envelope ciphertext | Confidential | Backend | Target device only |

---

## 7. Known Security Limitations

- No independent cryptographic audit
- No rate limiting on organization management endpoints
- No audit log table for management actions (planned)
- Hierarchy metadata visible to backend (by design)
- No transport-layer security beyond HTTPS/WSS (deployment concern)
- No constant-time execution guarantees (JavaScript limitation)
- XSS/same-origin compromise would expose client-side keys (browser limitation)

---

## 8. What Was NOT Changed

- Existing device-token authentication flow
- Existing E2EE one-to-one Signal Protocol sessions
- Existing WebSocket ticket mechanism
- Camera/entropy code (preserved, unused for key generation)
- Custom cryptographic algorithms (none added)
