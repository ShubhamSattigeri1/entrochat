# Phase 11B.1 — Implementation Roadmap

**Date:** 2026-12-03  
**Status:** Design complete. No implementation performed.  
**Prerequisites:** Phase 11A POC verified; Phase 10E assessments accepted.

---

## 1. Milestone Overview

| Milestone | Title | Est. Effort | Dependencies |
|-----------|-------|-------------|--------------|
| **11B.2** | Database Models & Migrations | 1-2 weeks | None |
| **11B.3** | Participant Auth & Device Registration | 2-3 weeks | 11B.2 |
| **11B.4** | Prekey & Identity Management | 2-3 weeks | 11B.3 |
| **11B.5** | Encrypted Envelope Relay | 3-4 weeks | 11B.4 |
| **11B.6** | Frontend SDK Integration | 3-4 weeks | 11B.2, 11B.5 |
| **11B.7** | End-to-End Integration & Security Testing | 2-3 weeks | 11B.5, 11B.6 |

**Total Estimate:** 13-19 weeks for minimal 1:1 prototype

---

## 2. Milestone Details

### 2.1 11B.2 — Database Models and Migrations

#### Scope
- Create SQLAlchemy 2.0 models: `Device`, `PreKey`, `Envelope`, `DeviceToken`
- Extend `Message` model with E2EE fields
- Create Alembic migrations preserving existing data
- Add indexes and constraints
- Verify migration on copy of production database

#### Files Likely to Change
```
src/entrochat/messaging/models.py          # New models + extended Message
src/entrochat/messaging/database.py        # Migration utilities
alembic/versions/xxxx_add_e2ee_tables.py   # Migration script
tests/test_models.py                       # Model tests
tests/test_migrations.py                   # Migration tests
```

#### Dependencies
- None (starts from current schema)

#### Acceptance Criteria
- [ ] All new tables created with correct schema
- [ ] Existing `participants`, `conversations`, `messages` data intact
- [ ] Foreign key constraints enforced
- [ ] Indexes created for query performance
- [ ] Migration reversible (downgrade works)
- [ ] SQLite and PostgreSQL compatible

#### Risks
- **Data loss during migration** — Mitigation: Test on copy; backup before prod
- **FK constraint violations** — Mitigation: Insert default devices for existing participants before adding FK
- **Index performance** — Mitigation: Analyze query plans; add missing indexes

#### Rollback Strategy
- Alembic `downgrade` drops new tables, removes added columns
- Existing data untouched

---

### 2.2 11B.3 — Participant Authentication and Device Registration

#### Scope
- Device token service (issuance, validation, revocation, 15-min TTL)
- REST endpoints: `POST/DELETE/GET /api/v1/devices/{user_id}`
- Device registration flow with participant credential verification
- WebSocket handshake with device token validation
- Update `ConnectionManager` for device-aware rooms
- Max 5 devices per participant enforcement

#### Files Likely to Change
```
src/entrochat/messaging/models.py          # DeviceToken model
src/entrochat/messaging/services.py        # DeviceService, DeviceTokenService
src/entrochat/messaging/routes.py          # Device REST endpoints
src/entrochat/messaging/websocket_routes.py # WS handshake + device token
src/entrochat/messaging/connection_manager.py # Device-aware rooms
src/entrochat/messaging/schemas.py         # Device request/response schemas
src/entrochat/messaging/errors.py          # New error codes
tests/test_device_registration.py
tests/test_device_tokens.py
tests/test_ws_auth.py
```

#### Dependencies
- 11B.2 (models, migrations)

#### Acceptance Criteria
- [ ] Device token issued after credential verification
- [ ] Token expires in 15 minutes; renewable
- [ ] Token revoked on new device registration
- [ ] Device registration accepts/validates deviceId (1-5)
- [ ] Max 5 devices enforced
- [ ] WebSocket rejects invalid/expired tokens
- [ ] Device list returns registrationId, enabled status
- [ ] Soft delete on device removal (enabled=FALSE)

#### Risks
- **Token replay** — Mitigation: Short TTL; hash storage; revocation on re-registration
- **Race condition on device_id allocation** — Mitigation: DB constraint + retry logic
- **WS connection storms** — Mitigation: Exponential backoff in client; connection limits

#### Rollback Strategy
- Disable new endpoints via feature flag
- Revert to legacy participant-only auth

---

### 2.3 11B.4 — Prekey and Identity Management

#### Scope
- Prekey CRUD: upload, fetch bundle, count, inventory, stale KEM cleanup, planned publication
- Identity provisioning: `provisionIdentityKey` with SDK tuple contract
- Identity rotation: `rotateIdentityKey` with CAS (expectedCurrentCommitment)
- Identity retrieval: `getIdentityKey`
- Atomic one-time prekey consumption in single transaction
- Prekey expiration and cleanup jobs

#### Files Likely to Change
```
src/entrochat/messaging/services.py        # PreKeyService, IdentityService
src/entrochat/messaging/routes.py          # Prekey + Identity REST endpoints
src/entrochat/messaging/schemas.py         # Prekey/Identity request/response
src/entrochat/messaging/errors.py          # Prekey/Identity error codes
src/entrochat/messaging/repository.py      # Prekey/Identity queries
tests/test_prekey_lifecycle.py
tests/test_identity_management.py
tests/test_atomic_prekey_consumption.py
```

#### Dependencies
- 11B.3 (device registration, auth)

#### Acceptance Criteria
- [ ] Batch prekey upload validates types, signatures, key IDs
- [ ] Fetch prekey bundle atomically consumes one EC + one KEM one-time key
- [ ] Concurrent fetches never return same one-time key
- [ ] Signed prekey and last-resort prekey included in bundle
- [ ] Inventory returns counts + metadata for planning
- [ ] Stale KEM cleanup removes consumed keys
- [ ] Planned publication accepts client plan callback result
- [ ] Provision identity enforces SDK contract: absent=create, exact=accept, different=reject
- [ ] Identity rotation requires valid CAS commitment
- [ ] All operations return proper error codes

#### Risks
- **Prekey race conditions** — Mitigation: `SELECT FOR UPDATE` in single transaction
- **Prekey exhaustion** — Mitigation: Auto-replenishment at <10; monitoring alert
- **Identity rotation race** — Mitigation: CAS with expected commitment; invalidates all prekeys

#### Rollback Strategy
- Disable prekey/identity endpoints
- Fall back to manual prekey management (not recommended)

---

### 2.4 11B.5 — Encrypted Envelope Relay

#### Scope
- Envelope submission: `POST /api/v1/envelopes` with full validation
- Device-set comparison middleware (`declaredDeviceIds` vs stored)
- STALE_DEVICE validation (`recipientRegistrationId` vs stored)
- Idempotency via `clientMessageId`
- Offline envelope persistence (30-day retention)
- WebSocket envelope push: `send_envelope` → `new_envelope`
- Envelope pull for reconnection sync: `GET /api/v1/envelopes/pull`
- Delivery acknowledgement: `mark_delivered` / `POST /envelopes/{id}/delivered`
- Envelope expiration cleanup job

#### Files Likely to Change
```
src/entrochat/messaging/models.py          # Envelope model
src/entrochat/messaging/services.py        # EnvelopeService
src/entrochat/messaging/routes.py          # Envelope REST endpoints
src/entrochat/messaging/websocket_routes.py # Envelope WS handlers
src/entrochat/messaging/repository.py      # Envelope queries
src/entrochat/messaging/schemas.py         # Envelope schemas
src/entrochat/messaging/errors.py          # Envelope error codes
src/entrochat/messaging/connection_manager.py # Envelope broadcast
tests/test_envelope_submission.py
tests/test_envelope_delivery.py
tests/test_device_set_comparison.py
tests/test_stale_device.py
tests/test_envelope_pull.py
tests/test_offline_delivery.py
```

#### Dependencies
- 11B.4 (prekeys, identity for session establishment)

#### Acceptance Criteria
- [ ] Envelope submission validates: auth, sender match, STALE_DEVICE, device-set, idempotency
- [ ] Valid envelope stored, pushed to recipient device sockets immediately
- [ ] Device-set mismatch returns 409 with declared vs actual
- [ ] STALE_DEVICE returns 410 with expected vs received registrationId
- [ ] Duplicate `clientMessageId` returns existing envelope (duplicate=true)
- [ ] WebSocket `send_envelope` accepted; `new_envelope` broadcast to all recipient devices
- [ ] `mark_delivered` marks envelope acknowledged; stops redelivery
- [ ] Pull endpoint returns missed envelopes since timestamp
- [ ] Offline envelopes delivered on reconnect
- [ ] 30-day expiry cleanup job removes old envelopes
- [ ] Plaintext messages still work (backward compatibility)

#### Risks
- **Envelope ordering** — Mitigation: Server timestamp; client reorders via `created_at`
- **Duplicate delivery** — Mitigation: Idempotency + ack tracking
- **WebSocket backpressure** — Mitigation: Buffer limits; drop on overflow with retry
- **Large envelope DoS** — Mitigation: Size limits; streaming parse

#### Rollback Strategy
- Disable envelope endpoints; fall back to plaintext WebSocket

---

### 2.5 11B.6 — Frontend SDK Integration

#### Scope
- Install `@open-e2ee/signal-protocol-sdk@^15.0.0` + `idb`
- Configure Vite CSP for `wasm-unsafe-eval` (if web-sqlite) or use IndexedDB
- Implement storage adapter: `IndexedDbSignalProtocolStore` (per-user DB) or `webSqliteStore`
- Implement relay adapter: `SignalProtocolRelayServer` against FastAPI endpoints
- Initialize `createSignalProtocolClient` in app bootstrap
- Wire encryption/decryption hooks: `onMessageDecrypted`, `onSendOutcome`, `onIdentityChanged`
- Replace plaintext send with envelope send
- Implement safety number verification UI
- Handle `pendingVerification` state (block send until accept)
- Session restoration on page reload
- IndexedDB persistence (per-user database)

#### Files Likely to Change
```
frontend/package.json                      # SDK + idb dependencies
frontend/vite.config.ts                    # CSP headers
frontend/src/crypto/                       # NEW: crypto integration layer
  ├── storage.ts                           # IndexedDB/web-sqlite adapter
  ├── relay.ts                             # SignalProtocolRelayServer impl
  ├── client.ts                            # createSignalProtocolClient wrapper
  └── hooks.ts                             # onMessageDecrypted, onSendOutcome, etc.
frontend/src/hooks/
  ├── useCryptoSocket.ts                   # NEW: replaces useChatSocket for E2EE
  └── useVerification.ts                   # NEW: safety number UI
frontend/src/components/
  ├── VerificationScreen.tsx               # NEW: safety number display/compare
  ├── ChatScreen.tsx                       # MODIFY: use useCryptoSocket
  └── ConversationHub.tsx                  # MODIFY: E2EE status indicator
frontend/src/api.ts                        # NEW: relay adapter endpoints
frontend/src/types.ts                      # NEW: E2EE types
tests/crypto/                              # NEW: frontend crypto tests
```

#### Dependencies
- 11B.2 (storage adapter needs per-user DB)
- 11B.5 (relay adapter needs envelope endpoints)

#### Acceptance Criteria
- [ ] SDK initializes with per-user IndexedDB store
- [ ] `syncToServer()` registers device, uploads prekeys, provisions identity
- [ ] `send()` encrypts message, submits envelope via relay adapter
- [ ] `onMessageDecrypted` receives plaintext, updates UI
- [ ] `onSendOutcome` tracks delivery status
- [ ] `onIdentityChanged` triggers verification UI
- [ ] Safety number displayed as 60-digit numeric + emoji fingerprint
- [ ] `confirmSafetyNumber` completes verification
- [ ] `pendingVerification` blocks send until explicit acceptance
- [ ] Page reload restores session from IndexedDB (no re-registration)
- [ ] Plaintext chat still accessible (non-E2EE conversations)

#### Risks
- **CSP `wasm-unsafe-eval`** — Mitigation: Use IndexedDB store (no WASM) for MVP
- **Bundle size** — Mitigation: Dynamic import SDK; code splitting
- **IndexedDB quota** — Mitigation: Monitor; request persistent storage
- **Cross-tab sync** — Mitigation: Web Locks for storage coordination

#### Rollback Strategy
- Feature flag to disable E2EE; fall back to plaintext `useChatSocket`

---

### 2.6 11B.7 — End-to-End Integration and Security Testing

#### Scope
- Alice/Bob E2E test through full stack
- Reconnection and pending message tests
- Multi-device isolation tests
- Device linking/removal tests
- Identity rotation and verification tests
- Load and concurrency tests
- Security test matrix execution (SEC-01 through SEC-28)
- Performance benchmarking

#### Files Likely to Change
```
tests/integration/
  ├── test_alice_bob_e2e.py
  ├── test_reconnection.py
  ├── test_multi_device.py
  ├── test_identity_rotation.py
  ├── test_load.py
tests/security/
  ├── test_sec_matrix.py                  # SEC-01 through SEC-28
frontend/tests/
  ├── crypto/
  │   ├── test_storage.ts
  │   ├── test_relay_adapter.ts
  │   ├── test_verification.ts
docs/PHASE11B_INTEGRATION_REPORT.md       # Final integration report
```

#### Dependencies
- 11B.5, 11B.6 complete

#### Acceptance Criteria
- [ ] Alice encrypts → relay → Bob decrypts; safety numbers match
- [ ] Bob encrypts → relay → Alice decrypts; bidirectional works
- [ ] Reconnection after 1hr offline: missed messages delivered
- [ ] Multi-device: Alice device 1 & 2 both receive messages
- [ ] Device removal: removed device stops receiving
- [ ] Identity rotation: Alice rotates, Bob re-verifies, messages continue
- [ ] All SEC tests pass
- [ ] Load test: 100 concurrent conversations, 10 msg/sec each
- [ ] No plaintext in relay logs or database
- [ ] No private keys in any backend storage

#### Risks
- **Flaky E2E tests** — Mitigation: Polling-based waits; deterministic test data
- **Browser storage quota in CI** — Mitigation: Mock storage for unit tests; real for E2E
- **WebSocket race conditions** — Mitigation: Deterministic ordering in tests

---

## 3. Cross-Milestone Dependencies

```
11B.2 (DB) 
    ↓
11B.3 (Auth/Devices) ←──┐
    ↓                   │
11B.4 (Prekeys/Identity)  │
    ↓                   │
11B.5 (Envelope Relay) ───┤
    ↓                   │
11B.6 (Frontend SDK) ────┘ (needs 11B.2 storage + 11B.5 relay)
    ↓
11B.7 (Integration Test)
```

---

## 4. Effort Summary

| Milestone | Backend | Frontend | Testing | Total |
|-----------|---------|----------|---------|-------|
| 11B.2 | 1 wk | 0 | 0.5 wk | 1.5 wk |
| 11B.3 | 2 wk | 0 | 1 wk | 3 wk |
| 11B.4 | 2 wk | 0 | 1 wk | 3 wk |
| 11B.5 | 3 wk | 0 | 1 wk | 4 wk |
| 11B.6 | 0.5 wk | 3 wk | 0.5 wk | 4 wk |
| 11B.7 | 1 wk | 0.5 wk | 2 wk | 3.5 wk |
| **Total** | **9.5 wk** | **3.5 wk** | **6 wk** | **19 wk** |

---

## 5. Recommended Implementation Order

1. **Start with 11B.2** — Foundation for everything; low risk
2. **Parallel 11B.3 + 11B.4** — Auth/devices and prekeys/identity are independent after models exist
3. **11B.5** — Core relay logic; depends on 11B.3 + 11B.4
4. **11B.6** — Frontend integration; can start storage adapter early (after 11B.2), relay adapter after 11B.5
5. **11B.7** — Final validation; requires all previous milestones

---

## 6. Go/No-Go Gates

| Gate | Criteria |
|------|----------|
| **Post-11B.2** | Migration runs cleanly on copy of prod DB; all indexes created; downgrade works |
| **Post-11B.3** | Device registration + token auth working; WS handshake validates tokens |
| **Post-11B.4** | Prekey bundle fetch consumes atomically; identity provisioning enforces tuple contract |
| **Post-11B.5** | Envelope send → relay → WS push → pull → ack working; device-set + STALE_DEVICE validated |
| **Post-11B.6** | Alice/Bob can exchange encrypted messages in browser; safety numbers match |
| **Post-11B.7** | All SEC tests pass; load test meets thresholds; no plaintext/keys in backend |

---

## 7. Open Technical Questions

| # | Question | Decision Needed By |
|---|----------|-------------------|
| 1 | IndexedDB vs WebSQLite for browser storage? | 11B.6 start |
| 2 | JWT vs opaque tokens for device auth? | 11B.3 start |
| 3 | Single conversation per WS or multiplex? | 11B.5 start |
| 4 | Envelope pull pagination strategy? | 11B.5 start |
| 5 | Safety number QR code generation in frontend? | 11B.6 start |
| 6 | Prekey replenishment trigger (client vs server)? | 11B.4 start |
| 7 | Conversation-to-device mapping (1:1 only for now)? | 11B.5 start |

---

*End of PHASE11B1_IMPLEMENTATION_ROADMAP.md*