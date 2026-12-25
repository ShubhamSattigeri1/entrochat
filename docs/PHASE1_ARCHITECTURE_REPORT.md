# Phase 1 — Repository Inspection and Architecture Report

**Date:** 2026-12-20  
**Status:** ✅ Complete  
**Scope:** EntroChat research prototype — existing codebase inspection for hierarchical E2EE messaging extension

---

## 1. Existing Architecture Summary

### 1.1 Backend (Python / FastAPI / SQLAlchemy / SQLite / Alembic)

| Component | Location | Description |
|-----------|----------|-------------|
| App factory | `src/entrochat/messaging/main.py` | FastAPI app, CORS, `/healthz`, `/api` router, websocket router |
| Database | `src/entrochat/messaging/database.py` | SQLAlchemy engine, session context, `create_schema()` |
| Models | `src/entrochat/messaging/models.py` | Participant, Conversation, ConversationParticipant, Message, Device, PreKey, Envelope, DeviceToken |
| Repository | `src/entrochat/messaging/repository.py` | ChatRepository — CRUD queries |
| Services | `src/entrochat/messaging/services.py` | ParticipantService, DeviceTokenService, DeviceService, ConversationService, MessageService, EnvelopeService, PreKeyService, IdentityService |
| Routes | `src/entrochat/messaging/routes.py` | REST routes under `/api` prefix |
| Auth | `src/entrochat/messaging/auth.py` | `authenticate_device()`, `optional_bearer_credential()`, `bearer_credential()` |
| Errors | `src/entrochat/messaging/errors.py` | ChatError hierarchy (Unauthenticated, TokenExpired, TokenRevoked, DeviceTokenInvalid, ParticipantNotFound, etc.) |
| WebSocket | `src/entrochat/messaging/websocket_routes.py` | Legacy plaintext WS + E2EE WS with single-use tickets |
| Connection manager | `src/entrochat/messaging/connection_manager.py` | Room-based WebSocket fanout, device-aware identities |
| Migrations | `alembic/versions/` | 4 revisions: base schema, E2EE tables, remove device_tokens FK, enrollment/join credentials |

### 1.2 Database Schema (current)

**Tables:**
- `participants` (id, display_name, created_at, enrollment_secret_hash)
- `conversations` (id, created_at, join_token_hash)
- `conversation_participants` (conversation_id, participant_id, joined_at)
- `messages` (id, conversation_id, sender_id, client_message_id, content, created_at, + E2EE extensions)
- `devices` (user_id, device_id, registration_id, identity_key_b64, device_type, enabled, ...)
- `device_tokens` (token_hash, user_id, device_id, issued_at, expires_at, revoked)
- `prekeys` (user_id, device_id, key_type, key_id, public_key_b64, signature_b64, ...)
- `envelopes` (id, conversation_id, sender_user_id, sender_device_id, target_user_id, target_device_id, payload(JSON), ...)

**No organization, hierarchy, or group tables exist yet.**

### 1.3 Frontend (React 19 / TypeScript / Vite / Vitest / Playwright)

| Component | Location | Description |
|-----------|----------|-------------|
| App | `frontend/src/App.tsx` | Routing: WelcomeScreen → DeviceRegistration → ConversationHub → ChatScreen |
| Welcome | `frontend/src/components/WelcomeScreen.tsx` | Participant creation (display name) |
| DeviceRegistration | `frontend/src/components/DeviceRegistration.tsx` | 3-step: token → register → connect |
| ConversationHub | `frontend/src/components/ConversationHub.tsx` | Conversation list, create/join |
| ChatScreen | `frontend/src/components/ChatScreen.tsx` | Chat UI, message history, verification |
| Crypto client | `frontend/src/crypto/client.ts` | Signal Protocol SDK v15.0.0 client |
| Relay adapter | `frontend/src/crypto/relay.ts` | Signal relay adapter → backend REST API |
| Storage | `frontend/src/crypto/storage.ts` | Isolated IndexedDB store per user (`entrochat-<userId>`) |
| Crypto socket hook | `frontend/src/hooks/useCryptoSocket.ts` | SDK client + WebSocket + envelope processing |
| API client | `frontend/src/api.ts` | REST fetch wrapper with auth headers |
| Vite proxy | `frontend/vite.config.ts` | `/api` → `http://127.0.0.1:8000` |

### 1.4 Cryptographic Architecture (preserved)

- **SDK:** `@open-e2ee/signal-protocol-sdk` v15.0.0
- **One-to-one:** PQXDH (X25519 + ML-KEM) + Double Ratchet + SPQR + Braid
- **Identity:** X25519 + Ed25519 per (userId, deviceId)
- **Prekeys:** signed prekey, one-time EC prekeys, KEM one-time prekeys, KEM last-resort
- **Storage:** IndexedDB, isolated per user (`entrochat-<userId>`)
- **Transport:** Envelope ciphertext relayed by backend; backend never sees plaintext or private keys
- **WebSocket:** E2EE endpoint uses single-use tickets; sender/device validated per envelope

### 1.5 Group Protocol Support in SDK v15.0.0 — CONFIRMED

The SDK exports from `@open-e2ee/signal-protocol-sdk/groups`:
- `GroupManager` class — client-side group orchestration
- `GroupServer` interface — server authorization + version sequencing
- `GroupStateStore` interface — client-side encrypted group state storage
- `GroupSnapshot`, `GroupMemberInput`, `InvitedGroupMemberInput`, `GroupAuthorization`
- `GroupId`, `GroupTrustRoot`, `createGroupId`, `isGroupId`
- `DecryptedGroup`, `GroupReceiveRecord`
- Relay types: `SignalProtocolRelayGroupServer`, `GroupChangeEntry`, `GroupMemberDevice`

**The SDK supports group E2EE natively.** No custom group cryptography needed. The backend acts as a relay for encrypted group state; clients own group secrets.

### 1.6 Test Suite (current)

- **Backend:** 120 tests (109 pre-existing + 11 new device-token auth tests), all passing
- **Frontend:** 24 tests across 7 files, all passing
- **Playwright E2E:** 2 tests (Alice–Bob workflow, invalid invitation), both passing

---

## 2. Gaps for Hierarchical Messaging

| Requirement | Current State | Gap |
|-------------|--------------|-----|
| Organizations | None | Need `organizations` table |
| Org members + hierarchy | None | Need `organization_members` table with parent_member_id |
| Root boss | None | Need owner_user_id on organizations |
| Contact policy (ancestor-descendant) | None | Need ContactAuthorizationService |
| Boss-only account creation | None | Need organization management routes/services |
| Group conversations | None | Need `group_conversations`, `group_members` tables |
| Group E2EE | SDK supports it | Need GroupServer + GroupStateStore adapters |
| Hierarchy-aware WebSocket | Not implemented | Need org + group membership checks in WS auth |

---

## 3. Design Decisions (Phase 1)

### 3.1 Database — Additive Migrations Only

New tables (additive, no existing table modified):
- `organizations` — id, name, owner_user_id, status, created_at
- `organization_members` — id, organization_id, user_id, parent_member_id, status, created_at, updated_at
- `group_conversations` — id, organization_id, name, created_by, crypto_protocol, membership_version, created_at, status
- `group_members` — id, group_id, user_id, membership_role, status, joined_at, removed_at

Constraints:
- Unique membership per (user_id, organization_id)
- One root per organization (parent_member_id IS NULL)
- Parent must belong to same organization
- Root cannot have a parent
- No cycles (validated at service level in transactions)

Existing tables unchanged. New Alembic migration(s) created.

### 3.2 Services

- `OrganizationService` — create org, get org, list members
- `HierarchyService` — ancestor-descendant check, cycle detection, parent assignment, suspension, reactivation, removal, reassignment
- `ContactAuthorizationService` — `can_contact(actor_user_id, target_user_id)` → bool
- `GroupConversationService` — create group, validate membership policy
- `GroupMembershipService` — add/remove members, membership version
- Integration with existing `MessageService`, `EnvelopeService`, `ConversationService`

### 3.3 Contact Policy Rule

`can_contact(actor, target)` returns TRUE iff:
1. Both belong to the same organization
2. Both memberships are active (not suspended/removed)
3. One is an ancestor of the other (traverse parent links from target up to root, checking if actor appears)
4. Not self (a user cannot contact themselves)

This is checked on:
- Conversation creation
- Message sending (WebSocket + REST)
- Message history access
- WebSocket subscription

### 3.4 Group E2EE

Use SDK `GroupManager` with:
- Backend as `GroupServer` (authenticated, version-sequenced, signed group state)
- Client `GroupStateStore` (IndexedDB, encrypted group state)
- Backend relays encrypted group state + ciphertext; never sees group keys
- Member removal → group state rotation (removed member cannot decrypt future messages)
- New members → no access to history unless explicit history-sharing mechanism

### 3.5 What is NOT Changing

- Existing participant/conversation/message tables
- Existing device-token authentication
- Existing E2EE one-to-one flow (Signal SDK v15)
- Existing WebSocket ticket mechanism
- Camera/entropy code (analysis/ directory preserved)

---

## 4. Implementation Phases

| Phase | Work | Status |
|-------|------|--------|
| 1 | Repository inspection + architecture report | ✅ This document |
| 2 | Organization + hierarchy schema, migrations, services, tests | Next |
| 3 | Boss-only account management + contact authorization routes | Next |
| 4 | Frontend hierarchy + contact interface | Next |
| 5 | Group E2EE feasibility report | Next |
| 6 | Secure group implementation (SDK GroupManager) | Conditional |
| 7 | E2E testing + regression | Final |

---

## 5. Security Model Summary

- Backend remains **untrusted** for message content
- Organization data (who reports to whom) is backend-visible metadata — acceptable for this prototype
- Boss cannot read private messages or access private keys
- Managers cannot read subordinate conversations
- All authorization enforced server-side (REST + WebSocket)
- No client-trusted organization IDs — all validated server-side

---

## 6. Known Limitations (Phase 1)

- Group E2EE has not yet been implemented; SDK support confirmed but integration pending
- Hierarchy traversal efficiency for very deep trees not yet benchmarked
- No rate limiting on org management endpoints
- No audit log table yet (management actions not yet auditable)
- Frontend hierarchy UI not yet built

---

*End of Phase 1 Architecture Report.*
