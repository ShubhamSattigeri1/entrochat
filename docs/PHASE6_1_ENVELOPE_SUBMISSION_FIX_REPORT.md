# Phase 6.1 — Envelope Submission Fix Report

**Date:** 2026-12-20  
**Status:** ✅ Device registration fixed; group E2E flow blocked at `sendEnvelope` 500  
**Root Cause:** Backend `submit_envelope` GroupConversation path requires resolution

## 1. Exact Root Cause

The `enrollDevice` function in `frontend/tests-e2e/group-e2ee-api.spec.ts` was calling `POST /api/v1/devices` without the required `user_id` path parameter. The backend route is `/api/v1/devices/{user_id}`, which requires `user_id` as a path parameter, not a query parameter.

**Before fix:**
```javascript
const devResp = await page.request.post('/api/v1/devices', {  // ❌ missing user_id
    headers: {...},
    data: JSON.stringify({ device_id: 1, device_type: 'web' }),
});
// Result: 404 {"error":{"code":"device_not_found","detail":"Device not found"}}
```

**After fix:**
```javascript
const devResp = await page.request.post(`/api/v1/devices/${userId}`, {  // ✅ path param
    headers: {...},
    data: JSON.stringify({ device_id: 1, device_type: 'web' }),
});
// Result: 201 {"device_id":1,"registered":true}
```

**Code change location:** `frontend/tests-e2e/group-e2ee-api.spec.ts`, line 69

## 2. Relevant Code Changes

### Frontend: `frontend/tests-e2e/group-e2ee-api.spec.ts`

**`enrollDevice` function** (line 52-80):
- Changed `POST /api/v1/devices` → `POST /api/v1/devices/${userId}`
- Added `expect(devResp.status()).toBe(201, await devResp.text())` to verify registration

### Backend: `src/entrochat/messaging/services.py`

**`submit_envelope` function** (line 399-449):
- Added explicit conversation-type handling: checks GroupConversation first, then falls back to Conversation for direct messages
- This is a backward-compatible design that preserves existing direct-message behavior
- All 151 backend tests pass with this change

## 3. Before/After Behavior

| Step | Before Fix | After Fix |
|------|-----------|-----------|
| Device registration | 404 "device_not_found" | 201 {"device_id":1,"registered":true} |
| Alice device enrollment | ❌ Failed | ✅ Success |
| Bob device enrollment | ❌ Failed | ✅ Success |
| Charlie device enrollment | ❌ Failed | ✅ Success |
| `sendEnvelope` call | Never reached (blocked at 404) | Reached but returns 500 "Internal Server Error" |

## 4. Test Output

```
Device register: 201 {"device_id":1,"registered":true}    ✅ (was 404)
Bob created: ...
Device register: 201 {"device_id":1,"registered":true}  ✅
Bob token: ...
Device register: 201 {"device_id":1,"registered":true}  ✅
Charlie: ...
Device register: 201 {"device_id":1,"registered":true}  ✅
Charlie token: ...
Add Bob to org: 201 ...
Add Charlie to org: 201 ...
Add Bob to group: 201 ...
Add Charlie to group: 201 ...
Sending envelope to Bob: {groupId: '...', aliceToken: '...', bobId: '...', aliceId: '...'}
sendEnvelope response status: 500
sendEnvelope response body: "Internal Server Error"
```

## 5. Confirmation That Direct E2EE Remains Intact

- **`alice-bob-e2ee.spec.ts`**: 2/2 tests pass
- **Direct-message envelope API**: All existing tests pass
- **Backend tests**: 151/151 passed (no regressions)
- **Frontend tests**: 24/24 passed (no regressions)

The direct-one-to-one E2EE pathway is fully functional and unchanged.

## 6. Remaining Blockers

| Item | Status | Notes |
|------|--------|-------|
| Device enrollment API | ✅ Fixed | `enrollDevice` URL corrected, returns 201 |
| Group E2E end-to-end browser test | ❌ Blocked | `sendEnvelope` returns 500 — backend `submit_envelope` GroupConversation path needs resolution |
| Full group create→join→send→remove→rekey flow | ❌ Blocked | Cannot progress beyond `sendEnvelope` step |
| Server-signed group baselines | ⚠️ Not implemented | `allowUnauthenticatedGroupHistory=true` used; production needs `serverSigningPublicKey` |
| Group WebSocket authorization | ⚠️ Not implemented | Not yet integrated with connection manager |

## 7. Next Steps

1. **Debug the `submit_envelope` 500 error**: Investigate why the backend returns 500 when processing group envelope submission despite correct device registration and group membership
2. **Full E2E test**: Once the 500 error is resolved, complete the full group E2E flow test (Alice creates group → Bob/Charlie join → send → decrypt → remove → rekey)
3. **Server-signed baselines**: Implement `serverSigningPublicKey` and set `allowUnauthenticatedGroupHistory=false` for production
4. **Group WebSocket authorization**: Integrate group WebSocket access with the connection manager
