# EntroChat — End-to-End Software Testing Report

**Test date:** 2026-12-10  
**Test type:** Senior QA / exploratory testing from a real end-user perspective  
**Application tested:** Current main application in `frontend/` and `src/entrochat/messaging/`  
**Overall assessment:** **Not Functional**  
**Application code changed during assessment:** No. Only this report, supporting evidence, and screenshots were added.

---

## 1. Executive Summary

EntroChat is a research prototype for one-to-one messaging with an intended Signal Protocol–based end-to-end-encrypted path. The current application is visually polished and the initial onboarding flow works: a user can choose a display name, register a browser device, create a conversation, share its UUID, and have another browser join it.

However, the primary user workflow—sending an encrypted message—cannot currently be completed in the main application. Both users saw repeated SDK errors while establishing the secure session, no E2EE envelope was stored, no E2EE message was delivered, and safety-number verification could not complete. The project's existing Playwright browser suite independently reproduced the same failures: **1 of 5 tests passed and 4 failed**.

The assessment also found a serious authorization weakness. The `/api/v1` device-token endpoint lets an unauthenticated caller request a token for an arbitrary test participant and device; device metadata and queued envelopes can also be retrieved without authentication. The older plaintext WebSocket remains exposed and can persist plaintext, including displaying that plaintext in a screen labeled “End-to-End Encrypted.” These are not cosmetic issues: they undermine the application’s central security promise.

The application is therefore assessed as **Not Functional**. The setup and room-management portions work, but the core messaging workflow is blocked and the security boundaries are unsafe if the service is exposed beyond a trusted local machine.

### Headline results

| Measure | Result |
|---|---:|
| Total scenarios defined | 52 |
| Executed | 44 |
| Passed | 21 |
| Failed | 21 |
| Blocked | 2 |
| Not tested | 8 |
| P0 bugs | 1 |
| P1 bugs | 8 |
| P2 bugs | 6 |
| P3 bugs | 1 |
| Frontend production build | **PASS**, with large-chunk warnings |
| Backend automated tests | **100 / 100 PASS** |
| Frontend unit/component tests | **7 / 7 PASS** |
| Existing browser E2E suite | **1 / 5 PASS, 4 FAIL** |
| Backend startup / health | **PASS** (`GET /healthz` → 200) |

---

## 2. Application Overview

### Purpose and target users

The root README describes EntroChat as a **research prototype for end-to-end encrypted one-to-one messaging**, alongside earlier camera-entropy research phases. The intended users are researchers and developers evaluating the protocol and integration—not production end users. The UI presents a simplified display-name identity, room creation/joining, a chat composer, identity verification, and a mobile-responsive layout.

### Architecture identified

| Layer | Implementation |
|---|---|
| Frontend | React 19 + TypeScript + Vite 8 in `frontend/` |
| Backend | FastAPI in `src/entrochat/messaging/` |
| Database | SQLAlchemy 2 + SQLite (`data/entrochat_chat.db` by default) |
| Real-time transport | WebSockets for legacy plaintext messages and E2EE envelope delivery |
| Cryptography | `@open-e2ee/signal-protocol-sdk@15.0.0`, with PQXDH, Double Ratchet, SPQR, and Braid required by client configuration |
| Client storage | Per-user IndexedDB store named from the participant UUID |
| Authentication model | Display-name participant plus a 15-minute opaque device token; no password or account credential |
| API surface | Legacy `/api/participants`, `/api/conversations`, `/api/ws/...` and `/api/v1/...` E2EE endpoints |

### Expected primary workflow

1. Open the welcome screen and choose a display name.
2. Complete device-token, device-registration, and crypto setup.
3. Create a conversation and share its UUID.
4. Have the second participant join.
5. Establish an E2EE session.
6. Exchange messages in both directions.
7. Verify the contact’s safety number.
8. Refresh/reconnect and recover prior state.
9. Leave the conversation.

Steps 1–4 worked. Steps 5–9 were blocked or defective in the tested build.

### Documentation and security-claim inconsistency

The repository contains conflicting statements:

- The root README says genuine E2EE exists for one-to-one messaging and that the backend never receives plaintext.
- `frontend/README.md` says messages are **not** end-to-end encrypted.
- The FastAPI application description says the prototype is not E2EE.
- The welcome screen and conversation-hub footer say messages are **not** end-to-end encrypted.
- The chat screen can display an **“End-to-End Encrypted”** badge.
- A live legacy WebSocket path still stores and relays plaintext.

This inconsistency is itself a user-trust and security-UX defect (BUG-010 and BUG-004).

---

## 3. Testing Environment

| Item | Value |
|---|---|
| OS | Windows, win32 |
| Workspace | `C:\Users\Shubham Sattigeri\desktop\shubham\encrypt\entrochat` |
| Python | 3.12.10 |
| FastAPI | 0.165.0 |
| SQLAlchemy | 2.1.9 |
| Uvicorn | 0.55.0 |
| Node.js | 26.13.1 |
| npm | 11.20.0 |
| React / Vite | React 19.3.1 / Vite 8.4.0 |
| Vitest | 4.1.12 |
| Playwright | 1.65.2, Chromium |
| Frontend URL | `http://127.0.0.1:5173` |
| Backend URL | `http://127.0.0.1:8000` |
| Health check | `GET http://127.0.0.1:8000/healthz` → `200 {"status":"ok"}` |
| Desktop viewport | 1440 × 900 |
| Mobile viewport | 390 × 844, touch emulation |
| Backend data | Isolated QA SQLite database outside the repository; the repository’s existing database was not reset or modified |
| Test data | Purpose-built QA display names, participants, conversations, one known plaintext marker, and one malformed-token simulation |
| Secrets handling | No raw token, ticket, private key, or plaintext credential is included in this report or evidence files |

The backend was run with `ENTROCHAT_CHAT_DATABASE_URL` pointing to an isolated temporary SQLite file. The normal Vite development server proxied `/api` traffic to FastAPI.

---

## 4. Features and Workflows Tested

### First-time experience

- Welcome-screen purpose, labels, CTA, empty state, and prototype warning.
- Empty, whitespace-only, 40-character, and 41-character display-name input.
- Participant creation and browser-local identity retention.
- All three device-registration steps and their loading/error states.
- Independent onboarding in separate browser contexts.

### Core functionality

- Create a conversation and obtain its UUID.
- Join a conversation by UUID in a second browser context.
- Display of participants in the room.
- Sender-side send action and recipient-side delivery.
- Bidirectional reply.
- Local sender confirmation.
- Message history after refresh/rejoin.
- Leave-conversation membership deletion.
- Conversation enumeration and unauthorized join attempts.
- Safety-number generation and verification.
- Backend process restart and WebSocket recovery.

### Input validation

- Blank and whitespace-only display names.
- 40/41-character display-name boundary.
- Blank and whitespace-only messages.
- 4000/4001-character message boundary.
- Malformed conversation UUID.
- Well-formed but nonexistent conversation UUID.
- Unicode, emoji, ampersands, quotes, and script-like text.
- Rapid repeated submit behavior.
- Legacy WebSocket blank, malformed, oversized, and duplicate payloads through the automated backend suite.

### Authentication and sessions

- New participant and device enrollment.
- Device-token expiry behavior and expiry metadata.
- Invalid/expired-token recovery in the UI.
- Unauthorized history access.
- Unauthenticated device-token creation.
- Unauthenticated device, prekey, and envelope retrieval.
- Envelope sender identity enforcement.
- Conversation membership checks for history and WebSockets.
- Refresh behavior and active-conversation persistence.
- Conversation leave and membership removal.

### UI, accessibility, and responsiveness

- Desktop welcome, registration, hub, chat, and verification states.
- 390-pixel mobile welcome, hub, and chat.
- Horizontal-overflow measurement.
- Dialog opening, focus location, and Escape dismissal.
- Visible labels, roles, alerts, loading indicators, empty states, and error states.
- Browser console and failed network request review.

### Reliability, performance, and security

- Simulated API unavailability.
- Browser offline emulation.
- Actual backend stop/restart with an established browser connection.
- SQLite persistence inspection.
- Production build and bundle-size review.
- Backend startup/access-log review.
- Safe authorization checks using test-only identities.
- Legacy plaintext relay boundary check.
- CSP/response-header inspection.

---

## 5. End-to-End Test Results

### Summary

- **Executed:** 44
- **Passed:** 21
- **Failed:** 21
- **Blocked:** 2
- **Not tested:** 8 (listed in Section 12)

Full structured results: [`evidence/end_user_qa_scenario_results.json`](evidence/end_user_qa_scenario_results.json).

| ID | Scenario | Status | Actual result |
|---|---|---|---|
| E2E-001 | First-time welcome screen explains the application | PASS | Purpose and start action were visible. |
| E2E-002 | Blank/whitespace display names rejected | PASS | Continue remained disabled. |
| E2E-003 | Display-name 40-character boundary | PASS | 41 entered characters were truncated to 40. |
| E2E-004 | Identity creation leads to registration | PASS | Device Registration wizard appeared. |
| E2E-005 | Participant identity retained locally | PASS | A participant UUID was stored. |
| E2E-006 | Three-step registration completes | PASS | Hub rendered after all steps. |
| E2E-007 | Second participant registers independently | PASS | Second browser context reached the hub. |
| E2E-008 | Create conversation and obtain UUID | PASS | Chat opened with a UUID. |
| E2E-009 | Second participant joins by UUID | PASS | Join returned HTTP 200. |
| E2E-010 | Creator roster updates after peer joins | **FAIL** | Creator showed 1 participant; joiner showed 2. |
| E2E-011 | Creator sends immediately after peer joins | **FAIL** | “No recipient found”; draft retained. |
| E2E-012 | Re-enter room refreshes roster | PASS | Creator showed 2 participants after rejoin. |
| E2E-013 | Encrypted delivery after roster refresh | **FAIL** | Recipient did not receive the message. |
| E2E-014 | Sender sees local send confirmation | **FAIL** | Sent text was absent from sender transcript. |
| E2E-015 | Bidirectional encrypted reply | **FAIL** | Reply was not received. |
| E2E-016 | Blank/whitespace message rejected | PASS | Send was disabled for whitespace. |
| E2E-017 | Unicode/special characters round-trip | **FAIL** | Message did not round-trip because the send path failed. |
| E2E-018 | Message 4000-character boundary | PASS | 4001 entered characters were truncated to 4000. |
| E2E-019 | Rapid duplicate submission | **BLOCKED** | No envelope was submitted because session establishment failed. |
| E2E-020 | Refresh preserves conversation access | PASS | Refresh returned to the hub; room could be reopened. |
| E2E-021 | Previous E2EE messages restored after refresh | **BLOCKED** | No E2EE message had been delivered due to the upstream failure. |
| E2E-022 | Malformed conversation ID message | **FAIL** | UI displayed `[object Object]`. |
| E2E-023 | Unknown conversation ID message | PASS | “Conversation does not exist” displayed. |
| E2E-024 | Verification dialog Escape dismissal | **FAIL** | Dialog stayed open; focus was not moved into it. |
| E2E-025 | Safety number reaches pending state | **FAIL** | “No pinned identity exists…” error. |
| E2E-026 | Encryption messaging is consistent | **FAIL** | Hub says not E2EE; chat badge says E2EE. |
| E2E-027 | Leave removes conversation membership | PASS | Membership was removed and UI returned to hub. |
| E2E-028 | Browser offline state is visible and recovers | **FAIL** | UI continued to show Connected during offline emulation. |
| E2E-029 | New user sees only authorized conversations | **FAIL** | New user saw 5 unrelated room rows. |
| E2E-030 | Room join requires authorization | **FAIL** | Unrelated participant joined by UUID with HTTP 200. |
| E2E-031 | History rejects non-member identifier | PASS | HTTP 403. |
| E2E-032 | Device token cannot be self-issued | **FAIL** | Unauthenticated request returned HTTP 201. |
| E2E-033 | Device metadata requires authentication | **FAIL** | Unauthenticated request returned HTTP 200. |
| E2E-034 | Envelope sender is authenticated | **FAIL** | Sender-spoofing attempt reached a server error instead of 401/403. |
| E2E-035 | Offline envelope pull requires authentication | **FAIL** | Unauthenticated request returned HTTP 200. |
| E2E-036 | No plaintext relay bypass exists | **FAIL** | Legacy WebSocket relayed and persisted the plaintext marker. |
| E2E-037 | UI recovers from expired device token | **FAIL** | “Token not found”; no renewal path; UI still said Connected. |
| E2E-038 | Backend-unavailable message is actionable | **FAIL** | Raw “Failed to fetch” displayed. |
| E2E-039 | Welcome screen fits 390-pixel viewport | PASS | No horizontal overflow. |
| E2E-040 | Hub fits 390-pixel viewport | PASS | No horizontal overflow. |
| E2E-041 | Chat fits and remains operable on mobile | PASS | No horizontal overflow; composer control visible. |
| E2E-042 | Initial page load performance | PASS | Load event measured 296 ms. |
| E2E-043 | Data persists across backend restart | PASS | Conversation row remained in SQLite. |
| E2E-044 | Chat recovers after backend restart | **FAIL** | Stayed Reconnecting and reused the revoked ticket. |

### Important interpretation

Several failed message scenarios share the same upstream root cause rather than representing separate input defects. They were retained in the results because each represents a distinct user-visible expectation: first send, delivery, reply, local confirmation, special-character round-trip, and safety-number generation.

---

## 6. Usability and UI Findings

### What worked well

- The welcome screen is visually clear and states the basic purpose.
- The initial CTA and display-name field are easy to find.
- Empty-state wording is friendly: “No conversations yet” and “This is the beginning.”
- The room hub clearly separates “Start a conversation” from “Join with an ID.”
- Participant names and room UUIDs are visible in the chat header.
- The composer has a clear Enter-to-send hint and accessible label.
- Loading states are shown for registration, room list, and message history.
- Connection, verification, and E2EE badges provide visible state feedback.
- The mobile layout adapts cleanly at 390 pixels, with no measured horizontal overflow.
- The design has a consistent visual language and no broken image assets were observed.

### Usability problems

1. **The core action is blocked after successful-looking onboarding.** The user reaches a connected-looking chat, but the message does not deliver and technical errors appear in the transcript.
2. **The creator must discover a non-obvious workaround.** Returning to the hub and re-entering the room refreshes the participant roster; this is not explained.
3. **The registration wizard exposes protocol jargon**—“X25519 + Ed25519,” “KEM prekeys,” and “Signal Protocol SDK”—without explaining what the user is trusting or what success means.
4. **Encryption messaging is contradictory.** A user cannot reasonably know whether a conversation is encrypted.
5. **Errors are not user-centered.** Examples include `[object Object]`, `Failed to fetch`, `Token not found`, `No pinned identity exists for user …`, and `No recipient found`.
6. **No success toast or delivery state** confirms a sent message. The sender receives no local echo.
7. **Verification is not keyboard-complete.** Focus is not moved into the modal, background content is not inert, and Escape does not close it.
8. **The active conversation is not restored after refresh.** The user must find and rejoin the room manually.
9. **The app does not explain token expiry.** A 15-minute token is stored, but no renewal or reauthentication UI exists.
10. **The “Messages persist locally” claim is unclear.** The tested implementation persists room records in server-side SQLite, while E2EE history restoration could not be completed because the send path failed.

---

## 7. Functional Bugs

### BUG-001 — E2EE authentication boundary is not enforced

- **Severity:** **P0 — Critical**
- **Feature affected:** Device authentication, device management, prekeys, envelope relay, offline pull
- **Steps to reproduce:**
  1. Create a test participant.
  2. Send `POST /api/v1/auth/device-token` with that participant’s UUID and device ID, without an `Authorization` header.
  3. Call `GET /api/v1/devices/{user_id}` without authentication.
  4. Call `GET /api/v1/envelopes/pull?user_id=...&device_id=1&since=0` without authentication.
- **Expected:** Unauthenticated enrollment/token creation is rejected with 401/403; protected data requires a token bound to the requested user/device.
- **Actual:** Token creation returned **201**; device metadata returned **200**; envelope pull returned **200**.
- **Evidence:** E2E-032, E2E-033, E2E-035; [`evidence/end_user_qa_scenario_results.json`](evidence/end_user_qa_scenario_results.json).
- **Likely root cause:** `src/entrochat/messaging/routes.py` does not enforce the `Authorization` header on `/api/v1` routes. `DeviceTokenService.create_token` ignores the submitted `credentials`. The envelope route contains an explicit “In production, extract from device token” comment, showing that enforcement is deferred.
- **Recommended fix:** Require a hashed, unexpired bearer token on every protected endpoint; verify token user/device against path and sender fields; use a real enrollment proof or account credential; authorize conversation list/join/pull per participant; add negative authorization tests for every route.

### BUG-002 — Prekey contract mismatch prevents secure-session establishment and all E2EE messaging

- **Severity:** **P1 — High**
- **Feature affected:** Session establishment, sending, receiving, replies, identity verification
- **Steps to reproduce:**
  1. Register Alice and Bob independently.
  2. Alice creates a room; Bob joins.
  3. Re-enter the room if necessary so Alice has both participant IDs.
  4. Send a message.
- **Expected:** A secure session is established and the message is encrypted and delivered.
- **Actual:** The browser repeatedly logged `[MultiDevice] Failed to establish session … deviceId must be a non-negative integer`. No E2EE envelope was submitted or stored; neither side received the message. The existing Playwright exchange test timed out.
- **Evidence:** E2E-013–E2E-017, E2E-025; [`evidence/end_user_qa_browser_summary.json`](evidence/end_user_qa_browser_summary.json); [`screenshots/end_user_qa/21-existing-e2e-message-exchange-failure.png`](screenshots/end_user_qa/21-existing-e2e-message-exchange-failure.png); database snapshot shows `envelopes: 0`.
- **Likely root cause:** The backend returns a snake_case prekey bundle (`device_id`, `registration_id`, `ec_signed_pre_key`, etc.) in `schemas.py`, but `frontend/src/crypto/relay.ts` returns the response unchanged to the SDK. SDK v15 expects camelCase fields such as `deviceId`, `registrationId`, `ecSignedPreKey`, and `publicKey`.
- **Recommended fix:** Define and enforce one canonical wire contract; normalize the backend response in the relay adapter; add a schema/contract test using real SDK types; then rerun bidirectional send, receive, offline replay, and safety-number tests.

### BUG-003 — Conversation creator’s participant roster remains stale, blocking the first send

- **Severity:** **P1 — High**
- **Feature affected:** Room membership updates and message recipient selection
- **Steps to reproduce:**
  1. Alice creates a room; her room initially contains one participant.
  2. Bob joins using the room UUID.
  3. Alice, still in the open room, types and sends a message.
- **Expected:** Alice’s roster updates to include Bob and the message sends to him.
- **Actual:** Alice still showed one participant. The send failed with “No recipient found,” and the draft remained in the composer. Leaving and re-entering the room fixed the roster but was not explained.
- **Evidence:** E2E-010, E2E-011; [`screenshots/end_user_qa/05-stale-roster-send-failure.png`](screenshots/end_user_qa/05-stale-roster-send-failure.png).
- **Likely root cause:** The creator stores the creation response in React state and receives no membership-update event. `useCryptoSocket` derives the recipient from that stale `conversation.participants` array.
- **Recommended fix:** Return and consume membership updates, refresh the room when a peer joins, subscribe to room-presence events, and never infer a single recipient from a potentially stale array without handling the one-to-one invariant.

### BUG-004 — Legacy plaintext relay remains enabled and plaintext appears under an E2EE badge

- **Severity:** **P1 — High**
- **Feature affected:** Message confidentiality, E2EE trust boundary, message history
- **Steps to reproduce:**
  1. Use the legacy `/api/ws/conversations/{id}?participant_id=...` WebSocket as a room member.
  2. Send a known plaintext marker.
  3. Observe receipt by another room member and the SQLite `messages` row.
  4. Re-enter the current chat screen.
- **Expected:** The advertised E2EE path has no alternate plaintext persistence/relay route, and plaintext is never presented as an E2EE message.
- **Actual:** The legacy socket returned a plaintext `message_ack`, another member received the literal plaintext, and SQLite stored it with `is_e2ee = 0`. The current E2EE chat later displayed that plaintext beneath an “End-to-End Encrypted” badge.
- **Evidence:** E2E-036; [`screenshots/end_user_qa/15-expired-token-recovery.png`](screenshots/end_user_qa/15-expired-token-recovery.png); database snapshot contains two plaintext rows and zero E2EE envelopes.
- **Likely root cause:** The backward-compatible plaintext WebSocket and `messages` table remain active. `ChatScreen` loads plaintext history from `/messages` into the same transcript used for decrypted E2EE events.
- **Recommended fix:** Remove or feature-flag the plaintext endpoint in E2EE builds; use separate data types/transcripts by mode; prevent plaintext records from being merged into an E2EE view; fail closed if transport mode cannot be determined.

### BUG-005 — Conversation enumeration and joining have no authorization boundary

- **Severity:** **P1 — High**
- **Feature affected:** Conversation privacy, membership, unauthorized access
- **Steps to reproduce:**
  1. Create a new participant in a separate browser context.
  2. Observe the “Available conversations” list before joining anything.
  3. Submit one listed room UUID through “Join with an ID.”
- **Expected:** A user sees only authorized rooms and cannot join without an owner/invite authorization.
- **Actual:** The new user saw 5 unrelated rooms, including participant names and UUIDs. Joining one returned **200** and added the user to the room.
- **Evidence:** E2E-029, E2E-030; [`screenshots/end_user_qa/12-conversation-privacy-list.png`](screenshots/end_user_qa/12-conversation-privacy-list.png).
- **Likely root cause:** `GET /api/conversations` returns every repository conversation, and `ConversationService.join` adds any valid participant UUID to any existing conversation without an invite token or owner approval.
- **Recommended fix:** Scope listings to the authenticated participant; issue expiring, single-use invite tokens; require owner/invite authorization on join; avoid exposing unrelated participant metadata; audit existing rooms for unintended membership.

### BUG-006 — Envelope submission crashes when `declared_device_ids` is a list

- **Severity:** **P1 — High**
- **Feature affected:** E2EE envelope persistence and delivery
- **Steps to reproduce:**
  1. Submit a schema-valid envelope to the test device endpoint with `declared_device_ids: [1]`.
  2. Observe the server response and traceback.
- **Expected:** The envelope is serialized and stored, or rejected with a meaningful 4xx validation error.
- **Actual:** The endpoint returned **500** with `sqlite3.ProgrammingError: type 'list' is not supported` while binding `declared_device_ids`.
- **Evidence:** E2E-034 and the backend traceback captured during the safe test; no raw secret was recorded.
- **Likely root cause:** `Envelope.declared_device_ids` is a SQLAlchemy `Text` column in `models.py`, but `EnvelopeService.submit_envelope` assigns the Python list directly.
- **Recommended fix:** Serialize the list to JSON consistently (or use a JSON column), add a model round-trip test, and add an endpoint test with the exact SDK envelope shape.

### BUG-007 — Backend restart leaves the client stuck reusing a revoked WebSocket ticket

- **Severity:** **P1 — High**
- **Feature affected:** Reliability, reconnection, backend recovery
- **Steps to reproduce:**
  1. Open a chat and establish its WebSocket connection.
  2. Stop the FastAPI process.
  3. Restart FastAPI against the same database.
  4. Wait for retry attempts.
- **Expected:** The client obtains a fresh ticket and returns to Connected.
- **Actual:** The UI changed to Reconnecting but never recovered. Browser errors showed repeated handshake failures using the same ticket, and the UI remained Reconnecting.
- **Evidence:** E2E-044; [`screenshots/end_user_qa/20-backend-restart-reconnect.png`](screenshots/end_user_qa/20-backend-restart-reconnect.png).
- **Likely root cause:** The server marks a WebSocket ticket revoked when first used. The client captures one ticket outside the reconnect closure and reuses the same URL on every retry.
- **Recommended fix:** Mint a new ticket for every connection attempt; distinguish authentication rejection from transient network failure; show a recoverable “Session expired—reconnecting” state; test restart and ticket-expiry recovery end to end.

### BUG-008 — Device-token expiry has no renewal path and status can falsely show Connected

- **Severity:** **P1 — High**
- **Feature affected:** Long-lived sessions, authentication expiry, recovery
- **Steps to reproduce:**
  1. Complete device registration.
  2. Simulate an expired/corrupt token in browser-local device state.
  3. Reload and rejoin a room.
- **Expected:** The app detects expiry, offers renewal/reauthentication, and does not claim Connected.
- **Actual:** The ticket request returned **401** with “Token not found.” The screen still showed Connected, and no renew/register/sign-in action appeared. The documented token lifetime is only 15 minutes and the frontend never uses the returned `expires_in_seconds`.
- **Evidence:** E2E-037; [`screenshots/end_user_qa/15-expired-token-recovery.png`](screenshots/end_user_qa/15-expired-token-recovery.png).
- **Likely root cause:** The opaque token is saved once in localStorage. There is no expiry timestamp, proactive refresh, retry-on-401, or registration-renewal flow.
- **Recommended fix:** Track expiry, refresh before expiry, handle 401 by opening a reauthentication/renewal flow, clear invalid state, and keep connection status tied to actual WebSocket readiness.

### BUG-009 — Safety-number verification cannot complete

- **Severity:** **P1 — High**
- **Feature affected:** Contact verification, identity-change safety workflow
- **Steps to reproduce:**
  1. Enter a two-person room.
  2. Select **Verify Identity**.
  3. Select **Generate Safety Number**.
- **Expected:** A safety number is shown, state becomes Pending Verification, and both users can compare and confirm it.
- **Actual:** Generation failed with “No pinned identity exists for user …”; Pending Verification was never reached.
- **Evidence:** E2E-025; [`screenshots/end_user_qa/09-verification-result.png`](screenshots/end_user_qa/09-verification-result.png); existing suite failure [`screenshots/end_user_qa/22-existing-e2e-verification-failure.png`](screenshots/end_user_qa/22-existing-e2e-verification-failure.png).
- **Likely root cause:** Verification depends on the same broken prekey/session establishment path; no contact identity is pinned for the peer.
- **Recommended fix:** Resolve BUG-002 first, then explicitly pin the fetched composite identity during session establishment and test two-sided numeric/fingerprint equality, confirmation, mismatch, rotation, and refresh persistence.

### BUG-010 — Encryption claims contradict each other across the user journey

- **Severity:** **P2 — Medium**
- **Feature affected:** Trust, onboarding, documentation, footer/header status
- **Steps to reproduce:**
  1. Read the welcome screen: “Messages are currently not end-to-end encrypted.”
  2. Read the hub footer: “Messages are not end-to-end encrypted.”
  3. Enter a chat and observe the “End-to-End Encrypted” badge.
- **Expected:** One accurate, consistent statement of the active transport mode.
- **Actual:** The same application simultaneously claims messages are and are not E2EE.
- **Evidence:** E2E-026; [`screenshots/end_user_qa/10-encryption-claim-contradiction.png`](screenshots/end_user_qa/10-encryption-claim-contradiction.png).
- **Likely root cause:** Static Phase-9 copy was retained while the Phase-11 E2EE UI was added; README and API descriptions were not reconciled.
- **Recommended fix:** Define the actual supported mode per build, render it from runtime capability/state, remove contradictory static copy, and update all documentation together.

### BUG-011 — Malformed conversation IDs display `[object Object]`

- **Severity:** **P2 — Medium**
- **Feature affected:** Join form validation and error handling
- **Steps to reproduce:**
  1. Enter `not-a-uuid` in “Join with an ID.”
  2. Submit.
- **Expected:** A clear message such as “Enter a valid conversation UUID.”
- **Actual:** The UI displayed `[object Object]`.
- **Evidence:** E2E-022; [`screenshots/end_user_qa/08-malformed-conversation-id.png`](screenshots/end_user_qa/08-malformed-conversation-id.png).
- **Likely root cause:** FastAPI validation returns an array in `detail`; `frontend/src/api.ts` assumes a string and passes the array to `Error`, which stringifies it poorly.
- **Recommended fix:** Validate UUID format in the form before sending; normalize FastAPI `detail` arrays in the API client; present field-specific messages.

### BUG-012 — Backend unavailability produces a raw, non-actionable error

- **Severity:** **P2 — Medium**
- **Feature affected:** Error handling and recovery guidance
- **Steps to reproduce:**
  1. Simulate all `/api/**` requests failing at the browser network layer.
  2. Reload the conversation hub.
- **Expected:** “Cannot reach the server. Check your connection and retry,” with a Retry control.
- **Actual:** The only message was “Failed to fetch.”
- **Evidence:** E2E-038; [`screenshots/end_user_qa/16-backend-unavailable.png`](screenshots/end_user_qa/16-backend-unavailable.png).
- **Likely root cause:** The API client does not catch `TypeError` from `fetch` and translate it into a user-facing state.
- **Recommended fix:** Normalize network errors, distinguish timeout/offline/server errors, offer Retry, and preserve the user’s draft/room context.

### BUG-013 — Verification dialog does not manage focus and Escape does not close it

- **Severity:** **P2 — Medium**
- **Feature affected:** Keyboard accessibility and modal behavior
- **Steps to reproduce:**
  1. Select **Verify Identity**.
  2. Press Escape without first clicking inside the dialog.
- **Expected:** Focus moves into the dialog; Escape closes it; focus remains trapped while open and returns to the trigger on close.
- **Actual:** The dialog opened, but focus remained on the page body/background trigger. Escape did not close it.
- **Evidence:** E2E-024; [`screenshots/end_user_qa/09-verification-result.png`](screenshots/end_user_qa/09-verification-result.png).
- **Likely root cause:** `VerificationDialog` puts `onKeyDown` on the overlay without giving it focus, and implements no focus trap, initial focus, or focus restoration.
- **Recommended fix:** Use a tested dialog primitive or implement initial focus, focus trap, inert background, Escape handling, and trigger-focus restoration.

### BUG-014 — Short-lived WebSocket tickets are written to access logs in query strings

- **Severity:** **P2 — Medium**
- **Feature affected:** Credential/logging hygiene
- **Steps to reproduce:**
  1. Establish an E2EE WebSocket.
  2. Inspect Uvicorn access output.
- **Expected:** Authentication secrets are not written to logs, or query-string secrets are redacted.
- **Actual:** The access log recorded the complete WebSocket URL, including a `ticket=` value. The value is intentionally omitted from this report.
- **Evidence:** Backend access log review; ticket values were not copied into report/evidence files.
- **Likely root cause:** The ticket is passed in the URL query string and default access logging includes the full query.
- **Recommended fix:** Prefer a short-lived header/subprotocol credential, disable query logging, redact sensitive parameters, restrict log access, and rotate any ticket that may have been exposed.

### BUG-015 — Frontend responses do not include a Content Security Policy

- **Severity:** **P2 — Medium**
- **Feature affected:** Browser hardening against XSS/same-origin compromise
- **Steps to reproduce:**
  1. Request the frontend root.
  2. Inspect response headers.
- **Expected:** The documented restrictive CSP is present, particularly given the co-located IndexedDB key model.
- **Actual:** No `Content-Security-Policy` header was present in the tested frontend response.
- **Evidence:** Live response-header inspection; the repository’s own `E2EE_SECURITY_LIMITATIONS.md` lists CSP validation as not deployed.
- **Likely root cause:** CSP configuration is only recommended in documentation and is not applied by `frontend/vite.config.ts` or a production server configuration in this repository.
- **Recommended fix:** Apply CSP at the actual production edge/server, avoid unsafe inline/eval paths, add report-only rollout, and test it in CI. This is defense in depth, not evidence that an XSS exploit was found.

### BUG-016 — Production JavaScript bundles are excessively large

- **Severity:** **P3 — Low**
- **Feature affected:** Initial load and update performance
- **Steps to reproduce:**
  1. Run `npm run build`.
  2. Review Vite’s chunk-size warning.
- **Expected:** Production bundles are reasonably split, with the heavy crypto/protocol code loaded only where needed.
- **Actual:** Build succeeded but emitted chunks of approximately 1.15 MB and 1.20 MB minified, both above Vite’s 500 KB warning threshold.
- **Evidence:** Build output: `tables` 1,146.18 kB (531.54 kB gzip) and `index` 1,201.09 kB (334.21 kB gzip).
- **Likely root cause:** The Signal Protocol SDK and related protocol modules are bundled into large main chunks without route/feature-level code splitting.
- **Recommended fix:** Lazy-load the crypto/verification path, review SDK packaging, and set a bundle-budget check. The local initial load remained fast, so this is a low-severity optimization.

---

## 8. Security and Privacy Findings

### Confirmed findings

1. **Authentication can be bypassed at the token endpoint (P0).** An unauthenticated caller can request a device token for a known participant UUID. The token’s `credentials` argument is ignored.
2. **Protected metadata is publicly retrievable.** Device lists and envelope pulls returned HTTP 200 without authentication.
3. **The backend does not bind envelope sender identity to a verified token.** A sender-spoofing request was not rejected with 401/403; it reached a separate 500 serialization defect. This report does **not** claim that the spoofed envelope was successfully stored—the database confirms it was not.
4. **Plaintext remains a supported relay path.** The legacy endpoint stored and broadcast the known plaintext marker.
5. **Plaintext can be displayed in an E2EE-labeled transcript.** The chat history endpoint and E2EE event stream share one transcript.
6. **Conversation metadata is globally enumerable and rooms accept open joins.** An unrelated user could list and join a room by UUID.
7. **WebSocket tickets appear in URL query strings and therefore in access logs.** No live ticket value is reproduced here.
8. **No CSP was present** on the tested frontend response.
9. **Token storage did use hashes correctly.** All 35 inspected `device_tokens` rows had 64-character token hashes; no raw token was found in that column.
10. **No raw token/private key was intentionally collected or recorded in the report.** Browser console review found protocol warnings but no message plaintext in ordinary E2EE sends; plaintext existed only because of the explicit legacy-relay test.

### Positive controls observed

- History access for a genuinely non-member participant returned **403**.
- The E2EE WebSocket ticket endpoint rejected an invalid token with **401**.
- An expired/invalid token did not produce a successful E2EE WebSocket ticket.
- The SQLite `device_tokens.token_hash` values were all 64-character hashes.
- No plaintext private identity key or session key was sent by the browser in the inspected normal setup requests.

### Privacy implications

The local-only deployment reduces immediate exposure, but the code is unsafe if the API is bound to a LAN, reverse-proxied, or otherwise exposed. The combination of open room joins, self-issued tokens, and a plaintext relay means that the backend must not currently be treated as enforcing an E2EE trust boundary.

---

## 9. Performance and Reliability Observations

### Performance

- Initial local page load: **296 ms** to the `load` event.
- Desktop and 390-pixel mobile layouts had no measured horizontal overflow.
- Device setup performs substantial crypto work and repeatedly logs that excess generated KEM prekeys are skipped. It completed, but the UI provides no progress detail beyond “Processing…”.
- Production build completed in **763 ms** for 386 transformed modules.
- Build warning: two JavaScript chunks exceed 1.1 MB minified (BUG-016).
- No load/stress test or large-history test was executed.

### Reliability

- **Backend process restart:** The SQLite conversation persisted, but the browser connection did not recover (BUG-007).
- **Browser offline emulation:** The established UI continued to show Connected rather than immediately showing an offline/reconnecting state (E2E-028).
- **Simulated API outage:** The UI surfaced “Failed to fetch” but no retry/recovery guidance (BUG-012).
- **Refresh:** The user returns to the hub and can rejoin manually; active-room selection is not persisted.
- **Repeated submit:** E2EE duplicate behavior was blocked by the earlier session failure. The legacy duplicate-retry behavior passed in the automated backend suite.
- **Database:** The isolated database persisted participants, conversations, devices, prekeys, membership, and legacy messages across restart. It contained **0 E2EE envelopes** after all attempted user sends.

### Browser console

The principal unexpected console error was repeated `deviceId must be a non-negative integer` during session establishment. Expected 401/403/404/422 resource errors also appeared for the negative tests. No uncaught browser exception was observed during normal onboarding.

---

## 10. Existing Automated Test Results

All commands below were actually executed.

### Backend suite

```powershell
python -m pytest tests/ -v
```

**Result:** **PASS — 100 passed in 8.91 s**

Coverage included participant/conversation creation, membership and history authorization, legacy WebSocket delivery/acknowledgement, duplicate retries, malformed/oversized payloads, disconnect cleanup, persistence across restart, models, migrations, camera-entropy unit behavior, and Phase 8 analysis.

### Frontend unit/component suite

```powershell
npm test
```

**Result:** **PASS — 3 files, 7 tests passed in 4.28 s**

### Frontend production build

```powershell
npm run build
```

**Result:** **PASS** — TypeScript build and Vite production bundle completed. Two chunks exceeded the configured warning threshold (BUG-016).

### Frontend lint

```powershell
npm run lint
```

**Result:** Completed with **0 errors and 2 warnings**:

- Unused `request` fixture parameter in the Playwright spec.
- Missing `connectWebSocket` dependency in a `useCryptoSocket` effect.

### Existing Playwright browser E2E suite

```powershell
npx playwright test
```

**Result:** **FAIL — 1 passed, 4 failed**

| Existing test | Result | Observation |
|---|---|---|
| Alice/Bob establish E2EE and exchange messages | FAIL | Timed out waiting for the message; the room showed “No recipient found.” |
| Session persists after browser refresh | FAIL | Timed out waiting for the conversation hub after refresh. |
| Backend stores ciphertext | FAIL | Could not reach the message input because earlier state was lost; test is only a placeholder and does not inspect the backend. |
| Identity verification UI accessible | FAIL | Pending Verification never appeared. |
| Unverified identity warning | PASS | The Unverified badge was displayed. |

Screenshots: [`screenshots/end_user_qa/21-existing-e2e-message-exchange-failure.png`](screenshots/end_user_qa/21-existing-e2e-message-exchange-failure.png) and [`screenshots/end_user_qa/22-existing-e2e-verification-failure.png`](screenshots/end_user_qa/22-existing-e2e-verification-failure.png).

### Interpretation

The high automated pass count does not demonstrate that the main application works. The backend suite exercises the legacy plaintext messaging implementation, while the current UI uses the E2EE path. The only existing browser suite for the main E2EE workflow failed 4 of 5 tests.

---

## 11. Screenshots and Supporting Evidence

### Evidence files

- [`evidence/end_user_qa_scenario_results.json`](evidence/end_user_qa_scenario_results.json) — structured expected/actual results for all 44 executed exploratory scenarios.
- [`evidence/end_user_qa_browser_summary.json`](evidence/end_user_qa_browser_summary.json) — console/network evidence with sensitive values redacted.
- [`evidence/end_user_qa_database_snapshot.json`](evidence/end_user_qa_database_snapshot.json) — isolated database counts and persistence metadata; no raw token or key material.

### Screenshots

| Evidence | File |
|---|---|
| Welcome screen, desktop | [`01-welcome-desktop.png`](screenshots/end_user_qa/01-welcome-desktop.png) |
| Device registration | [`02-device-registration.png`](screenshots/end_user_qa/02-device-registration.png) |
| Created conversation | [`03-conversation-created.png`](screenshots/end_user_qa/03-conversation-created.png) |
| Bob joined | [`04-bob-joined.png`](screenshots/end_user_qa/04-bob-joined.png) |
| Stale roster / “No recipient found” | [`05-stale-roster-send-failure.png`](screenshots/end_user_qa/05-stale-roster-send-failure.png) |
| Delivered-message attempt | [`06-message-delivered.png`](screenshots/end_user_qa/06-message-delivered.png) |
| History after refresh | [`07-history-after-refresh.png`](screenshots/end_user_qa/07-history-after-refresh.png) |
| Malformed UUID error | [`08-malformed-conversation-id.png`](screenshots/end_user_qa/08-malformed-conversation-id.png) |
| Verification failure | [`09-verification-result.png`](screenshots/end_user_qa/09-verification-result.png) |
| Contradictory encryption claims | [`10-encryption-claim-contradiction.png`](screenshots/end_user_qa/10-encryption-claim-contradiction.png) |
| Network recovery attempt | [`11-network-recovery.png`](screenshots/end_user_qa/11-network-recovery.png) |
| Unauthorized conversation list | [`12-conversation-privacy-list.png`](screenshots/end_user_qa/12-conversation-privacy-list.png) |
| Open room join | [`13-open-room-join.png`](screenshots/end_user_qa/13-open-room-join.png) |
| Legacy plaintext path | [`14-legacy-plaintext-path.png`](screenshots/end_user_qa/14-legacy-plaintext-path.png) |
| Invalid token / plaintext under E2EE badge | [`15-expired-token-recovery.png`](screenshots/end_user_qa/15-expired-token-recovery.png) |
| Backend unavailable | [`16-backend-unavailable.png`](screenshots/end_user_qa/16-backend-unavailable.png) |
| Welcome, mobile | [`17-welcome-mobile.png`](screenshots/end_user_qa/17-welcome-mobile.png) |
| Hub, mobile | [`18-hub-mobile.png`](screenshots/end_user_qa/18-hub-mobile.png) |
| Chat, mobile | [`19-chat-mobile.png`](screenshots/end_user_qa/19-chat-mobile.png) |
| Backend restart / reconnect | [`20-backend-restart-reconnect.png`](screenshots/end_user_qa/20-backend-restart-reconnect.png) |
| Existing E2E suite message failure | [`21-existing-e2e-message-exchange-failure.png`](screenshots/end_user_qa/21-existing-e2e-message-exchange-failure.png) |
| Existing E2E suite verification failure | [`22-existing-e2e-verification-failure.png`](screenshots/end_user_qa/22-existing-e2e-verification-failure.png) |

---

## 12. Known Limitations and Untested Areas

The following eight areas were not tested and are not included in the 21 passed / 21 failed / 2 blocked executed totals:

| ID | Not tested area | Why it matters / limitation |
|---|---|---|
| NT-01 | Physical camera capture and entropy extraction through the browser | Backend unit tests exercised simulated/data paths; a physical camera workflow was not part of this messaging-focused run. |
| NT-02 | Firefox, WebKit/Safari, and real mobile devices | Only Chromium at desktop and emulated 390-pixel mobile were exercised. |
| NT-03 | Exact 15-minute token expiration timing | Expiry was safely simulated with an invalid token rather than waiting 15 minutes; the missing renewal behavior was confirmed. |
| NT-04 | More than two participants in one conversation | Recipient selection currently assumes a single “other” participant; multi-party behavior was not safely exercised. |
| NT-05 | Multiple registered devices (IDs 2–5), device removal, and rotation | Only device 1 was exercised. |
| NT-06 | Load, stress, large conversation history, and long-session soak testing | No production-like concurrency or performance profile was available. |
| NT-07 | Independent penetration test, XSS exploit chain, and cryptographic audit | Only safe boundary checks were performed; no destructive exploit or third-party data was used. |
| NT-08 | Production reverse proxy, TLS/WSS, CSP edge deployment, and multi-worker deployment | The app was tested through the local Vite proxy and one backend worker, as documented. |

Additional limitations:

- E2EE message-history restoration was **blocked**, not passed or failed, because no E2EE message could be delivered first.
- Duplicate E2EE submission was **blocked** by the same upstream failure.
- No third-party account or production service was accessed.
- Existing repository data was not deleted or reset.

---

## 13. Prioritized Recommendations

### Priority 0 — establish a real security boundary

1. Enforce bearer-token authentication and token-to-user/device binding on every protected `/api/v1` endpoint.
2. Replace self-service token minting with a real enrollment/account proof.
3. Scope conversation listings and joins to authorized participants/invites.
4. Disable the legacy plaintext relay in E2EE builds; never merge plaintext history into an E2EE transcript.
5. Add route-level negative tests proving unauthenticated and cross-user requests fail.

### Priority 1 — restore the core messaging workflow

1. Normalize the prekey bundle to the SDK’s canonical camelCase contract and add a contract test.
2. Refresh conversation membership when a peer joins and update recipient selection.
3. Fix `declared_device_ids` serialization so envelope submission stores successfully.
4. Obtain a new WebSocket ticket for every reconnect and recover gracefully after server restart.
5. Implement token-expiry tracking, proactive renewal, and a reauthentication fallback.
6. Complete two-sided safety-number generation/comparison after sessions work.
7. Add a reliable main-app E2E test that waits on observable states rather than fixed delays.

### Priority 2 — make failures and trust states understandable

1. Render one runtime-derived encryption mode; remove contradictory static claims.
2. Normalize API/network errors into concise user-facing messages with Retry.
3. Validate UUIDs in the join form.
4. Fix dialog focus management, focus trap, Escape, and focus restoration.
5. Redact secrets from logs and avoid query-string credentials.
6. Apply and verify CSP at the production edge.
7. Add sender-side delivery states and explicit success confirmation.

### Priority 3 — improve performance and maintainability

1. Lazy-load protocol/crypto code and enforce bundle budgets.
2. Resolve the two lint warnings.
3. Reduce redundant prekey generation and noisy console logging.
4. Update README, frontend README, API description, and UI copy from one authoritative capability model.

---

## 14. Overall Software Quality Assessment

### Assessment: **Not Functional**

This assessment is based on the actual current main application, not the isolated Phase-11A PoC described in historical documentation.

**Why:**

- The application’s core purpose is messaging. A normal user can complete onboarding and room setup, but cannot establish an E2EE session, send a message, receive a reply, or generate a safety number.
- The failure is reproducible in both exploratory testing and the repository’s own Playwright suite.
- The database confirms that zero E2EE envelopes were stored during all attempted user sends.
- Recovery after a backend restart fails.
- Security boundaries are not enforced: tokens can be self-issued for arbitrary users, protected data is retrievable without authentication, rooms are globally enumerable/open-join, and plaintext relay remains enabled.

**What is encouraging:**

- The visual design and responsive layout are strong.
- First-time onboarding is understandable and mostly successful.
- Room creation, joining, membership deletion, and basic persistence work.
- Input boundaries and empty-state handling are good.
- Backend/unit automation is broad and passing.
- The project already documents many research-prototype limitations honestly.

**Conclusion:** EntroChat currently demonstrates promising UI and infrastructure, but it does not yet deliver a reliable or secure end-to-end messaging workflow. The P0 authorization issue and the P1 session/relay defects should be addressed before any further claim that the main application provides working E2EE messaging.

### Terminal summary

```text
END-USER QA SUMMARY
Total scenarios: 52
Executed: 44
Passed: 21
Failed: 21
Blocked: 2
Not tested: 8
Bugs P0/P1/P2/P3: 1/8/6/1
Build status: PASS (large-chunk warnings)
Automated tests: Backend 100/100 PASS | Frontend unit 7/7 PASS | Existing browser E2E 1/5 PASS (4 FAIL)
Overall assessment: NOT FUNCTIONAL
```

---

*Report generated through direct UI interaction, Playwright Chromium exploration, existing automated suites, safe API-boundary checks, log/header review, isolated SQLite inspection, and an actual backend stop/restart. No application source code was modified.*
