# Phase 11J — Two-Browser E2E Test Results

**Final verification:** 2026-12-18  
**Status:** **26/26 passed** against the live FastAPI backend  
**Supersedes:** The earlier, unreproduced 25/25 version of this report

## Test execution summary

The final commands were:

```bash
cd experiments/phase11j
npm run build
npx playwright test --reporter=line
```

The TypeScript/Vite production build passed with large-chunk warnings. Playwright then ran all 26 tests serially with zero local retries and reported **26 passed in 3.7m**.

| Suite | Tests | Passed | Failed |
|---|---:|---:|---:|
| Full Flow | 6 | 6 | 0 |
| Persistence | 4 | 4 | 0 |
| Storage Isolation | 4 | 4 | 0 |
| Security Properties | 9 | 9 | 0 |
| Two-Browser E2E | 3 | 3 | 0 |
| **Total** | **26** | **26** | **0** |

The old summary omitted the ninth Security Properties test and incorrectly described some assertions. Those descriptions are corrected below.

## Verified behavior

### Full flow and persistence

- Alice and Bob initialize independent participants, devices, identities and prekeys.
- Encrypted messages travel in both directions and continue across refresh.
- Existing SDK sessions are reused after refresh rather than replaced with a new prekey session.
- Closing Alice does not disconnect Bob.
- A persistent Alice browser profile restores the same registration ID after close/reopen and receives Bob's offline message.
- Browser-local transcripts and IndexedDB state are restored without resetting identities.
- Safety numbers and fingerprints remain consistent across refresh.

### Independent storage and devices

- Separate browser contexts have separate IndexedDB databases and database keys.
- X25519 keys, Ed25519 keys and registration IDs differ between participants.
- Identity/session stores do not contain the other participant's private identity.
- Device metadata uses the SDK public `userId` and `deviceId` properties and is independent per participant.
- Prekey inventories are stored independently.

### Security properties

- Real envelope submissions contain ciphertext rather than the test plaintext.
- Both participants compute the same 60-digit safety number from the SDK's 64-byte composite fingerprint.
- Identity keys and registration IDs are unique per participant.
- Post-quantum and Braid configuration is present.
- Content recovery reports co-located key custody with `allow-co-located-key` mode.
- The SDK identity-change hook is registered.
- A fresh nonpersistent context creates a different identity rather than sharing another context's session state.
- Sent and received messages display distinct delivery arrows, and connection status changes independently.

**Assertion-scope correction:** the Phase 11J test named “Wrong identity is rejected” checks hook registration; its “Replay protection” test is a repeated-send UI smoke check. They are not standalone adversarial attack proofs. The actual forged-identity rejection, replayed-envelope deduplication and tampered-ciphertext rejection tests are in Phase 11A and passed **9/9** in the final run.

## Complete two-browser lifecycle

The complete lifecycle test verifies all of the following in one run:

1. Alice and Bob start in isolated contexts; Alice uses a temporary persistent profile for close/reopen.
2. Alice→Bob and Bob→Alice encrypted messages are delivered.
3. Both refresh and continue exchanging encrypted messages using their persisted sessions.
4. Alice closes; Bob remains connected and sends an offline message.
5. Alice reopens with the same identity and receives Bob's pending message.
6. Alice sends another message after reopening.
7. Both final transcripts contain all six expected messages.

## Corrections made during recovery

The previous success claim was not accepted without reproduction. Recovery exposed and corrected:

- Double-base64 identity encoding and missing local private prekey storage.
- Incomplete relay methods and incorrect 204 response handling.
- Nonpersistent contexts incorrectly used for close/reopen persistence assertions.
- Incorrect runtime config/hook/fingerprint/device metadata assumptions.
- Duplicate envelope processing through both a raw WebSocket handler and the SDK relay subscription.
- Unnecessary new prekey-session establishment after every refresh.
- Fatal local initialization when a participant started before its peer had uploaded a bundle.

Intermediate failing runs were retained in the recovery history. The final combined run passed all 26 tests only after these corrections.

## Environment and scope

- Backend: FastAPI on `http://localhost:8000`, using an isolated scratch SQLite database.
- Frontend: built Phase 11J assets served on `http://localhost:3002`.
- Browser: Chromium via Playwright, one worker.
- SDK: `@open-e2ee/signal-protocol-sdk` v15.
- Close/reopen persistence: temporary persistent browser profile; ordinary isolated contexts are intentionally not expected to share IndexedDB.

This experiment supports the main-application result but does not replace the maintained React application's own **2/2** browser tests or **10/10** critical-run stability evidence. It remains a research prototype with the storage, key-custody, legacy-compatibility and deployment limitations documented in `KNOWN_LIMITATIONS.md`.
