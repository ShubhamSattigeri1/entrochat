# Phase 10 Implementation Plan

Status: proposed sequence. No implementation starts until the protocol/library decision gate is satisfied. Preserve Phase 7/8 functionality and all existing Phase 9 behavior/tests through additive changes or deliberate migration tests.

## Phase 0 — Baseline and feasibility decision

- Pin the Phase 9 test/build/lint baseline and retain it as regression coverage.
- Prototype only a disposable browser integration spike for `@matrix-org/matrix-sdk-crypto-wasm`; verify bundling, secure context, browser storage APIs, key creation, two-client session setup, encryption/decryption, and exact dependencies/license/support policy.
- Map Matrix crypto state-machine calls to the current FastAPI relay. Document required key/query/room events and whether a safe adapter can support them without implementing protocol rules itself.
- Record evidence for identity verification, authenticated key exchange, replay/reorder handling, rotation, FS, PCS, state rollback, and recovery for the exact binding/version.
- **Acceptance:** design review names one supported protocol profile and maintained library; license/runtime compatibility is accepted; all required properties and known gaps are documented; backend never receives private material. If unmet, stop and revise architecture before product implementation.

## Phase 1 — Identity and public-key directory design

- Separate cryptographic device identity from prototype participant UUID and display name.
- Decide how clients retrieve public device keys/prekeys and how tampering is detected. Add a fingerprint verification/key-change UX plan.
- Explicitly scope to one device per participant and manual out-of-band verification unless a stronger identity system is designed.
- Preserve backend membership checks; document current lack of authentication and abuse risks.
- **Acceptance:** two independent clients can compare stable fingerprints; mismatch/change blocks or warns according to the reviewed UX; server-side substitution test is specified; no private key appears in any API schema or storage.

## Phase 2 — Opaque message API and storage migration

- Define a strict versioned ciphertext envelope from the selected library's serialized messages. Set envelope limits and reject unsupported versions.
- Add a new opaque persistence representation and explicit migration policy for existing plaintext rows. Do not relabel legacy records encrypted.
- Keep idempotency by `(conversation, sender/device, client_message_id)` and reject same ID with a different envelope digest.
- Update history, acknowledgements, broadcast, repository, schemas, and docs to carry opaque ciphertext. Retain membership checks and leave behavior.
- **Acceptance:** backend unit/integration tests persist and relay an opaque test envelope byte-for-byte; database, REST history, WebSocket events, and server logs contain no unique plaintext marker; unauthenticated/non-member access remains rejected; legacy handling is explicit.

## Phase 3 — Client crypto adapter and key lifecycle

- Add a narrow TypeScript `CryptoAdapter` over the chosen high-level library. Keep protocol state and secret key handling inside the adapter.
- Use library/platform OS CSPRNG only. Never use Phase 7/8 camera samples or conditioner outputs.
- Implement device initialization, public bundle publication/retrieval if required, state persistence, clear/logout and restore behavior, and visible verification/key-change status.
- **Acceptance:** private key material is absent from all HTTP/WebSocket payloads, FastAPI models, SQLite, browser network logs, and application logs; independent clients get distinct device identities; restart behavior is documented and tested.

## Phase 4 — One-to-one encrypt/decrypt end-to-end

- Encrypt on sender before WebSocket send; backend sees only ciphertext; recipient decrypts and authenticates before rendering.
- Decrypt history client-side; handle unknown keys, authentication failure, unsupported versions, duplicate and out-of-order messages without rendering unauthenticated text.
- Preserve retries and acknowledgements without reusing unsafe protocol state or silently duplicating plaintext.
- **Acceptance:** Alice sends a unique marker to Bob, the backend/SQLite/WebSocket/history show no marker, Bob renders the exact plaintext, tampered/replayed/unknown-key messages fail closed, and persisted ciphertext decrypts after the supported client restart path.

## Phase 5 — Security and regression verification

- Add tests for forged sender/device, key substitution, fingerprint mismatch/change, ciphertext tampering, replay, reorder, duplicate ID with altered envelope, non-member relay/history attempts, membership leave, restart, oversized envelopes, and old plaintext database behavior.
- Review all server logs/errors/metrics and frontend telemetry for accidental plaintext or secret leakage.
- Re-run the original 88 backend tests, 7 frontend tests, production build, and lint unchanged in addition to new security tests. Keep Phase 7/8 suites and artifacts untouched.
- **Acceptance:** prior baseline passes; new negative cases fail closed; no decryptable secret enters backend persistence; protocol property matrix reviewed against selected version; documentation accurately describes each supported guarantee and gap.

## Phase 6 — Claim and prototype boundary

- Update product and API wording only after real client-side encryption/decryption has passed Phase 4/5.
- Continue labeling the system research-only; document endpoint, browser, identity, metadata, availability, backup, and recovery limitations.
- **Acceptance:** reviewers can observe client encryption, server-only ciphertext, client decryption, identity verification state, and security limitations. Until then, all UI/docs state that E2EE is not implemented.

## Unresolved decisions before implementation

1. Can Matrix crypto WASM be safely integrated with EntroChat's non-Matrix FastAPI relay without reimplementing protocol-level state logic?
2. Which exact Matrix protocol mode/version is appropriate for one-to-one chats, and what FS/PCS guarantees apply to it?
3. What human identity is authenticated by current UUID-only participants? Is manual fingerprint comparison sufficient for this research prototype?
4. What browser storage and backup/loss behavior is acceptable, and how is state rollback handled?
5. How are existing plaintext rows migrated or kept visibly separate from encrypted history?
6. What licensing and distribution obligations apply to the chosen WASM package and transitive dependencies?
