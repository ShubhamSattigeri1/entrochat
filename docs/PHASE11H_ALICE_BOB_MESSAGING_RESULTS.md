# Phase 11H — Alice/Bob Messaging Test Results

**Date:** 2026-12-05  
**Test Type:** Playwright E2E (Chromium)  
**Main Application Results** (not isolated PoC)

---

## Test Execution Summary

**Total Tests:** 5  
**Passed:** 1  
**Failed:** 4  
**Duration:** ~2.8 minutes

| # | Test Name | Status | Duration |
|---|-----------|--------|----------|
| 1 | Alice and Bob can establish E2EE session and exchange messages | ❌ FAIL | Timeout |
| 2 | Session persists after browser refresh | ❌ FAIL | Timeout |
| 3 | Backend only stores ciphertext | ❌ FAIL | Timeout |
| 4 | Identity verification UI is accessible | ❌ FAIL | 500 Error |
| 5 | Unverified identity shows warning | ✅ PASS | 24ms |

---

## Detailed Test Logs

### Test 1: Alice and Bob E2EE Session & Message Exchange

**FAILURE:** Timeout waiting for message to appear

**Alice Registration:**
```
[Alice] POST /api/participants → 201 (participant created)
[Alice] POST /api/v1/auth/device-token → 201 (token: 15 min TTL)
[Alice] POST /api/v1/devices/{user_id} → 201 (device registered)
[Alice] GET /api/v1/prekeys/{user_id}/1/inventory → 200
[Alice] POST /api/v1/identity/{user_id}/1 → 200 (identity provisioned)
[Alice] GET /api/v1/prekeys/{user_id}/1/count?type=kem → 200
[Alice] POST /api/v1/prekeys/{user_id}/1 → 200 (12 prekeys uploaded)
[Alice] GET /api/conversations → 200
[Alice] Device registration completed
[Alice] ConversationHub rendered
[Alice] Got participant ID: 72fb7ee5-192e-4faa-9a59-4366730b0cc0
```

**Bob Registration:**
```
[Bob] POST /api/participants → 201
[Bob] POST /api/v1/auth/device-token → 201
[Bob] POST /api/v1/devices/{user_id} → 201
[Bob] GET /api/v1/prekeys/{user_id}/1/inventory → 200
[Bob] POST /api/v1/identity/{user_id}/1 → 200
[Bob] GET /api/v1/prekeys/{user_id}/1/count?type=kem → 200
[Bob] POST /api/v1/prekeys/{user_id}/1 → 200 (12 prekeys uploaded)
[Bob] GET /api/conversations → 200
[Bob] Device registration completed
[Bob] ConversationHub rendered
[Bob] Got participant ID: b623906b-e1c4-49ad-8d55-7dd07966d199
```

**Conversation & Messaging:**
```
[Alice] POST /api/conversations → 201 (conversation: 148b770a-86a5-4620-b861-5149a2ed63dd)
[Bob] POST /api/conversations/{id}/join → 200
[Alice] ChatScreen rendered (input visible)
[Bob] ChatScreen rendered (input visible)

[Alice] sendMessage("Hello Bob from Alice!")
    → fill input, press Enter
    → sendEncryptedMessage() called
    → establishSession() → fetchPreKeyBundle for Bob
    → "No recipient found" alert appears
    → Message NOT displayed on either side
    → waitForSelector("Hello Bob from Alice!") → TIMEOUT (10s)
```

**Error State (from page snapshot):**
```
- alert [ref=e37]: No recipient found
- textbox "Write a message" [active]: "Hello Bob from Alice!"
- button "Send message" [ref=e41]
```

---

### Test 2: Session Persists After Browser Refresh

**FAILURE:** Timeout waiting for ConversationHub after refresh

```
[Alice] page.reload()
[Alice] page.goto('/')
[Alice] waitForSelector("Available conversations") → TIMEOUT (30s)
```

**Root Cause:** Test 1 never completed, so there's no conversation to persist.

---

### Test 3: Backend Only Stores Ciphertext

**FAILURE:** Timeout - same as Test 1 (message never sent)

```
[Alice] sendMessage("Test message for backend inspection")
    → fill input → TIMEOUT waiting for message input
```

---

### Test 4: Identity Verification UI Accessible

**FAILURE:** 500 Internal Server Error on ws/ticket endpoint

```
[Alice2] POST /api/conversations → 201 (conversation: 55054b9f-7be2-4853-b9da-893579750059)
[Bob2] POST /api/conversations/{id}/join → 200
[Alice2] verifyEncryptionStatus → PASS (🔒 End-to-End Encrypted visible)
[Alice2] click "Verify Identity" → PASS (dialog opens)
[Alice2] click "Generate Safety Number" → PASS (starts)
[Alice2] POST /api/v1/ws/ticket → 500 (Internal Server Error)
[Alice2] waitForSelector("Pending Verification") → TIMEOUT (15s)
```

**Backend Error:** The `/api/v1/ws/ticket` endpoint returns 500 for some requests.

---

### Test 5: Unverified Identity Shows Warning

**PASS:** 24ms

```
[Alice2] expect(locator("text=Unverified")).toBeVisible() → PASS
```

The "Unverified" status badge is correctly displayed in the chat header.

---

## Network Request Summary

### Successful Requests (200/201)

| Endpoint | Alice | Bob | Alice2 | Bob2 |
|----------|-------|-----|--------|------|
| POST /api/participants | 201 | 201 | 201 | 201 |
| POST /api/v1/auth/device-token | 201 | 201 | 201 | 201 |
| POST /api/v1/devices/{user_id} | 201 | 201 | 201 | 201 |
| GET /api/v1/prekeys/{user_id}/1/inventory | 200 | 200 | 200 | 200 |
| POST /api/v1/identity/{user_id}/1 | 200 | 200 | 200 | 200 |
| GET /api/v1/prekeys/{user_id}/1/count?type=kem | 200 | 200 | 200 | 200 |
| POST /api/v1/prekeys/{user_id}/1 | 200 | 200 | 200 | 200 |
| POST /api/conversations | 201 | — | 201 | — |
| POST /api/conversations/{id}/join | — | 200 | — | 200 |
| GET /api/conversations | 200 | 200 | 200 | 200 |

### Failed Requests (500)

| Endpoint | Alice | Bob | Alice2 | Bob2 |
|----------|-------|-----|--------|------|
| POST /api/v1/ws/ticket | — | — | 500 | 200/500 |

---

## Database State After Tests

### Envelopes Table: **0 rows** ⚠️
```
sqlite> SELECT COUNT(*) FROM envelopes;
0
```
**Critical:** No messages were ever stored as envelopes.

### Prekeys Table: **408 rows** ✅
```
sqlite> SELECT user_id, key_type, COUNT(*) FROM prekeys GROUP BY user_id, key_type;
72fb7ee5...  ecSignedPreKey        1
72fb7ee5...  kemLastResortPreKey   1
72fb7ee5...  kemOneTimePreKey      10
b623906b...  ecSignedPreKey        1
b623906b...  kemLastResortPreKey   1
b623906b...  kemOneTimePreKey      10
214b0258...  ecSignedPreKey        1
214b0258...  kemLastResortPreKey   1
214b0258...  kemOneTimePreKey      10
627d94b9...  ecSignedPreKey        1
627d94b9...  kemLastResortPreKey   1
627d94b9...  kemOneTimePreKey      10
```

### Devices Table: **56 rows** ✅
All 4 test participants have device_id=1 with valid identity_key_b64 containing X25519 and Ed25519 public keys.

---

## Root Cause Analysis

### 1. "No Recipient Found" (Primary Blocker)

**File:** `frontend/src/hooks/useCryptoSocket.ts`

The `recipientUserIdRef` is populated in a `useEffect` that depends on `conversation.participants`:
```typescript
useEffect(() => {
  const other = conversation.participants.find((p) => p.id !== participant.id);
  if (other) {
    recipientUserIdRef.current = other.id;
  }
}, [conversation, participant]);
```

**Issue:** When `sendMessage` is called immediately after joining, the `conversation` object may not have the `participants` array populated yet, or the effect hasn't run.

**Evidence:** The alert "No recipient found" comes from `sendMessage()` line 302:
```typescript
if (!recipientUserId) {
  setError('No recipient found');
  return false;
}
```

### 2. WebSocket Ticket 500 Error

**File:** `src/entrochat/messaging/routes.py` → `create_ws_ticket()`

The endpoint creates a ticket with a special `ws_user_id` prefix:
```python
ws_user_id = f"ws_ticket:{db_token.user_id}"
```

**Possible causes:**
- Unique constraint violation on `token_hash`
- Database transaction issue
- Conversation membership check failing

### 3. Empty Envelopes Table

Messages never reach the envelope submission endpoint because `sendMessage` returns `false` early due to "No recipient found".

---

## Isolated PoC vs Main Application

| Aspect | Phase 11A PoC (Isolated) | Main Application |
|--------|--------------------------|------------------|
| Relay | In-memory TypeScript | FastAPI + WebSocket |
| Registration | Manual steps | 3-step wizard |
| Identity | SDK generates | SDK generates |
| PreKeys | SDK uploads | SDK uploads (filtered) |
| WebSocket | In-memory pub/sub | FastAPI WS + tickets |
| **Message Delivery** | ✅ WORKS | ❌ FAILS |
| **Session Persistence** | ✅ WORKS | ❌ NOT TESTED |

**Key Difference:** The PoC uses a simple in-memory relay with no authentication layer. The main application adds device tokens, WS tickets, and conversation membership checks which introduce the failure points.

---

## Conclusion

**Main Application: PARTIAL**

- ✅ Registration flow works completely for both users
- ✅ Identity keys and prekeys provisioned correctly
- ✅ Database state is correct
- ❌ Message delivery fails ("No recipient found")
- ❌ WebSocket ticket endpoint has 500 errors
- ❌ Session persistence not verified

**Isolated PoC: PASS** (9/9 tests pass in Phase 11A)

The core cryptographic protocol works. The integration layer (conversation participant resolution, WebSocket ticket auth) needs fixes.

---

*End of PHASE11H_ALICE_BOB_MESSAGING_RESULTS.md*