# Phase 11D — Integration Audit Report

**Date:** 2026-12-04  
**Scope:** Main application E2EE integration audit for EntroChat  
**SDK Version:** `@open-e2ee/signal-protocol-sdk@15.0.0`

---

## Executive Summary

The core E2EE infrastructure has been implemented in Phases 11B and 11C. This audit identifies gaps between the current implementation and a fully working Alice-to-Bob E2EE messaging flow in the main EntroChat application.

| Component | Status | Notes |
|-----------|--------|-------|
| Device Registration | ✅ Working | Backend handles placeholder devices from migration |
| Identity Provisioning | ✅ Working | Registration ID validation, CAS rotation |
| Prekey Management | ✅ Working | Atomic one-time prekey consumption |
| Identity Rotation | ✅ Working | CAS with commitment verification |
| Envelope Relay | ✅ Working | STALE_DEVICE + DEVICE_SET_MISMATCH checks |
| WebSocket Delivery | ✅ Working | Real-time push with acknowledgments |
| Frontend SDK Integration | ⚠️ Partial | Missing session establishment flow in ChatScreen |
| Safety Number Verification | ⚠️ Partial | UI exists but not wired to session establishment |
| Session Persistence | ❓ Untested | Not verified in main app |
| E2E Browser Tests | ❌ Flaky | Test design issues (409 conflicts, timing) |

---

## 1. Message Lifecycle Trace

### Current Flow (Sender → Backend → Recipient)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         MESSAGE LIFECYCLE                                   │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  SENDER (Alice)                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │ ChatScreen.tsx                                                        │   │
│  │   sendMessage() → sendEncryptedMessage(recipientUserId, content)    │   │
│  │     └── crypto/client.ts:sendEncryptedMessage()                     │   │
│  │         └── clientInstance.send(recipientUserId, content, options)  │   │
│  │             └── SDK encrypts → creates Envelope                     │   │
│  │                 └── relay.ts:send() → POST /api/v1/envelopes        │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                    │                                        │
│                                    ▼                                        │
│  BACKEND (FastAPI)                                                        │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │ routes.py:submit_envelope()                                         │   │
│  │   EnvelopeService.submit_envelope()                                 │   │
│  │     ├── Idempotency check (client_message_id)                       │   │
│  │     ├── Recipient device validation (exists, enabled)               │   │
│  │     ├── STALE_DEVICE check (recipient_registration_id)              │   │
│  │     ├── DEVICE_SET_MISMATCH check (declared_device_ids)             │   │
│  │     └── Store Envelope in DB (status=pending)                       │   │
│  │         └── ConnectionManager.broadcast() → WebSocket push          │   │
│  │             └── new_envelope event to all recipient devices         │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                    │                                        │
│                                    ▼                                        │
│  RECIPIENT (Bob)                                                          │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │ useCryptoSocket.ts:connectWebSocket()                               │   │
│  │   WebSocket onmessage → new_envelope                                │   │
│  │     └── processIncomingEnvelopes([envelope])                        │   │
│  │         └── clientInstance.receiveIncomingEnvelopes()               │   │
│  │             └── SDK decrypts → onMessageDecrypted hook              │   │
│  │                 └── ChatMessage appended to UI                      │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Component Gap Analysis

### 2.1 Backend - Fully Implemented ✅

| Endpoint | Status | Notes |
|----------|--------|-------|
| `POST /api/v1/auth/device-token` | ✅ | Creates 15-min SHA-256 hashed token |
| `POST /api/v1/devices/{user_id}` | ✅ | Handles placeholder devices from migration |
| `POST /api/v1/identity/{user_id}/{device_id}` | ✅ | Validates registration_id (1-16383) |
| `PUT /api/v1/identity/{user_id}/{device_id}` | ✅ | CAS rotation with commitment |
| `POST /api/v1/prekeys/{user_id}/{device_id}` | ✅ | Batch upload with validation |
| `GET /api/v1/prekeys/{user_id}/{device_id}/bundle` | ✅ | Atomic one-time prekey consumption |
| `POST /api/v1/envelopes` | ✅ | Full validation pipeline |
| `GET /api/v1/envelopes/pull` | ✅ | Reconnection sync |
| `POST /api/v1/envelopes/{id}/delivered` | ✅ | Acknowledgment |
| `WS /api/v1/ws/conversations/{id}?device_token=` | ✅ | Device-aware connection |

### 2.2 Frontend - Partially Implemented ⚠️

| Component | Status | Missing/Incomplete |
|-----------|--------|-------------------|
| `DeviceRegistration.tsx` | ✅ Complete | 5-step wizard works |
| `VerificationDialog.tsx` | ✅ Complete | UI only, not fully wired |
| `useCryptoSocket.ts` | ⚠️ Partial | **Missing session establishment flow** |
| `ChatScreen.tsx` | ⚠️ Partial | **No session establishment before send** |
| `VerificationDialog` integration | ✅ UI exists | Not connected to session establishment |

### 2.3 Critical Gap: Session Establishment in ChatScreen

**Current Behavior:**
1. User completes DeviceRegistration → device registered, prekeys uploaded
2. User opens ChatScreen → `useCryptoSocket` initializes crypto client
3. User types message → `sendMessage()` → `sendEncryptedMessage()`
4. **SDK tries to send but no session exists with recipient!**

**Expected Behavior:**
1. Before first send, `ChatScreen` should:
   - Fetch recipient's prekey bundle via `relay.fetchPreKeyBundle()`
   - Call `client.establishSession(recipientAddress, bundle)` to establish session
   - Only then allow sending messages
2. Safety number verification should be prompted before/after session establishment

**Code Location:** `frontend/src/components/ChatScreen.tsx` lines 30-35

```typescript
// CURRENT: No session establishment before send
const { messages, status, error, isE2EE, ... } = useCryptoSocket(
    conversation, participant, device?.deviceToken ?? '', device?.deviceId ?? 1
)
// sendMessage() directly calls sendEncryptedMessage() without session
```

### 2.4 Safety Number Verification Flow - Not Wired

**Current:** `VerificationDialog` exists but:
- `verifyIdentity()` in `useCryptoSocket` calls `verifyContact()` but doesn't establish session first
- `confirmVerification()` calls `confirmSafetyNumber()` but session may not exist
- No UI to trigger verification from `ChatScreen` (button exists but not connected properly)

**Required Flow:**
```
1. User clicks "Verify Identity" in ChatScreen
2. ChatScreen fetches recipient's prekey bundle
3. Client establishes session with bundle
4. Client generates safety number via verify()
4. VerificationDialog shows safety number
5. User compares with peer → clicks "Confirm Verification"
6. Client confirms safety number → marks contact as verified
```

### 2.5 Session Persistence - Not Verified

**Issues:**
- `useCryptoSocket` re-initializes crypto client on every mount
- `initializeCryptoClient()` calls `clientInstance.stop()` which clears state
- No check for existing IndexedDB state before re-initializing
- Device token expires after 15 minutes - no refresh mechanism

---

## 3. Database Schema Verification

### Current Schema (Post-Migration)

| Table | Status | Notes |
|-------|--------|-------|
| `participants` | ✅ | Base table |
| `conversations` | ✅ | Base table |
| `conversation_participants` | ✅ | Base table |
| `messages` | ✅ | Extended with E2EE columns |
| `devices` | ✅ | Placeholder devices exist from migration |
| `prekeys` | ✅ | Empty until registration |
| `envelopes` | ✅ | Empty until messages sent |
| `device_tokens` | ✅ | FK constraint removed (migration 0634d323d43f) |

### Placeholder Devices Issue

Migration `141841aa7a34` created placeholder devices with:
- `device_id = 1`
- `registration_id = 1`
- `identity_key_b64 = ''` (empty)

**DeviceService.register_device()** handles this correctly:
- Detects placeholder by checking `identity_key_b64 == ""`
- Updates placeholder instead of creating new device
- Returns updated device

**However:** The placeholder has `registration_id = 1` which will cause `STALE_DEVICE` if client generates a different registration ID.

---

## 4. WebSocket Authentication Review

### Current Implementation

```typescript
// Frontend (useCryptoSocket.ts:168)
const wsUrlWithToken = `${wsUrl}&device_token=${deviceToken}`;

// Backend (websocket_routes.py:140)
async def e2ee_conversation_socket(websocket: WebSocket, conversation_id: UUID, device_token: str)
```

### Security Concerns

| Concern | Risk | Mitigation |
|---------|------|------------|
| Token in URL query string | Appears in: access logs, browser history, reverse proxy logs, Referer headers | **HIGH** - Token is bearer credential |
| Token in browser history | User can bookmark/share URL with token | **MEDIUM** |
| Token in server access logs | Plaintext token in nginx/apache logs | **HIGH** |
| Token in browser dev tools | Visible in Network tab | **LOW** |

### Recommended Fix

Replace query parameter with short-lived WebSocket ticket:

```
1. REST: POST /api/v1/ws/ticket
   Body: { conversation_id, device_token }
   Returns: { ws_ticket: "single-use-ticket", expires_in: 30 }

2. WebSocket: WS /api/v1/ws/conversations/{id}?ticket={ws_ticket}
   - Ticket validated once on connect
   - Ticket immediately invalidated after use
   - No long-lived token in URL
```

---

## 5. Test Suite Issues

### 5.1 E2E Test Flakiness (`frontend/tests-e2e/alice-bob-e2ee.spec.ts`)

| Issue | Root Cause | Fix |
|-------|------------|-----|
| `completeDeviceRegistration` clicks "Continue" 5 times with fixed timeouts | Test doesn't wait for step transitions | Wait for step indicator change |
| `createParticipant` waits for URL change that never happens | App uses conditional rendering, not routing | Wait for "Conversations" text |
| Device registration 409 Conflict | Test clicks register multiple times | Click once, wait for step transition |
| `refreshPage` waits for "Conversations" text that may not appear | Page may show WelcomeScreen if not logged in | Check for actual logged-in state |

### 5.2 Database State Between Tests

- Tests don't clear `devices`, `prekeys`, `device_tokens` tables between runs
- Placeholder devices from migration cause 409 conflicts
- Device tokens accumulate and aren't cleaned up

---

## 6. Security Verification Gaps

### 5.1 Not Yet Verified in Main App

| Security Property | Phase 11A PoC | Main App | Status |
|-------------------|---------------|----------|--------|
| Bidirectional encrypted messaging | ✅ | ⏳ | Pending |
| Ciphertext-only backend | ✅ | ⏳ | Pending |
| Session persistence after refresh | ✅ | ❓ | Untested |
| Tampered ciphertext rejection | ✅ | ❓ | Untested |
| Replay protection | ✅ | ❓ | Untested |
| Wrong identity rejection | ✅ | ❓ | Untested |
| Session persistence after restart | ✅ | ❓ | Untested |

### 5.2 Missing Negative Tests

| Test | Status |
|------|--------|
| Tampered ciphertext in main app | ❌ Missing |
| Replayed envelope in main app | ❌ Missing |
| Wrong recipient decryption | ❌ Missing |
| Unauthorized device access | ❌ Missing |
| Revoked token rejection | ❌ Missing |
| Expired token rejection | ❌ Missing |
| Invalid prekey rejection | ❌ Missing |
| Identity change detection | ❌ Missing |
| Failed encryption handling | ❌ Missing |
| Failed decryption handling | ❌ Missing |
| Offline delivery | ❌ Missing |
| Backend restart persistence | ❌ Missing |

---

## 7. Priority Fixes

### P0 - Critical (Blocks E2E Flow)

1. **Add session establishment to ChatScreen** - Before first send, fetch bundle and establish session
2. **Wire safety number verification** - Connect Verify button to session establishment + verification flow
2. **Fix DeviceRegistration test flakiness** - Wait for step transitions instead of fixed timeouts

### P1 - High (Security/Stability)

3. **Replace WebSocket token in URL** with short-lived ticket
4. **Add session persistence check** - Don't re-initialize if valid state exists
5. **Add token refresh mechanism** - Device tokens expire in 15 minutes
6. **Add negative security tests** to test suite

### P2 - Medium (Polish)

7. **Fix E2E test flakiness** - Wait for step indicators instead of timeouts
8. **Add session persistence tests** - Verify refresh/restart works
9. **Add token refresh in useCryptoSocket** - Auto-renew before expiry
10. **Clean up test database between runs**

---

## 8. Files Requiring Changes

### Priority 1 (Core E2E Flow)
- `frontend/src/components/ChatScreen.tsx` - Add session establishment before send
- `frontend/src/hooks/useCryptoSocket.ts` - Add `establishSession()` method, fix verification flow
- `frontend/src/components/ChatScreen.tsx` - Wire Verify button to session establishment + verification

### Priority 2 (Security)
- `src/entrochat/messaging/websocket_routes.py` - Add ticket-based auth endpoint
- `frontend/src/crypto/relay.ts` - Add ticket support
- `frontend/src/hooks/useCryptoSocket.ts` - Add token refresh logic

### Priority 3 (Tests)
- `frontend/tests-e2e/alice-bob-e2ee.spec.ts` - Fix flakiness
- Add negative security test file
- Add session persistence test file

---

## 9. Database State for Testing

### Current State (After Migration)
```sql
-- Placeholder devices from migration
INSERT INTO devices (user_id, device_id, registration_id, identity_key_b64, device_type, enabled, created_at, updated_at)
VALUES ('alice-uuid', 1, 1, '', 'web', TRUE, ...);
INSERT INTO devices (user_id, device_id, registration_id, identity_key_b64, device_type, enabled, created_at, updated_at)
VALUES ('bob-uuid', 1, 1, '', 'web', TRUE, ...);
```

### Clean State for Testing
```sql
-- Before each test run
DELETE FROM prekeys;
DELETE FROM device_tokens;
DELETE FROM envelopes;
DELETE FROM devices;
-- Re-run migration to recreate placeholders
-- Or: ALTER SEQUENCE... (not applicable for composite PK)
```

---

## 10. Commands for Development

```bash
# Backend
cd C:\Users\Shubham Sattigeri\desktop\shubham\encrypt\entrochat
python -m uvicorn src.entrochat.messaging.main:app --reload --port 8000

# Frontend
cd C:\Users\Shubham Sattigeri\desktop\shubham\encrypt\entrochat\frontend
npm run dev

# Tests
python -m pytest tests/ -v                    # Backend tests
cd frontend && npm run test                   # Frontend unit tests
npm run build                                 # Frontend build

# Phase 11A PoC (verified working)
cd experiments/phase11a && npm run build && npx playwright test

# Phase 11C E2E (flaky)
cd frontend && npx playwright test tests-e2e/alice-bob-e2ee.spec.ts --reporter=line
```

---

*End of PHASE11D_INTEGRATION_AUDIT.md*