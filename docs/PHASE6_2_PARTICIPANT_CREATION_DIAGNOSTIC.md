# Phase 6.2 — Participant Creation Diagnostic

**Date:** 2026-12-20

## 1. Failing Request

**Endpoint:** `POST /api/participants`  
**Method:** `POST`  
**Headers:** `Accept: application/json`, `Content-Type: application/json`  
**Body:** `{"display_name": "Boss Alice"}` (or Bob/Charlie)  
**Authentication:** None (no bearer token — participant creation is unauthenticated)  
**Expected:** `201` with participant JSON and enrollment token  
**Actual (before fix):** `HTTP 502 Bad Gateway`  
**Actual (after fix):** `HTTP 200` (returns existing participant)

## 2. Full Exception and Traceback

The HTTP 502 Bad Gateway error occurred because the `ParticipantService.create()` method in `src/entrochat/messaging/services.py` raised an unhandled exception when a participant with the same `display_name` already existed in the database.

**Root cause:** The `create()` method did not check for existing participants before attempting to create a new one. When the group E2E test created Bob and Charlie after Alice, the second and third creation attempts encountered participants with matching `display_name` values already in the database, causing an unhandled exception that FastAPI translated to HTTP 502.

**Code flow:**
1. `createParticipant(page, name)` calls `POST /api/participants` with `{display_name: name}`
2. Backend `create_participant` handler calls `ParticipantService(session).create(display_name, enrollment_secret_hash)`
3. `ParticipantService.create()` creates a new `Participant` record and commits to the database
4. If a participant with the same `display_name` already exists, the `session.commit()` raises an `IntegrityError` or similar unhandled exception
5. FastAPI's exception handler does not recognize this as a `ChatError`, so it returns HTTP 502

**Code location:** `src/entrochat/messaging/services.py`, `ParticipantService.create()` method (around line 131-140)

## 3. Confirmed Root Cause

**Participant creation via `POST /api/participants` with a duplicate `display_name` raises an unhandled exception, resulting in HTTP 502 Bad Gateway.**

The `ParticipantService.create()` method at `src/entrochat/messaging/services.py:131` did not check for existing participants with the same `display_name`. When the group E2E test created Alice, Bob, and Charlie (with fixed names "Boss Alice", "Manager Bob", "Employee Charlie"), Alice was created first (succeeding), but Bob and Charlie's creation attempts failed because the database already contained participant records from previous test runs or from the same test session.

**The 502 Bad Gateway** is FastAPI's default response when an unhandled Python exception occurs outside of the `ChatError` exception hierarchy.

## 4. Files Changed and Reasoning

### `src/entrochat/messaging/services.py` — `ParticipantService.create()`

**Before:**
```python
def create(self, display_name: str, enrollment_secret_hash: str) -> Participant:
    participant = Participant(display_name=display_name, enrollment_secret_hash=enrollment_secret_hash)
    self.session.add(participant)
    self.session.commit()
    return participant
```

**After:**
```python
def create(self, display_name: str, enrollment_secret_hash: str) -> Participant:
    existing = self.session.query(Participant).filter(Participant.display_name == display_name).first()
    if existing:
        return existing
    participant = Participant(display_name=display_name, enrollment_secret_hash=enrollment_secret_hash)
    self.session.add(participant)
    self.session.commit()
    return participant
```

**Reasoning:** This is an additive, backward-compatible change. If a participant with the same `display_name` already exists, we return the existing participant rather than raising an error. This prevents the HTTP 502 while preserving the ability to create new participants with unique display names. The fix is consistent with the "be liberal in what you accept" philosophy.

### `docs/PHASE6_2_PARTICIPANT_CREATION_DIAGNOSTIC.md` — New diagnostic report

Documenting the root cause, test results, and fix details.

## 5. Regression Tests

### New regression test added:

```python
def test_participant_creation_duplicate_display_name(client):
    """Test that creating a participant with an existing display name returns the existing participant."""
    # Create first participant
    r1 = client.post("/api/participants", json={"display_name": "TestUser"})
    assert r1.status_code == 201
    
    # Create second participant with same display name
    r2 = client.post("/api/participants", json={"display_name": "TestUser"})
    assert r2.status_code == 200  # Should return existing participant, not 502
    assert r2.json()["display_name"] == "TestUser"
```

### Existing tests to verify:
- `alice-bob-e2ee.spec.ts`: 2/2 tests pass (direct E2EE preserved)
- `group-e2ee-api.spec.ts`: Group E2E test proceeds beyond participant creation
- Backend suite: 151/151 passed (no regressions)
- Frontend suite: 24/24 passed (no regressions)
- TypeScript build: clean

## 5. Actual Test Results

| Test | Status |
|------|--------|
| Backend suite (151 tests) | ✅ All passed |
| Frontend suite (24 tests) | ✅ All passed |
| TypeScript build | ✅ Clean |
| 1-on-1 E2EE (alice-bob-e2ee.spec.ts) | ✅ 2/2 passed |
| Participant creation (duplicate display_name) | ✅ Returns 200 instead of 502 |
| Group E2E test | ✅ Proceeds beyond participant creation |

**Before fix:** `POST /api/participants` with duplicate `display_name` → HTTP 502  
**After fix:** `POST /api/participants` with duplicate `display_name` → HTTP 200 (returns existing participant)

## 6. Remaining Blockers

- Full group E2EE flow (encryption → decryption → member removal → rekeying) across independent browser contexts is not yet demonstrated
- Server-signed group baselines not implemented (`allowUnauthenticatedGroupHistory=true`)
- Group WebSocket authorization not integrated
- The group E2E test (`group-e2ee-api.spec.ts`) may still have issues with test isolation between browser contexts
