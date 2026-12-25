# EntroChat — Final Security Verification

**Verification date:** 2026-12-18  
**Scope:** Maintained React/FastAPI application, authenticated E2EE relay, Phase 11A cryptographic PoC, and Phase 11J independent-session experiment  
**Status:** Executed security checks pass within the documented research-prototype scope

This report records behavior that actually ran. It does not claim production security or an independent audit. See `KNOWN_LIMITATIONS.md` for the legacy plaintext compatibility boundary and browser-local storage risks.

## 1. Security controls and executed evidence

| Requirement | Implementation | Executed verification |
|---|---|---|
| Backend stores/relays ciphertext for the main workflow | Strict envelope schema, opaque `ciphertext`, no plaintext message field | Main Playwright inspected at least four real submissions/run and found no message markers. Direct scratch-DB inspection found 403 envelopes, all with ciphertext fields, no plaintext fields/markers, and zero legacy plaintext rows. Evidence: `docs/evidence/final-database-verification.json`. |
| Private keys never reach backend | Client SDK/IndexedDB holds private material; provisioning sends only X25519/Ed25519 public keys and prekey public material | Source/API boundary inspection plus PoC relay confidentiality test and database inspection found no private-key field names in device identities. |
| Plaintext is not logged by main app/backend | Main socket hook does not log decrypted content; backend logs no envelope body | Main request/response review and PoC relay confidentiality test. Evidence contains only screenshots/metadata, no tokens or key material. |
| Enrollment and device ownership | One-time enrollment secret hashed per participant; bearer device token bound to user/device | `test_enrollment_and_device_ownership_are_enforced`: missing/wrong credentials 401, nonexistent participant 404, cross-user device/identity writes 401. |
| Identity replacement prevented or gated | Exact tuple idempotency, mismatch 409, authenticated compare-and-swap rotation | `test_identity_replacement_requires_ownership_and_commitment`: same tuple accepted, different tuple 409, wrong commitment 409, valid authenticated rotation accepted. |
| Prekey upload/retrieval and consumption | Authenticated upload/fetch, deterministic one-time EC/KEM selection, expiry checks, incomplete bundle rollback | `test_prekey_bundle_consumes_each_one_time_key_once`: key IDs 1 then 2, remaining EC count 0; anonymous fetch 401. `test_expired_prekeys_are_not_consumed_or_returned`: expired bundle 404 and no consumed rows. |
| Conversation authorization | Member-scoped list/history, invitation token for new join, caller-bound between route | Legacy messaging tests and main invalid-invitation browser test. Anonymous history 401, nonmember 403, wrong invitation rejected without opening room. |
| Envelope sender and recipient authorization | Sender derived from bearer/ticket; both members required; only target device can acknowledge | `test_envelope_auth_persistence_idempotency_and_acknowledgement`: anonymous/spoofed submits 401, wrong-device acknowledgement 401, target acknowledgement 204. |
| Replay/idempotency | Scoped by conversation, sender user/device, client message ID; replay acknowledged without rebroadcast | Backend REST and WebSocket tests return original ID with `duplicate=true`; same client ID from another sender is independent. Phase 11A replay test returns SDK `duplicate` with one decryption. |
| WebSocket ticket rules | 30-second, single-use, bound to device and conversation | `test_websocket_ticket_reuse_expiry_and_envelope_delivery`: invalid=`WS_TICKET_INVALID`, expired=`WS_TICKET_EXPIRED`, reused=`WS_TICKET_REVOKED`. Main browser reconnect obtains a fresh ticket. |
| Tampered ciphertext rejected | SDK record authentication, no weakening or custom decrypt path | Phase 11A `security-tests.spec.ts`: one flipped ciphertext bit produced `INVALID_CIPHERTEXT`, zero plaintext deliveries; subsequent valid control decrypted once. |
| Wrong identity rejected | SDK trust store + authenticated identity provisioning | Phase 11A wrong-identity test: forged bundle/envelope refused, relay takeover refused, pinned identity unchanged. |
| Unauthorized access denied | Bearer auth on participant/device/identity/prekey/envelope/conversation routes and both WebSockets | Focused API tests plus legacy socket membership tests. Legacy plaintext compatibility socket also requires a bound device token. |

## 2. Live Alice–Bob workflow security evidence

The critical Playwright test creates two separate `browser.newContext()` instances and verifies:

- Different participant UUIDs, device registrations, IndexedDB database names and cryptographic stores.
- Independent authentication and WebSocket sessions.
- Live recipient discovery and complete prekey bundles.
- Two Alice→Bob and two Bob→Alice encrypted messages without manual refresh.
- Envelope `conversation_id`, `ciphertext`, and numeric `content_hint`; no plaintext marker in any captured submission.
- Matching 60-digit safety numbers and confirmation on both sides.
- Restored active conversation and transcript after both pages refresh.
- Continued encrypted messaging after refresh.
- A real offline/online transition followed by a new single-use ticket and successful message delivery.
- Bob remains connected and can send after Alice’s context closes.

The critical test passed **10 consecutive times**. The complete main browser suite, including the invalid-invitation negative test, passed again afterward. Screenshots:

- `docs/evidence/critical-alice-before-refresh.png`
- `docs/evidence/critical-bob-after-reconnect.png`
- `docs/evidence/critical-bob-after-alice-close.png`

The Phase 11J real-backend experiment also passed **26/26** tests, including independent identities/stores, refresh and persistent-profile close/reopen, offline delivery, ciphertext submissions, matching safety numbers, PQ/Braid configuration and connection/delivery state. Its weaker hook-presence and repeated-send checks are not represented as attack tests; the actual tamper, replay and forged-identity attacks are the Phase 11A checks above.

## 3. Database verification

`docs/evidence/final-database-verification.json` records a read-only inspection of the isolated live browser-test database:

- 403 envelopes inspected after the final browser runs.
- 378 acknowledged and 25 pending envelopes.
- Every envelope has a ciphertext field.
- No plaintext fields or any of the test plaintext markers.
- Zero private-key field names in stored device identities.
- Zero rows in the legacy plaintext `messages` table for this E2EE-only scratch database.

The existing repository database was migrated only after creating `data/entrochat_chat.db.backup_20261218_recovery_pre_credential_migration`. Counts before and after remained 118 participants, 30 conversations, 10 messages, 62 devices, 408 prekeys, and zero envelopes. No database, identity, or IndexedDB reset was used to make a test pass.

## 4. Important limitations

- The legacy plaintext compatibility endpoint still exists for regression tests, now with authentication and membership enforcement. It is not used by the maintained React application and is not part of the E2EE acceptance path.
- Decrypted UI transcripts and authentication credentials are browser-local in localStorage; see the XSS and at-rest risks in `KNOWN_LIMITATIONS.md`.
- SDK IndexedDB record encryption uses co-located key custody and does not protect against same-origin compromise.
- Sequential replay and prekey behavior is verified; distributed multi-worker guarantees and load/DoS resistance are not claimed.
- Backend identity rotation is tested. A complete browser-driven rotation, peer warning, and re-verification flow is not part of this acceptance result.
