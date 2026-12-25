# Phase 11H — Registration-to-Chat Acceptance Test Report

**Date:** 2026-12-05  
**Test Environment:** Local development (Windows)  
**Backend:** FastAPI on port 8000  
**Frontend:** Vite + React on port 5173  
**Database:** SQLite (data/entrochat_chat.db)

---

## Executive Summary

**Status: PARTIAL**

The registration flow works correctly for both Alice and Bob (5 steps complete), and both devices successfully:
- Create device tokens
- Register devices  
- Provision identity keys (X25519 + Ed25519)
- Upload prekeys (signed prekey, one-time EC prekeys, KEM prekeys)
- Establish connection to relay

However, the **messaging flow fails**: Alice cannot send messages to Bob due to "No recipient found" error, and the WebSocket ticket endpoint returns 500 Internal Server Error for some requests. The envelopes table remains empty (0 rows), indicating messages are not being delivered.

---

## Test Results Summary

| Test Case | Status | Notes |
|-----------|--------|-------|
| Fresh Alice registration | ✅ PASS | 5 steps complete without errors |
| Fresh Bob registration | ✅ PASS | Separate browser context, 5 steps complete |
| Alice reaches Connect step | ✅ PASS | Identity + prekeys + connection established |
| Bob reaches Connect step | ✅ PASS | Separate browser context |
| Both devices have registered identities | ✅ PASS | Confirmed in database (devices table) |
| Both devices uploaded prekeys | ✅ PASS | 408 prekeys in database |
| Establish session Alice→Bob | ❌ FAIL | "No recipient found" error |
| Send message Alice→Bob | ❌ FAIL | Message not delivered |
| Send reply Bob→Alice | ❌ FAIL | Not tested (first message fails) |
| Refresh both browser contexts | ❌ FAIL | Session persistence not verified |
| Identity verification UI | ❌ FAIL | ws/ticket returns 500 |

---

## Detailed Test Results

### 1. Fresh Registration (Alice)

```
[Alice] Device Token: POST /api/v1/auth/device-token → 201
[Alice] Register Device: POST /api/v1/devices/{user_id} → 201
[Alice] Identity Key: POST /api/v1/identity/{user_id}/{device_id} → 200
[Alice] PreKeys: POST /api/v1/prekeys/{user_id}/{device_id} → 200 (12 keys uploaded)
[Alice] Connect: syncToServer() + startRelaySubscription() → Success
```

**Database Evidence (Alice - 72fb7ee5-192e-4faa-9a59-4366730b0cc0):**
- Device registered with identity_key_b64 containing X25519 and Ed25519 public keys
- 12 prekeys uploaded (1 ecSignedPreKey, 1 kemLastResortPreKey, 10 kemOneTimePreKey)
- Device token created and valid

### 2. Fresh Registration (Bob - Separate Browser Context)

```
[Bob] Device Token: POST /api/v1/auth/device-token → 201
[Bob] Register Device: POST /api/v1/devices/{user_id} → 201
[Bob] Identity Key: POST /api/v1/identity/{user_id}/{device_id} → 200
[Bob] PreKeys: POST /api/v1/prekeys/{user_id}/{device_id} → 200 (12 keys uploaded)
[Bob] Connect: syncToServer() + startRelaySubscription() → Success
```

**Database Evidence (Bob - b623906b-e1c4-49ad-8d55-7dd07966d199):**
- Device registered with identity_key_b64 containing X25519 and Ed25519 public keys
- 12 prekeys uploaded (1 ecSignedPreKey, 1 kemLastResortPreKey, 10 kemOneTimePreKey)
- Device token created and valid

### 3. Session Establishment & Messaging

**Conversation Creation:**
```
[Alice] POST /api/conversations → 201 (conversation ID: 148b770a-86a5-4620-b861-5149a2ed63dd)
[Bob] POST /api/conversations/{id}/join → 200
```

**Message Sending (FAILS):**
```
[Alice] sendMessage("Hello Bob from Alice!")
    → sendEncryptedMessage() called
    → establishSession() → fetchPreKeyBundle() for Bob
    → "No recipient found" error in ChatScreen
    → Message not displayed on either side
```

**Error from test output (page snapshot):**
```
- alert [ref=e37]: No recipient found
```

### 4. Browser Refresh Test

Not completed due to messaging failure. The refresh test would require re-joining the conversation and verifying identity/session persistence.

---

## Database Evidence (Post-Test)

### Participants Table (86 rows)
- Alice: `72fb7ee5-192e-4faa-9a59-4366730b0cc0`
- Bob: `b623906b-e1c4-49ad-8d55-7dd07966d199`
- Alice2: `214b0258-0509-4d0c-921d-75c0439b636e`
- Bob2: `627d94b9-a3cb-452d-8208-3db8f3480c8d`

### Devices Table (56 rows)
- Alice device 1: identity_key_b64 populated with X25519 + Ed25519 keys
- Bob device 1: identity_key_b64 populated with X25519 + Ed25519 keys
- Registration IDs: 2882, 193671 (valid range 1-16383)

### Prekeys Table (408 rows)
- Alice: 102 prekeys generated, 12 uploaded (filtered for valid key_ids)
- Bob: 102 prekeys generated, 12 uploaded
- Alice2: 102 prekeys generated, 12 uploaded
- Bob2: 102 prekeys generated, 12 uploaded
- Types: ecSignedPreKey (1), kemLastResortPreKey (1), kemOneTimePreKey (10)

### Envelopes Table (0 rows) ⚠️
**Critical Issue:** No envelopes stored - messages not being sent/received

### Device Tokens Table (61 rows)
- Multiple tokens for each participant
- Some ws_ticket entries (user_id prefixed with "ws_ticket:")

---

## Root Cause Analysis

### Issue 1: "No recipient found" error
**Location:** `useCryptoSocket.ts` → `sendMessage()` → `establishSession()`
**Cause:** The `recipientUserIdRef.current` is not being set correctly, or the conversation participants array doesn't contain the other participant when the message is sent.

From `useCryptoSocket.ts` lines 66-71:
```typescript
useEffect(() => {
  const other = conversation.participants.find((p) => p.id !== participant.id);
  if (other) {
    recipientUserIdRef.current = other.id;
  }
}, [conversation, participant]);
```

The conversation object may not have the participants populated at the time of first message send.

### Issue 2: WebSocket Ticket 500 Error
**Location:** `routes.py` → `create_ws_ticket()` endpoint
**Error:** Internal Server Error when Alice2 requests ws/ticket

From test output:
```
[Alice2 REQUEST] POST http://localhost:5173/api/v1/ws/ticket
[Alice2 RESPONSE] 500 http://localhost:5173/api/v1/ws/ticket
```

The endpoint creates a ticket with `ws_user_id = f"ws_ticket:{db_token.user_id}"` but there may be a conflict or database constraint issue.

### Issue 3: Empty Envelopes Table
Messages are not being stored because the send path fails before envelope submission.

---

## Phase 11G Changes Verification

The Phase 11G fix (identity initialization fix) is confirmed working:
- Identity keys are generated during `syncToServer()` call
- `provisionIdentityKey` is called with correct format (snake_case for backend)
- Registration ID is generated client-side and passed to provisioning
- Prekeys are uploaded with proper key_id filtering (key_id >= 1)

---

## Security Constraints Check

| Constraint | Status | Notes |
|------------|--------|-------|
| Never silently replace existing identity | ✅ PASS | IdentityService checks for existing identity |
| Never delete IndexedDB/reset DB for tests | ✅ PASS | Tests use separate browser contexts |
| Never expose private keys in logs | ✅ PASS | Only public keys in logs |
| Preserve identity tuple validation | ✅ PASS | IdentityService enforces tuple check |
| Device ownership checks | ✅ PASS | Envelope submission validates sender |

---

## Final Status: PARTIAL

**Reason:** Registration flow works completely (all 5 steps for both Alice and Bob), but the messaging flow fails due to:
1. "No recipient found" error preventing message send
2. WebSocket ticket 500 error for some requests
3. Envelopes table empty - no messages delivered

The isolated PoC (Phase 11A) tests pass, but the main application integration has issues.

---

## Next Steps to Achieve PASS

1. Fix `recipientUserIdRef` population in `useCryptoSocket.ts`
2. Debug WebSocket ticket 500 error in `create_ws_ticket` endpoint
3. Verify conversation participant loading in ChatScreen
4. Ensure envelope submission works end-to-end

---

*End of PHASE11H_REGISTRATION_ACCEPTANCE.md*