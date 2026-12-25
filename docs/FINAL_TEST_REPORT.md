# EntroChat — Final Test Report

**Verification date:** 2026-12-18  
**Result:** All final acceptance suites passed within the documented research-prototype scope  
**Retries:** The final local Playwright runs used the project configuration with zero retries; no failing test was hidden or skipped.

## 1. Final executed results

| Suite | Command / location | Executed result |
|---|---|---|
| Python backend, models, migrations, API and WebSocket | `python -m pytest tests/ -q` from the project root | **109 passed in 20.46s** |
| Frontend unit/component/relay adapter | `npm run test` in `frontend/` | **11 passed, 5 test files** |
| Main frontend production build | `npm run build` in `frontend/` | **Passed**; TypeScript and Vite completed, with large-chunk warnings |
| Main browser workflows | `npx playwright test --reporter=line` in `frontend/` | **2 passed in 26.5s** |
| Critical main Alice–Bob workflow | Critical Playwright test run separately ten times | **10/10 consecutive passes**; evidence retained in `docs/evidence/alice-bob-10-consecutive-runs.txt` |
| Phase 11A isolated cryptographic PoC | `npm run build`, then `npx playwright test --reporter=line` in `experiments/phase11a/` | **Build passed; 9 passed in 1.2m** |
| Phase 11J real-backend independent sessions | `npm run build`, then `npx playwright test --reporter=line` in `experiments/phase11j/` | **Build passed; 26 passed in 3.7m** |
| Sanitized live-database inspection | Read-only SQLite queries over every stored envelope | **Passed**; 403 envelopes inspected, all with ciphertext, no tested plaintext markers/fields or private-key identity fields |

The totals are not summed into a misleading single number: the ten critical runs repeat a test also included in the main browser suite, and the experiments exercise different harnesses.

## 2. Main critical browser acceptance

`frontend/tests-e2e/alice-bob-e2ee.spec.ts` uses two independent Chromium contexts. The critical test verifies:

1. Independent participant enrollment, device tokens, device registration, identities, prekeys and IndexedDB stores.
2. Live peer discovery in one shared conversation.
3. Two Alice→Bob and two Bob→Alice encrypted messages with live delivery.
4. Captured envelope submissions containing conversation IDs, ciphertext and numeric content hints, but none of the four plaintext messages.
5. Matching 60-digit safety numbers and explicit confirmation on both sides.
6. Active-conversation and browser-local transcript restoration after both pages refresh.
7. Successful encrypted messaging after refresh.
8. A real offline/online transition, a fresh single-use WebSocket ticket and successful post-reconnect delivery.
9. Bob remains connected and can send after Alice's context closes.

The second main browser test verifies that an invalid invitation is rejected without opening the room. The complete two-test suite was rerun after the stability evidence and passed **2/2**.

Screenshots retained from the critical workflow:

- `docs/evidence/critical-alice-before-refresh.png`
- `docs/evidence/critical-bob-after-reconnect.png`
- `docs/evidence/critical-bob-after-alice-close.png`

## 3. Backend and migration coverage

The 109 Python tests include the pre-existing model/entropy/messaging regressions and the new security integration coverage. Executed negative and boundary checks include:

- Missing, invalid and cross-user enrollment/device credentials.
- Cross-user device, identity and prekey mutation attempts.
- Identity tuple mismatch and incorrect compare-and-swap commitment.
- Anonymous or nonmember conversation/history access and invalid invitations.
- Sender spoofing, wrong-device acknowledgement and targeted envelope delivery.
- Scoped idempotency and replay acknowledgement without rebroadcast.
- Invalid, expired and reused WebSocket tickets.
- EC/KEM one-time prekey consumption, exhaustion and expiry.
- Fresh-database migration and additive upgrade preserving existing rows.

The repository database is at Alembic revision `a4c2f8d91e07`. A final read-only check confirmed 118 participants, 30 conversations, 10 legacy messages, 62 devices, 408 prekeys and zero envelopes—the same preserved row counts recorded before and after migration. The pre-migration backup is `data/entrochat_chat.db.backup_20261218_recovery_pre_credential_migration`.

## 4. Phase 11A cryptographic negative tests

The final **9/9** PoC run includes actual adversarial checks rather than only UI assertions:

- A flipped ciphertext bit is rejected with message-authentication failure; no plaintext is delivered, and a subsequent valid control decrypts once.
- A replayed envelope returns the SDK `duplicate` outcome and does not produce a second delivery.
- A wrong-identity client cannot install a forged bundle or deliver a forged envelope; relay takeover is refused and the pinned identity remains unchanged.
- Relay state contains ciphertext/public prekey material, no test plaintext and no private-key fields.
- Identity/session state and matching safety numbers survive refresh.
- Alice and Bob have separate IndexedDB databases, identity keys and database keys.

## 5. Phase 11J real-backend suite

The final **26/26** run comprises:

| File | Passed | Coverage |
|---|---:|---|
| `full-flow.spec.ts` | 6/6 | Bidirectional messaging, refresh, peer close/reopen, persistence and storage independence |
| `persistence.spec.ts` | 4/4 | Alice/Bob identity and session persistence, IndexedDB and safety-number persistence |
| `storage-isolation.spec.ts` | 4/4 | Separate stores/keys, no cross-contamination, independent device registration and prekeys |
| `security.spec.ts` | 9/9 | Ciphertext submission, safety numbers, identity uniqueness, configuration/hooks and fresh-context isolation |
| `two-browser-e2e.spec.ts` | 3/3 | Complete refresh/close/reopen lifecycle, connection status and delivery indicators |

Two test names need precise interpretation: the Phase 11J “wrong identity” test verifies registration of the SDK identity-change hook, and its “replay” test is a repeated-send UI smoke check. The actual forged-identity and replayed-envelope attacks are the Phase 11A tests described above; this report does not use the weaker Phase 11J checks as substitutes.

Recovery included failing intermediate runs. In particular, the full Phase 11J suite reached 24/26 before the final correction: single-participant initialization was incorrectly treated as requiring a peer bundle. The final correction preserves local startup when the peer is absent, reuses existing sessions after refresh, and keeps a single active envelope-receive path. The final combined run then passed all 26 tests.

## 6. Final database evidence

`docs/evidence/final-database-verification.json` records a read-only, sanitized inspection of the isolated live browser-test database after the final browser runs:

- 403 envelopes: 378 acknowledged and 25 pending.
- Every envelope has a ciphertext field.
- No maintained-app or Phase 11J plaintext marker was found.
- No plaintext payload field was found.
- No private/secret field name was found in stored device identities.
- Zero rows in the legacy plaintext `messages` table for this E2EE-only scratch database.

No raw token, key, ciphertext or message content is included in that evidence file. Browser stress tests used a scratch database outside the repository; the preserved repository database was not used for those runs.

## 7. Non-failing warnings and unverified boundaries

- Python emitted a `pytest-asyncio` configuration deprecation warning; it did not affect the result.
- Frontend and experiment production builds emitted large-chunk warnings. Builds succeeded; bundle optimization remains unfinished.
- SDK logs can include an expected initial prekey/session retry before a successful decrypt. Passing assertions require the subsequent authenticated delivery; a log line alone is not treated as proof of security.
- No load, distributed multi-worker, multi-device fanout, long-lived token, clock-skew or external security-audit testing is claimed.
- Plaintext UI transcripts and authentication credentials remain in browser-local storage, and SDK IndexedDB encryption keys are co-located. See `KNOWN_LIMITATIONS.md`.
