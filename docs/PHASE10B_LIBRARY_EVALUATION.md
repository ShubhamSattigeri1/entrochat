# Phase 10B — Alternative E2EE Library Evaluation

**Date:** 2026-12-02  
**Status:** Research evaluation only. No implementation started.  
**Scope:** Evaluate browser-compatible E2EE libraries for EntroChat's custom FastAPI/WebSocket relay.

---

## 1. Candidate Overview

| Candidate | Type | Protocol | Language | Browser Support | License |
|-----------|------|----------|----------|-----------------|---------|
| `@open-e2ee/signal-protocol-sdk` | npm package (pure TS) | Signal Protocol (PQXDH + Double Ratchet) | TypeScript | Yes (native) | AGPL-3.0-or-later* |
| `ts-mls` | npm package (pure TS) | MLS (RFC 9420) | TypeScript | Yes (native) | MIT |
| OpenMLS (WASM) | Rust crate → WASM | MLS (RFC 9420) | Rust → WASM | Experimental (wasm-bindgen) | MIT |

*Discrepancy: npm page states AGPL-3.0-or-later; GitHub README states "MIT License or Apache License 2.0, at your option." This requires clarification before adoption.

---

## 2. `@open-e2ee/signal-protocol-sdk` — Detailed Evaluation

### 2.1 Package Identity and Versioning

- **Package:** `@open-e2ee/signal-protocol-sdk`
- **Current version:** 2.0.x (npm shows 2.0.2 published ~8 days before search date 2026-12-02)
- **Repository:** `github.com/open-e2ee/signal-protocol-js`
- **Not affiliated with Signal Messenger** — explicitly stated in README, NOTICE, and npm page
- **Not wire-compatible** with Signal Messenger, libsignal, or any Signal client
- **Semantic versioning** for public APIs and persisted formats

### 2.2 Repository Activity and Maintainers

- **Organization:** `open-e2ee` (independent project)
- **Recent activity:** Version 2.0.2 published recently; StackBlitz examples updated for v2.0.2
- **Engineering tests:** Private; methodology and dated results published
- **Public CI:** Rebuilds package, checks types/dependencies, validates public import surface
- **Security policy:** Private vulnerability reporting via SECURITY.md process

### 2.3 License and Distribution

- **npm page:** AGPL-3.0-or-later
- **GitHub README:** "MIT License or Apache License 2.0, at your option"
- **Commercial license:** Available (per npm page)
- **This discrepancy must be resolved** before any integration decision

### 2.4 Browser and Vite Compatibility

- **Native TypeScript** — no WASM, no native bindings
- **Browser support:** Explicitly supported (StackBlitz browser example, webSqliteStore adapter)
- **Vite compatibility:** Should work (ES modules, TypeScript)
- **CSP requirement:** webSqliteStore needs `'wasm-unsafe-eval'` for SQLCipher WASM
- **Storage adapters:** `inMemoryStore` (dev), `webSqliteStore` (browser), `expoStore` (Expo), `nodeStore` (Node), `bareStore` (bare React Native)

### 2.5 TypeScript Support

- **Full TypeScript** — built-in declarations
- **Exports:** Root + subpath exports (`local/store/*`, `remote/relay/*`, `remote/object-store/*`, `client/*`)
- **Types module:** Stable contracts for addresses, messages, trust policy, errors, configuration

### 2.6 API Maturity and Documentation

- **Documentation site:** docs.open-e2ee.dev (guides, API reference, architecture)
- **Guides:** Getting started, adapter selection, client composition, migration, offline/recovery, relay/prekeys
- **Architecture:** Explicit adapter boundaries (storage, relay, vault, object-store)
- **Recipes:** Messaging, multi-device, attachments, usernames
- **Deviations doc:** Documents differences from Signal specs and libsignal with reasons

### 2.7 Security Audits and Known Vulnerabilities

- **Independent audit:** NONE — "Reviewed continuously by adversarial AI agents; not audited by any independent firm" (README, SECURITY.md, npm page)
- **Security model:** Defines timing, same-process, storage, metadata boundaries
- **Fail-closed behavior:** Protocol policy defines supported modes and fail-closed behavior
- **JavaScript limitations:** "JavaScript engines do not provide a machine-level constant-time contract or guaranteed zeroization"

### 2.8 Cryptographic Protocol

- **Profile:** Versioned profile of published Signal Protocol specifications
- **Key agreement:** PQXDH (post-quantum X3DH) — ML-KEM-768 + X25519 hybrid
- **Ratchet:** Double Ratchet with post-quantum ratcheting
- **Default policy:** `postQuantum: 'required'`, `braid: 'required'` — fails closed if peer doesn't support PQ
- **Multi-device:** SESAME protocol
- **Groups:** Sender keys
- **Identity verification:** Safety numbers (60-digit numeric codes for fingerprint comparison)

### 2.9 Identity and Device Verification

- **Identity keys:** Generated per device, stored in local encrypted store
- **Device registration:** `syncToServer()` publishes prekey bundle to relay
- **Verification:** Safety number generation and comparison (out-of-band)
- **Untrusted identity detection:** `isUntrustedIdentityError` catchable on send
- **Key rotation:** Scheduled (2-day, 14-day) via headless task

### 2.10 Authenticated Key Exchange

- **PQXDH:** Post-quantum extended triple Diffie-Hellman
- **Prekey bundles:** Signed prekeys, one-time prekeys, identity key
- **Session establishment:** Automatic on first message send
- **Relay role:** Distributes prekey bundles, delivers envelopes — never sees private keys

### 2.11 Forward Secrecy

- **Double Ratchet:** Per-message ratchet steps
- **Session state:** Ephemeral keys deleted after use (`zeroOutUint8Array` pattern)
- **Claim:** Past communications remain secure if keys compromised later

### 2.12 Post-Compromise Security

- **Ratchet healing:** Automatic on each message exchange
- **Key rotation:** Explicit rotation schedules
- **Claim:** Future communications secure after compromise
- **PQ by default:** ML-KEM provides quantum resistance for initial key agreement

### 2.13 Replay and Message-Ordering Protections

- **Message counters:** Implicit in ratchet state
- **Duplicate detection:** Session state tracks received message indices
- **Out-of-order:** Double Ratchet handles via skipped message keys (with limits)
- **Envelope deduplication:** Application-level via client message IDs (existing Phase 9)

### 2.14 Key Rotation and Device Removal

- **Rotation:** Headless `rotateKeysHeadless()` for background replenishment
- **Device linking:** `linkHostedSignalProtocolRelayDevice` for multi-device
- **Removal:** Not explicitly documented for custom relay; OpenE2EE Relay handles
- **Sesame:** Multi-device state synchronization

### 2.15 Local State Persistence and Recovery

- **Storage adapter required:** `SignalProtocolLocalStore` contract
- **Web:** `webSqliteStore` (SQLCipher via WASM, encrypted, OPFS/IndexedDB)
- **Key management:** Vault abstraction (react-native-keychain, Web Crypto, etc.)
- **Recovery:** No built-in escrow; application designs offline/transfer behavior
- **Warning:** "Do not upload or synchronize the SQLite file with the relay"

### 2.16 Custom Transport and Relay Support

- **Relay adapter interface:** `SignalProtocolRelayServer` (TypeScript contract)
- **Responsibilities:** Device registration, prekey upload/bundle fetch, envelope delivery/pull, stale-device cleanup
- **In-memory relay:** Provided for development/testing (`inMemoryRelay`)
- **Hosted option:** OpenE2EE Signal Protocol Relay (managed service)
- **Self-hosted:** Application implements `SignalProtocolRelayServer` interface
- **No private keys** cross relay boundary

### 2.17 Protocol Implementation Ownership

- **Entire protocol in SDK:** Key generation, session establishment, encryption, decryption, ratcheting, verification
- **Application provides:** Storage, relay, user authentication, trust policy
- **No custom ratchet/KDF/nonce logic** required from application

---

## 3. `ts-mls` — Detailed Evaluation

### 3.1 Package Identity and Versioning

- **Package:** `ts-mls`
- **Current version:** 1.6.4 (published 2026-08-28), 2.0.0-rc.4 in development
- **Repository:** `github.com/LukaJCB/ts-mls`
- **Author:** LukaJCB (single maintainer apparent)
- **Stars:** 111, Forks: 22, Commits: 643

### 3.2 Repository Activity

- **Active development:** Recent commits, dependabot PRs, feature PRs (app_data_dictionary, ratchetTree extension)
- **CI:** GitHub Actions with badge
- **Coverage:** Status badge present
- **Verification:** "verified" on wecanjustbuildthings.dev catalog

### 3.3 License

- **MIT** — permissive, no copyleft concerns

### 3.4 Browser and Vite Compatibility

- **Pure TypeScript** — no WASM, no native bindings
- **Target:** Browsers, Node.js, serverless
- **Node requirement:** Node.js 20+ for Node environments
- **Dependencies:** `@hpke/core` (required), `@noble/curves` (for some ciphersuites)
- **Bundle size:** Not documented; likely moderate (crypto operations in TS)

### 3.5 TypeScript Support

- **Native TypeScript** — full type definitions
- **Exports:** Modular imports for ciphersuites, credentials, messages, groups

### 3.6 API Maturity and Documentation

- **README:** Comprehensive with working example (Alice/Bob group creation)
- **API level:** Low-level — exposes KeyPackage, Welcome, Commit, Proposal, epoch, ratchetTree
- **No high-level client abstraction** — application manages group state, epochs, message processing
- **Documentation:** README + TypeScript types; no separate docs site

### 3.7 Security Audits

- **Independent audit:** NONE found
- **Security policy:** Repository has SECURITY.md
- **Verification:** Catalog entry says "verified" but unclear what this covers

### 3.8 Cryptographic Protocol

- **Standard:** RFC 9420 (MLS) — full implementation target
- **Ciphersuites:** Multiple, including post-quantum:
  - `MLS_128_DHKEMP256_AES128GCM_SHA256_P256` (classical)
  - `MLS_256_XWING_AES256GCM_SHA512_Ed25519` (X-Wing hybrid: X25519 + ML-KEM)
  - FIPS-203 (ML-KEM), FIPS-204 support claimed
- **HPKE:** Hybrid Public Key Encryption for Welcome messages
- **TreeKEM:** Ratchet tree for group key agreement

### 3.9 Identity and Device Verification

- **Credentials:** `Credential` type (basic, X.509) — application-defined
- **KeyPackage:** Contains identity, capabilities, lifetime, extensions
- **Verification:** Application responsibility — no built-in safety number/fingerprint UI
- **Authentication Service (AS):** RFC 9420 concept; application must validate credential succession

### 3.10 Authenticated Key Exchange

- **MLS handshake:** KeyPackage publication → fetch → Add proposal → Commit → Welcome
- **External commits:** Supported (new member joins via external commit)
- **No prekey server** — KeyPackages distributed by application

### 3.11 Forward Secrecy

- **TreeKEM:** O(log n) key updates
- **Epoch advancement:** Each Commit creates new epoch with fresh secrets
- **Proven in RFC 9420** — academic analyses exist (ETK/TreeKEM proofs)

### 3.12 Post-Compromise Security

- **Self-update commits:** Member refreshes own leaf to heal
- **External operations:** Weaker PCS guarantees per recent research (external commits can violate PCS)
- **Missed commits:** Group stays in epoch; must process in order

### 3.13 Replay and Message-Ordering Protections

- **Epoch-based:** Messages bound to epoch; replay across epochs rejected
- **Generation counters:** Per-sender message counters within epoch
- **Application must enforce:** Limits on skipped generations (DoS prevention)

### 3.14 Key Rotation and Device Removal

- **Update proposals:** Self-initiated key rotation
- **Remove proposals:** Member removal via Commit
- **Welcome messages:** For new members (encrypted to KeyPackage via HPKE)
- **Ratchet tree export:** For joining members

### 3.15 Local State Persistence and Recovery

- **No built-in storage** — application persists `MlsGroup` state (epoch, ratchet tree, secrets)
- **State shape:** `Uint8Array` serializable via `encodeMlsMessage`/`decodeMlsMessage`
- **Recovery:** Application responsibility — export/import group state
- **No vault abstraction** — keys in memory/JS variables

### 3.16 Custom Transport and Relay Support

- **Fully application-controlled:**
  - KeyPackage publication (any transport)
  - Proposal/Commit/Welcome distribution (any transport)
  - Application message delivery (any transport)
- **No relay interface** — just `Uint8Array` payloads
- **Delivery service:** RFC 9420 concept; application implements

### 3.17 Protocol Implementation Ownership

- **Core crypto in library:** HPKE, TreeKEM, key schedule, AEAD
- **Application orchestrates:** Group creation, member addition, commit generation, message encryption, state persistence
- **Significant application logic required** — not a "client SDK"

---

## 4. OpenMLS (WASM) — Detailed Evaluation

### 4.1 Package Identity

- **Crate:** `openmls` (Rust)
- **Version:** 0.8.1 (documented), 0.9.2 (prototype references)
- **Repository:** `github.com/openmls/openmls`
- **Organization:** OpenMLS project (Cryspen, industry/academia partners)

### 4.2 Repository Activity

- **Active:** Regular releases, RFC 9420 tracking
- **Security policy:** Defined (SECURITY.md)
- **Audit:** Independent security assurance assessment (SRL)

### 4.3 License

- **MIT** — permissive

### 4.4 Browser and Vite Compatibility

- **WASM via `wasm-pack`** — targets: `web`, `nodejs`, `bundler`
- **Requires `js` feature** on `openmls` crate + `wasm-bindgen` + `web-sys` + `getrandom` with `js` feature
- **Experimental WASM wrapper:** `/workspace/source/openmls-wasm/` in repo
- **Not a published npm package** — must build custom bindings
- **CSP:** May need `wasm-unsafe-eval` depending on crypto provider
- **Vite:** Compatible with `wasm-pack --target bundler` output

### 4.5 TypeScript Support

- **No official TS bindings** — generates JS glue via `wasm-bindgen`
- **Application writes TS wrappers** around generated JS API
- **Type safety:** Manual — no guaranteed TypeScript definitions

### 4.6 API Maturity and Documentation

- **Book:** book.openmls.tech (user manual, WASM chapter)
- **Docs:** openmls-openmls.mintlify.app
- **API:** `MlsGroup` primary interface, `PublicGroup` for tracking without keys
- **WASM chapter:** Documents `js` feature, randomness, time requirements

### 4.7 Security Audits

- **Independent assessment:** SRL (Security Research Labs) — "OpenMLS independent security audit: results, history, and what comes next" (blog.phnx.im)
- **Result:** "With two small exceptions, OpenMLS is a feature-complete implementation of RFC9420"
- **Assessment type:** Hybrid (code review, static/dynamic testing, fuzzing)
- **Scope:** `openmls` library crate; storage/crypto providers out of scope

### 4.8 Cryptographic Protocol

- **Standard:** RFC 9420 (MLS) — reference implementation
- **Ciphersuites:** Mandatory X25519 suite + others
- **Providers:** Pluggable crypto (`openmls_rust_crypto`), storage, RNG
- **Post-quantum:** Via crypto provider (ML-KEM support in `openmls_rust_crypto`)

### 4.9 Identity and Device Verification

- **Credentials:** `BasicCredential` (Ed25519), X.509
- **Device signing key:** Generated outside library (application responsibility)
- **Verification:** Application-defined (credential succession validation required)

### 4.10 Authenticated Key Exchange

- **MLS handshake:** Full RFC 9420 KeyPackage → Add → Commit → Welcome flow
- **External operations:** Supported (external commits/proposals)

### 4.11 Forward Secrecy

- **TreeKEM:** Proven in RFC 9420; formal analyses exist (ETK model)

### 4.12 Post-Compromise Security

- **Self-updates:** Heal from compromise
- **External operations caveat:** Weaker PCS per academic analysis (2025)

### 4.13 Replay and Message-Ordering

- **Epoch/generation:** Built into MLS message format
- **Missed commits:** Must process sequentially; `InvalidEpoch` if skipped

### 4.14 Key Rotation and Device Removal

- **Full MLS lifecycle:** Update, Add, Remove proposals via Commit
- **Welcome encryption:** HPKE to KeyPackage

### 4.15 Local State Persistence and Recovery

- **Pluggable storage:** `openmls_memory_storage`, SQLite provider, custom
- **WASM storage:** Requires JS-side persistence (IndexedDB, OPFS) — not built-in
- **State export:** Group snapshot (epoch, ratchet tree, secrets)

### 4.16 Custom Transport and Relay Support

- **Fully application-controlled** — same as `ts-mls`
- **Delivery service:** Application implements
- **No relay abstraction** in library

### 4.17 Protocol Implementation Ownership

- **Core in Rust/WASM:** All crypto, TreeKEM, key schedule
- **Application:** Group management, message flow, storage, transport
- **Significant glue code** required for browser integration

---

## 5. Custom Relay Compatibility Analysis

### 5.1 EntroChat Existing Architecture

| Component | Current State |
|-----------|---------------|
| Participant identity | Unauthenticated UUID + display name |
| Conversation | 1:1, membership via SQLite |
| REST endpoints | `/api/participants`, `/api/conversations`, `/api/conversations/{id}/messages` |
| WebSocket | `/api/ws/conversations/{id}?participant_id={id}` — `send_message`/`new_message`/`message_ack` |
| Persistence | SQLite — `messages.content` = plaintext |
| Client storage | localStorage (participant), in-memory (messages) |
| Reconnection | Exponential backoff, pending message queue |

### 5.2 Integration Requirements per Candidate

| Requirement | `@open-e2ee/signal-protocol-sdk` | `ts-mls` | OpenMLS (WASM) |
|-------------|----------------------------------|----------|----------------|
| **Identity mapping** | Map `userId` → EntroChat participant UUID; deviceId per browser | Application defines `Credential`; map to participant | Same as `ts-mls` |
| **Prekey/KeyPackage distribution** | Implement `SignalProtocolRelayServer` on FastAPI | New REST endpoints for KeyPackage publish/fetch | Same as `ts-mls` |
| **Envelope delivery** | WebSocket `send_message` carries opaque envelope | WebSocket carries MLS PrivateMessage/Welcome/Commit | Same as `ts-mls` |
| **History** | REST returns envelopes; client decrypts | REST returns MLS PrivateMessages; client processes | Same as `ts-mls` |
| **Ciphertext persistence** | `Message.content` = envelope (opaque bytes/base64) | `Message.content` = MLS PrivateMessage | Same as `ts-mls` |
| **Client storage** | `webSqliteStore` (SQLCipher WASM) or custom adapter | Application persists group state (IndexedDB/OPFS) | Application persists group snapshot |
| **Reconnection** | SDK handles missed envelopes via relay pull | Application fetches missed commits/messages | Same as `ts-mls` |
| **Backend plaintext exposure** | NONE — relay sees only envelopes + prekey bundles | NONE — relay sees only MLS messages | NONE — relay sees only MLS messages |
| **Backend private keys** | NONE | NONE | NONE |
| **Custom ratchet/KDF** | NOT REQUIRED | NOT REQUIRED (core in lib) | NOT REQUIRED (core in Rust) |

### 5.3 Backend Changes Required

**For `@open-e2ee/signal-protocol-sdk`:**
1. New REST endpoints implementing `SignalProtocolRelayServer`:
   - `POST /api/devices/{userId}/prekeys` — upload prekey bundle
   - `GET /api/devices/{userId}/prekeys` — fetch bundle
   - `POST /api/envelopes` — deliver envelope (WebSocket also)
   - `GET /api/envelopes?since={id}` — pull missed envelopes
   - `DELETE /api/devices/{userId}/stale` — cleanup
2. WebSocket: `send_message` envelope includes `recipientDeviceId`, `senderDeviceId`, ciphertext
3. SQLite: `messages.content` → BLOB/TEXT (envelope), add `sender_device_id`, `recipient_device_id`
4. Membership: Extend to device-level (participant can have multiple devices)

**For `ts-mls` / OpenMLS:**
1. New REST endpoints for MLS delivery service:
   - `POST /api/mls/key-packages` — publish KeyPackage
   - `GET /api/mls/key-packages/{userId}` — fetch KeyPackage
   - `POST /api/mls/messages` — deliver MLS message (PrivateMessage, Welcome, Commit, Proposal)
   - `GET /api/mls/messages?group_id={id}&since_epoch={n}` — pull missed
2. WebSocket: MLS message wire format (PublicMessage/PrivateMessage/Welcome)
3. SQLite: Store MLS messages opaquely; group membership separate from conversation
4. **Major:** MLS is group-oriented; 1:1 requires 2-member group — adds complexity

---

## 6. Source Links and Access Dates

| Source | URL | Accessed |
|--------|-----|----------|
| `@open-e2ee/signal-protocol-sdk` npm | https://npm.im/package/@open-e2ee/signal-protocol-sdk | 2026-12-02 |
| OpenE2EE docs | https://docs.open-e2ee.dev | 2026-12-02 |
| OpenE2EE GitHub | https://github.com/open-e2ee/signal-protocol-js | 2026-12-02 |
| OpenE2EE Security | https://github.com/open-e2ee/signal-protocol-js/blob/main/docs/SECURITY.md | 2026-12-02 |
| `ts-mls` GitHub | https://github.com/LukaJCB/ts-mls | 2026-12-02 |
| `ts-mls` npm | https://www.npmjs.com/package/ts-mls | 2026-12-02 |
| RFC 9420 | https://www.rfc-editor.org/info/rfc9420 | 2026-12-02 |
| OpenMLS book (WASM) | https://book.openmls.tech/user_manual/wasm.html | 2026-12-02 |
| OpenMLS docs | https://openmls-openmls.mintlify.app | 2026-12-02 |
| OpenMLS audit blog | https://blog.phnx.im/openmls-independent-security-audit | 2026-12-02 |
| MLS prototypes (WASM) | https://skald.so/dev/mls-prototypes | 2026-12-02 |
| OpenE2EE blog (2026) | https://open-e2ee.dev/blog/signal-protocol-react-native-expo-2026 | 2026-12-02 |

---

## 7. Summary Assessment

| Criterion | `@open-e2ee/signal-protocol-sdk` | `ts-mls` | OpenMLS (WASM) |
|-----------|----------------------------------|----------|----------------|
| **Browser-native** | ✅ Pure TS | ✅ Pure TS | ⚠️ WASM (experimental) |
| **Vite compatible** | ✅ Yes | ✅ Yes | ✅ With wasm-pack |
| **TypeScript** | ✅ Native | ✅ Native | ⚠️ Manual wrappers |
| **License clarity** | ❌ Discrepancy (AGPL vs MIT/Apache) | ✅ MIT | ✅ MIT |
| **Active maintenance** | ✅ Recent v2.0.2 | ✅ v1.6.4, 2.0 RC | ✅ Regular releases |
| **Protocol scope** | 1:1 + groups (Signal) | Groups (MLS) | Groups (MLS) |
| **1:1 fit** | ✅ Native | ⚠️ 2-member group | ⚠️ 2-member group |
| **Custom relay** | ✅ Defined adapter | ✅ Fully app-controlled | ✅ Fully app-controlled |
| **Storage abstraction** | ✅ Multiple adapters | ❌ None | ⚠️ Pluggable (Rust) |
| **Identity verification** | ✅ Safety numbers | ❌ App responsibility | ❌ App responsibility |
| **Independent audit** | ❌ None (AI agents only) | ❌ None | ✅ SRL assessment |
| **Post-quantum default** | ✅ PQXDH required | ✅ X-Wing ciphersuite | ✅ Via provider |
| **Application burden** | Low (SDK handles protocol) | High (app orchestrates MLS) | High (app + WASM glue) |
| **Maturity for 1:1 chat** | High | Medium (group-focused) | Medium (group-focused) |

---

*End of PHASE10B_LIBRARY_EVALUATION.md*