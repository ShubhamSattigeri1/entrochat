# Phase 10B — Protocol and Library Comparison

**Date:** 2026-12-02  
**Status:** Research comparison. No implementation decision.

---

## 1. Protocol Comparison Matrix

| Dimension | Signal Protocol (PQXDH + Double Ratchet) | MLS (RFC 9420) |
|-----------|------------------------------------------|----------------|
| **Standardization** | Published specs (Signal.org); no IETF RFC | IETF RFC 9420 (Standards Track, July 2023) |
| **Primary use case** | Asynchronous 1:1 + groups (sender keys) | Asynchronous groups (2–large N) |
| **1:1 optimization** | Native (core design) | Works via 2-member group (overhead) |
| **Key agreement** | PQXDH (X3DH + ML-KEM hybrid) | TreeKEM (continuous group key agreement) |
| **Ratchet** | Double Ratchet (per-message) | TreeKEM + key schedule (per-epoch) |
| **Forward secrecy** | Per-message ratchet step | Per-epoch (Commit) + per-message AEAD |
| **Post-compromise security** | Automatic heal on next message | Self-update Commit (heals in O(log n)) |
| **Identity verification** | Safety numbers (60-digit) | Application-defined (credential succession) |
| **Multi-device** | SESAME protocol | Per-device = separate group member |
| **Group messaging** | Sender keys (separate protocol) | Native (core protocol) |
| **Post-quantum** | ML-KEM-768 default (PQXDH) | ML-KEM via ciphersuites (X-Wing hybrid) |
| **Wire format** | Custom (Signal envelope) | TLS presentation language (RFC 8446) |
| **Delivery service** | Prekey server + envelope relay | MLS Delivery Service (abstract) |
| **Metadata exposure** | Prekey bundles, envelope routing | Group membership, epoch, KeyPackages |
| **Academic analysis** | Extensive (X3DH, Double Ratchet proofs) | ETK/TreeKEM proofs; external ops caveat |

---

## 2. Library Implementation Comparison

| Aspect | `@open-e2ee/signal-protocol-sdk` | `ts-mls` | OpenMLS (WASM) |
|--------|----------------------------------|----------|----------------|
| **Implementation language** | TypeScript (pure) | TypeScript (pure) | Rust → WASM |
| **Protocol version** | OpenE2EE versioned profile | RFC 9420 (target full) | RFC 9420 (reference) |
| **Ciphersuites** | Fixed (PQXDH + Double Ratchet) | Multiple (classical + PQ) | Multiple (pluggable provider) |
| **API abstraction level** | High (client SDK) | Low (protocol primitives) | Medium (MlsGroup API) |
| **Storage** | Adapter pattern (multiple) | None (app responsibility) | Pluggable (Rust traits) |
| **Relay/Delivery** | Adapter interface (SignalProtocolRelayServer) | None (app transports bytes) | None (app transports bytes) |
| **Key management** | SDK-owned (identity, prekeys, sessions) | App-owned (KeyPackage, private keys) | App-owned (credential, key packages) |
| **Verification UX** | Safety number generation/compare | None | None |
| **Error handling** | Typed errors (UntrustedIdentity, etc.) | Result types / exceptions | Rust Result / panic on logic error |
| **Testing** | Private engineering tests; public methodology | Not documented | Fuzzing, interop testing |
| **Dependencies** | `@hpke/core`, `@noble/curves`, `idb`, `sql.js` (via adapters) | `@hpke/core`, `@noble/curves` (optional) | `openmls_rust_crypto`, `wasm-bindgen`, `getrandom`, `web-sys` |
| **Bundle size (est.)** | ~200-400 KB (with adapters) | ~150-300 KB | ~500 KB-1 MB (WASM) |
| **Build complexity** | Standard npm | Standard npm | Requires Rust toolchain + wasm-pack |

---

## 3. Security Property Comparison (Verified vs Documented)

| Property | `@open-e2ee/signal-protocol-sdk` | `ts-mls` | OpenMLS |
|----------|----------------------------------|----------|---------|
| **Authenticated key exchange** | DOCUMENTED BUT UNVERIFIED (PQXDH profile) | DOCUMENTED BUT UNVERIFIED (RFC 9420) | VERIFIED (SRL audit + RFC proofs) |
| **Identity verification** | DOCUMENTED BUT UNVERIFIED (safety numbers) | UNSUPPORTED (app responsibility) | UNSUPPORTED (app responsibility) |
| **Authenticated encryption** | DOCUMENTED BUT UNVERIFIED (AEAD per msg) | DOCUMENTED BUT UNVERIFIED (RFC 9420 AEAD) | VERIFIED (audit covers crypto) |
| **Forward secrecy** | DOCUMENTED BUT UNVERIFIED (Double Ratchet) | DOCUMENTED BUT UNVERIFIED (TreeKEM) | VERIFIED (audit + formal proofs) |
| **Post-compromise security** | DOCUMENTED BUT UNVERIFIED (ratchet heal) | DOCUMENTED BUT UNVERIFIED (self-update) | VERIFIED* (audit; external ops caveat) |
| **Replay protection** | DOCUMENTED BUT UNVERIFIED (counters) | DOCUMENTED BUT UNVERIFIED (epoch/gen) | VERIFIED (audit) |
| **Key rotation** | DOCUMENTED BUT UNVERIFIED (scheduled) | DOCUMENTED BUT UNVERIFIED (update proposal) | VERIFIED (audit) |
| **Custom relay support** | VERIFIED (adapter interface + in-memory impl) | VERIFIED (app controls transport) | VERIFIED (app controls transport) |
| **Independent security audit** | UNSUPPORTED (AI agents only) | UNSUPPORTED | VERIFIED (SRL assessment) |
| **License suitability** | UNKNOWN (AGPL/MIT discrepancy) | VERIFIED (MIT) | VERIFIED (MIT) |

*OpenMLS PCS caveat: Recent academic work (ETK model, 2025) shows external commits/proposals weaken PCS guarantees in RFC 9420. OpenMLS implements the spec faithfully; the limitation is in the protocol, not the implementation.

---

## 4. Integration Effort Estimation

### 4.1 `@open-e2ee/signal-protocol-sdk`

| Task | Effort | Notes |
|------|--------|-------|
| Install + TypeScript setup | Low | `npm install`, types included |
| Storage adapter (browser) | Medium | `webSqliteStore` needs CSP, OPFS/IndexedDB |
| Relay adapter (FastAPI) | Medium | Implement `SignalProtocolRelayServer` interface |
| WebSocket envelope format | Low | Opaque bytes in existing `send_message` |
| SQLite schema migration | Medium | Add device IDs, envelope blob, migrate plaintext |
| Identity mapping | Low | participant UUID → userId; deviceId per browser |
| Verification UI | Medium | Safety number display/comparison |
| Multi-device (later) | Medium | SESAME via SDK hooks |
| Testing | Medium | Unit + integration (Alice/Bob E2E) |

**Total: ~4-6 weeks for minimal 1:1 prototype**

### 4.2 `ts-mls`

| Task | Effort | Notes |
|------|--------|-------|
| Install + TypeScript setup | Low | `npm install ts-mls @hpke/core @noble/curves` |
| KeyPackage generation/storage | High | App manages credentials, KeyPackages, private keys |
| Group creation (2-member) | Medium | `createGroup` → `add` → `Welcome` distribution |
| Commit/Welcome/Proposal transport | High | New REST endpoints + WebSocket message types |
| Epoch/state persistence | High | Serialize `MlsGroup` state to IndexedDB/OPFS |
| Message encryption/decryption | Medium | `createApplicationMessage` / `processPrivateMessage` |
| Missed message handling | High | Fetch missed commits, process in order |
| Verification UI | High | Build from scratch (credential succession) |
| SQLite schema | High | MLS messages + group state + membership |

**Total: ~8-12 weeks for minimal 1:1 prototype**

### 4.3 OpenMLS (WASM)

| Task | Effort | Notes |
|------|--------|-------|
| Rust toolchain + wasm-pack setup | High | CI/CD, Vite integration, `wasm-bindgen` config |
| Custom WASM bindings | High | `openmls-wasm` experimental; extend for needed API |
| TypeScript wrappers | High | Manual `wasm-bindgen` output wrapping |
| Storage (IndexedDB/OPFS) | High | JS-side persistence for WASM state |
| Group management | High | Same as `ts-mls` + WASM interop |
| Relay transport | High | Same as `ts-mls` |
| Verification UI | High | Same as `ts-mls` |
| Audit trail | Medium | SRL audit covers Rust crate; WASM bindings un-audited |

**Total: ~12-16 weeks for minimal 1:1 prototype**

---

## 5. Risk Assessment

| Risk | `@open-e2ee/signal-protocol-sdk` | `ts-mls` | OpenMLS (WASM) |
|------|----------------------------------|----------|----------------|
| **License ambiguity** | HIGH (AGPL vs MIT/Apache conflict) | LOW (MIT) | LOW (MIT) |
| **No independent audit** | HIGH | HIGH | LOW (SRL audit exists) |
| **Protocol-application mismatch** | LOW (1:1 native) | MEDIUM (group-oriented) | MEDIUM (group-oriented) |
| **Maintenance sustainability** | MEDIUM (single org, active) | MEDIUM (single maintainer) | HIGH (org + industry backing) |
| **WASM complexity** | NONE | NONE | HIGH (build, debug, interop) |
| **Application burden** | LOW | HIGH | HIGH |
| **Future 1:1 → group migration** | MEDIUM (sender keys separate) | LOW (native groups) | LOW (native groups) |
| **Post-quantum readiness** | HIGH (default PQXDH) | HIGH (X-Wing ciphersuite) | HIGH (provider-dependent) |
| **Browser crypto limitations** | ACKNOWLEDGED (no constant-time) | ACKNOWLEDGED | ACKNOWLEDGED (via WASM) |

---

## 6. Recommendation Rationale

### Strongest Candidate: `@open-e2ee/signal-protocol-sdk`

**Why:**
1. **1:1 native fit** — Signal Protocol designed for asynchronous 1:1; MLS adds group overhead for 2-party case
2. **SDK vs library** — Handles protocol orchestration (session establishment, ratcheting, key rotation); `ts-mls`/`OpenMLS` require application to orchestrate MLS state machine
3. **Browser-first** — Pure TypeScript, native Vite/React support, no WASM toolchain
4. **Storage/relay adapters** — Explicit contracts with working implementations (in-memory, SQLite, Expo)
5. **Verification UX** — Safety numbers built-in; MLS requires custom credential verification
6. **Active maintenance** — Recent v2.0.x releases, documented migration path
7. **Custom relay proven** — `inMemoryRelay` demonstrates pattern; `SignalProtocolRelayServer` interface defined

**Critical blockers to resolve:**
1. **License discrepancy** — Must confirm actual license (AGPL-3.0 vs MIT/Apache-2.0) with maintainers
2. **No independent audit** — Acceptable for research prototype; would need audit before production
3. **Browser threat model** — JavaScript limitations (no constant-time, no guaranteed zeroization) documented

### Conditional on License Resolution

If license clarifies to MIT/Apache-2.0 (per GitHub README), this candidate is **CONDITIONAL GO**.

If license is AGPL-3.0-or-later (per npm), this creates copyleft obligations for EntroChat — **NO-GO** unless commercial license obtained or EntroChat accepts AGPL.

---

## 7. Next Steps

1. **Contact OpenE2EE maintainers** to resolve license discrepancy (GitHub issue or email)
2. **Prototype minimal integration** using `inMemoryStore` + `inMemoryRelay` to verify API fit
3. **Implement `SignalProtocolRelayServer`** on FastAPI (prekey endpoints + envelope delivery)
4. **Migrate SQLite schema** for envelope storage + device IDs
5. **Build verification UI** (safety number display/comparison)
6. **Run Alice/Bob E2E test** through custom relay

**Do not proceed with `ts-mls` or OpenMLS** for initial 1:1 prototype — higher effort, group-oriented, no verification UX, no storage abstraction.

---

*End of PHASE10B_PROTOCOL_COMPARISON.md*