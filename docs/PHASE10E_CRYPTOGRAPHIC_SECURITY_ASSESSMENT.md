# Phase 10E — Cryptographic SDK Technical Security Assessment

**Date:** 2026-12-02  
**Subject:** `@open-e2ee/signal-protocol-sdk@15.0.0`  
**Status:** Assessment complete. No integration performed.

---

## 1. Executive Summary

The `@open-e2ee/signal-protocol-sdk@15.0.0` is a pure TypeScript implementation of a Signal-inspired protocol profile ("IndependentProfileV1") with mandatory post-quantum cryptography (PQXDH with ML-KEM-1024, SPQR with ML-KEM-768 Braid). It is **not wire-compatible** with Signal Messenger or libsignal.

**Overall assessment:** The implementation is technically sophisticated and transparent about its deviations from the Signal specifications. It uses well-audited noble crypto primitives. However, it lacks independent security audit, has known protocol deviations that weaken certain guarantees, and has JavaScript-specific limitations (no constant-time execution, no guaranteed memory erasure). Suitable for a **controlled research prototype** with explicit limitations documented.

**Decision:** **CONDITIONAL GO** — Suitable for a controlled research implementation prototype, provided all documented limitations are explicitly accepted and communicated.

---

## 2. Cryptographic Implementation Assessment

### 2.1 X3DH/PQXDH Implementation

| Aspect | Finding | Evidence |
|--------|---------|----------|
| **DH computation order** | VERIFIED IN SOURCE | `dist/internal/protocol/pqxdh/pqxdh.d.ts` — matches X3DH §3.3 order (DH1-DH4) |
| **0xFF×32 prefix** | VERIFIED IN SOURCE | `pqxdh.d.ts` line 267-271 — faithful to X3DH §2.2 |
| **Zero-salt HKDF** | VERIFIED IN SOURCE | Single-step derivation over full concatenation with KEM secret appended |
| **ML-KEM-1024 (FIPS 203)** | DOCUMENTED BUT NOT INDEPENDENTLY VERIFIED | Uses `@noble/post-quantum` (MIT licensed, audited by Cure53/Trail of Bits); tag `0x0A` |
| **PQXDH required (no classical fallback)** | VERIFIED IN SOURCE | `SECURITY.md` line 63-65: "No classical key agreement exists"; fails with `PQXDH_REQUIRED` |
| **Prekey signature binding** | EXTENSION (stronger) | Ed25519 over domain-separated context: commitment || alg-tag || key-ID || pubkey (DEVIATIONS §1.2) |
| **Associated Data (AD) binding** | DEVIATION (stronger) | HMAC-SHA256 over both composite identity commitments (DEVIATIONS §2.2) |
| **One-time prekey deletion timing** | PARTIALLY IMPLEMENTED | Deferred until message decrypts; widens replay window (DEVIATIONS §2.3) |

**Key source files:** `dist/internal/protocol/pqxdh/pqxdh.d.ts`, `dist/internal/crypto/pq/kyber.d.ts`

### 2.2 Double Ratchet Implementation

| Aspect | Finding | Evidence |
|--------|---------|----------|
| **Chain-key seeds (0x01/0x02)** | VERIFIED IN SOURCE | `ratchet.d.ts` lines 14-16; HKDF labels match libsignal |
| **WhisperMessageKeys expansion (80-byte split 32/32/16)** | VERIFIED IN SOURCE | `ratchet.d.ts` lines 215-243; matches Double Ratchet spec |
| **DH ratchet step ordering** | VERIFIED IN SOURCE | `performDHRatchetStep` — root key updated twice per step |
| **MAX_RECEIVER_CHAINS = 5** | VERIFIED IN SOURCE | `ratchet.d.ts` line 145; matches libsignal |
| **AES-256-CBC with PKCS#7** | VERIFIED IN SOURCE | `ratchet.d.ts` line 25; version byte `0x44` |
| **8-byte MAC truncation** | VERIFIED IN SOURCE | `EncryptResult` interface includes 8-byte MAC |
| **Skipped-key retention (7-day expiry)** | DEVIATION (stronger) | `MAX_MESSAGE_KEYS=2000` per chain + 7-day TTL (DEVIATIONS §3.3) |
| **Processed chains for replay detection** | EXTENSION | `processedChains` map tracks retired DHr keys (DEVIATIONS §3.3) |

**Key source files:** `dist/internal/protocol/double-ratchet/ratchet.d.ts`, `dist/internal/crypto/kdf/hkdf.d.ts`

### 2.3 ML-KEM Braid (SPQR) Implementation

| Aspect | Finding | Evidence |
|--------|---------|----------|
| **ML-KEM-768 (NIST Level 3)** | DOCUMENTED BUT NOT INDEPENDENTLY VERIFIED | `spqr.d.ts` lines 13-24; uses `@noble/post-quantum` |
| **Braid mode default (hek = SHA3-256(ek_seed || ek_vector))** | DEVIATION FROM libsignal | Spec seed-first vs libsignal vector-first (DEVIATIONS §4.1) |
| **KDF labels byte-identical to spec** | VERIFIED IN SOURCE | Double-space pinned: `"Signal PQ Ratchet V1 Chain  Start"` |
| **Reed-Solomon erasure layer** | FAITHFUL PORT | GF(2^16), 16 polynomials, degree bound 35 |
| **Direct mode (stock ML-KEM-768)** | EXTENSION | Opt-in `braid: 'disabled'` uses standard ML-KEM-768 |
| **HKDF info strings** | VERIFIED IN SOURCE | Pinned to spec; customizable via config |
| **No FIPS 203 claim for Braid mode** | ACKNOWLEDGED | `SECURITY.md` lines 77-79: modified encapsulation key commitment |

**Key source files:** `dist/internal/protocol/spqr/spqr.d.ts`, `dist/internal/protocol/spqr/ml-kem-braid/`

### 2.4 Authentication and Key Confirmation

| Aspect | Finding | Evidence |
|--------|---------|----------|
| **Identity keys (composite X25519 + Ed25519)** | DEVIATION | 67-byte tuple replaces single Curve25519 key (DEVIATIONS §1.1) |
| **Prekey signatures (Ed25519, domain-separated)** | EXTENSION (stronger) | Covers commitment, alg-tag, key-ID, pubkey (DEVIATIONS §1.2) |
| **Safety numbers** | NOT COMPATIBLE WITH SIGNAL | Computed over composite commitment; QR version 4 (DEVIATIONS §1.3) |
| **Registration IDs** | FAITHFUL | Range [1, 16383], 14-bit wire format (DEVIATIONS §1.4) |
| **Key transparency** | EXTENSION | ECVRF-ED25519-SHA512-TAI; contact key mismatch recheck (DEVIATIONS §10) |

### 2.5 Message Encryption and Authenticated Decryption

| Aspect | Finding | Evidence |
|--------|---------|----------|
| **Message framing** | FAITHFUL TO libsignal | `[version] || protobuf || [8-byte HMAC]` (DEVIATIONS §3.1) |
| **Protobuf fields 1-8** | FAITHFUL | Matches `wire.proto` exactly |
| **Added fields (100+)** | EXTENSION | `recipientIdentityType`, `kemOneTimePreKeyId`, `kemOneTimeCiphertext` |
| **Address binding** | DEVIATION | Varint UTF-8 user ID + 4-byte device ID vs Signal's 17-byte ServiceId |
| **ISO 7816-4 padding (160-byte buckets)** | EXTENSION | Length hiding by default (DEVIATIONS §3.5) |
| **Triple Ratchet hybrid KDF** | FAITHFUL | PQ secret as HKDF salt at message-key expansion (DEVIATIONS §4.3) |

### 2.6 Nonce and Key Management

| Aspect | Finding | Evidence |
|--------|---------|----------|
| **Ephemeral key reuse (Alice)** | DEVIATION (weaker) | Alice reuses PQXDH ephemeral as first ratchet key (DEVIATIONS §2.4) |
| **Bob initializes without sending chain** | DEVIATION | First 32-64 bytes of 96-byte derivation unused (DEVIATIONS §2.4) |
| **Key zeroization** | BEST-EFFORT ONLY | `secureZeroBytes()` on mutable typed arrays; JS cannot guarantee erasure (SECURITY.md §127-146) |
| **Session record serialization** | JSON (not protobuf) | Includes KEM ciphertexts; immutable JS strings cannot be zeroed |

### 2.7 Replay and Duplicate-Message Handling

| Aspect | Finding | Evidence |
|--------|---------|----------|
| **Receiver chain skip limits** | VERIFIED | 2000 keys per chain, 25000 forward jumps (DEVIATIONS §3.3) |
| **7-day skipped key expiry** | DEVIATION (stronger) | Time-based eviction bounds compromise exposure (DEVIATIONS §3.3) |
| **Processed chains replay detection** | EXTENSION | Tracks retired DHr with lastNr/timestamp (DEVIATIONS §3.3) |
| **Self-session skip limit** | DEVIATION (stricter) | 100,000 vs libsignal's usize::MAX |
| **Duplicate message dedup** | VERIFIED | `clientMessageId` idempotency; relay returns `duplicate` flag |

### 2.8 Session Persistence and Restoration

| Aspect | Finding | Evidence |
|--------|---------|----------|
| **Archived sessions** | FAITHFUL | 40 archived states, oldest-insertion eviction |
| **Serialization format** | JSON (not protobuf) | Includes KEM ciphertexts; immutable strings (DEVIATIONS §3.4) |
| **Storage adapters** | MULTIPLE | Expo, Node, Web SQLite, IndexedDB, Memory, Key-Value, React Native |
| **Web SQLite store** | WASM (SQLite3 Multiple Ciphers) | Requires CSP `wasm-unsafe-eval`; OPFS/IndexedDB |
| **State rollback protection** | NONE | Explicit warning: "application does not restore a store from a backup while the client runs" (SECURITY.md §264-265) |

### 2.9 Key Rotation

| Aspect | Finding | Evidence |
|--------|---------|----------|
| **Automatic prekey replenishment** | VERIFIED | Upload when count < 10; `publishPlannedPreKeys` from inventory |
| **Identity rotation (compare-and-swap)** | EXTENSION | `rotateIdentityKey` with expected commitment; invalidates all prekeys |
| **Device linking (fresh registration ID)** | FAITHFUL | Linked device gets fresh ID; 12.0.x exception documented (DEVIATIONS §5.7) |
| **Sender key rotation** | FAITHFUL | Chain seeds, HKDF Extract/Expand, frame version `0x44` (DEVIATIONS §7.2) |
| **Group key sync** | EXTENSION | `GroupKeySync` per device pair; ledger marks distribution |

### 2.10 Device Identity and Safety-Number Generation

| Aspect | Finding | Evidence |
|--------|---------|----------|
| **Composite identity (X25519 + Ed25519)** | DEVIATION | 67-byte tuple with SHA-256 commitment (DEVIATIONS §1.1) |
| **Safety number computation** | NOT SIGNAL-COMPATIBLE | 60-digit over composite commitment; QR version 4 (DEVIATIONS §1.3) |
| **Emoji fingerprint** | EXTENSION | Derived from first 30 digits only; ~half entropy of full number |
| **Identity-change gating** | EXTENSION | TOFU pinning; `pendingVerification` blocks send until accepted (DEVIATIONS §5.4) |
| **Key transparency** | EXTENSION | ECVRF-ED25519-SHA512-TAI; 24-hour head window; recheck on failure (DEVIATIONS §10) |

---

## 3. Protocol Deviations and Security Impact

### 3.1 Critical Deviations (Weaken Guarantees)

| Deviation | Security Impact | Mitigation |
|-----------|-----------------|------------|
| **Alice ephemeral key reuse** | Weakens key separation; wire-visible | Documented; no known concrete attack |
| **Bob no initial sending chain** | 32-64 bytes of derivation unused; shape compatibility only | No known attack; shape compatibility |
| **7-day skipped key expiry** | Out-of-order >7 days undecryptable (libsignal decrypts) | Bounds compromise exposure; Double Ratchet §8.4 recommends |
| **Braid `hek` operand order** | No interop with libsignal; KEM not FIPS 203 in Braid | Spec-compliant; Direct mode available for FIPS 203 |
| **Identity composite tuple** | No wire compatibility for any identity-bearing material | Stronger prekey binding; independent verifiable Ed25519 |
| **Session JSON serialization** | Immutable JS strings prevent zeroization | Transparent limitation; native backend roadmap |

### 3.2 Strengthening Deviations (Improve Guarantees)

| Deviation | Security Improvement |
|-----------|---------------------|
| Prekey signature domain separation | Defeats cross-algorithm and cross-key-ID substitution |
| AD binds both identity components | Ed25519 signing component now authenticated |
| 7-day skipped key expiry | Bounds retained key lifetime per Double Ratchet §8.4 |
| Processed chains replay detection | Closes replay gap beyond 5-chain window |
| Self-session skip limit (100k) | Prevents unbounded memory growth |
| Identity-change gating (`pendingVerification`) | TOFU + explicit acceptance blocks send on rotation |

### 3.3 Independent Designs (No Signal Equivalent)

| Feature | Description |
|---------|-------------|
| Zero-knowledge group credentials | Ristretto255 KVAC + Sigma protocols; server validates ZK presentations |
| Group enforcement contract (S1-S14) | SDK's own specification; not Signal Private Group System |
| Blinded profile-key credential issuance | Issuer sees ACI + redemption time, not raw profile key |
| Group invite links | `https://join.open-e2ee.dev/#` with 49-byte payload |

---

## 4. Security Maturity

### 4.1 Independent Security Audit

| Aspect | Status |
|--------|--------|
| **Independent firm audit** | ❌ NONE — "Reviewed continuously by adversarial AI agents; not audited by any independent firm" (README, SECURITY.md) |
| **Noble crypto audits** | ✅ @noble/* audited by Cure53 (2025) and Trail of Bits (2026) |
| **Protocol-level audits** | ❌ None for this SDK's profile |
| **opacE2EE framework** | ⚠️ Evaluated `libsignal-protocol` and `vodozemac`; not this SDK |

### 4.2 Vulnerability Reports and Advisories

| Source | Finding |
|--------|---------|
| **GitHub Security Advisories** | None published for `open-e2ee/signal-protocol-js` |
| **CVE database** | No CVEs for this SDK (CVEs exist for Signal app, RingRTC, etc.) |
| **Issue #92 (open)** | "Possible inbound PreKey trust-check bypass: `isTrustedIdentity()` Promise not awaited in `SessionBuilder.processV3()`" — concerns unmaintained `libsignal-protocol-javascript`, NOT this SDK |
| **Dependency vulnerabilities** | `npm audit` runs in CI; noble deps have clean history |

### 4.3 Maintenance and Release Activity

| Metric | Status |
|--------|--------|
| **Release cadence** | Frequent (v15.0.0 published 2026-11-23; v14.7.0 2026-11-17) |
| **Single maintainer** | jackspirou (jack.spirou@me.com) |
| **Contributor concentration** | High (appears to be single-org project) |
| **CI pipeline** | `npm ci`, `build`, `typecheck`, `npm audit --omit=dev` |
| **Assurance run (2026-08-10)** | 384 modules, 6,893 assertions, 0 failed |
| **Testing** | Storage contract suites in Chromium/Firefox/WebKit; conformance kit |

### 4.4 Known Test Vectors and Interop

| Aspect | Status |
|--------|--------|
| **Signal test vectors** | Can be obtained by setting `protocolStrategy.keyExchangeInfoString` to libsignal's label |
| **Interop with libsignal** | ❌ Explicitly not wire-compatible |
| **Interop with Signal Messenger** | ❌ Explicitly not compatible |
| **Known-answer tests** | Noble crypto provides vectors; SPQR pinned against `06959b4` |

---

## 5. Browser Integration Feasibility

### 5.1 Browser Support

| Requirement | Status |
|-------------|--------|
| **Secure context (HTTPS/localhost)** | Required for Web Crypto, OPFS, Web Locks |
| **Web Crypto API** | Used via `@noble/*` (AES-CBC, HMAC-SHA256, HKDF, Ed25519, X25519) |
| **crypto.getRandomValues()** | Required; throws `SecureRandomUnavailableError` if absent |
| **IndexedDB / OPFS** | Web SQLite store uses OPFS (preferred) or IndexedDB fallback |
| **Web Locks** | Cross-tab synchronization for browser stores |
| **Service Workers** | Compatible (client can run in worker) |
| **CSP** | Web SQLite requires `'wasm-unsafe-eval'` for SQLCipher WASM |

### 5.2 Storage Options for Browser

| Store | Encryption | Key Custody | Content Recovery Level | Notes |
|-------|------------|-------------|----------------------|-------|
| `WebSQLiteSignalProtocolStore` | File cipher (SQLCipher WASM) | Same-origin (co-located) | Off unless `allow-co-located-key` | Requires CSP `wasm-unsafe-eval` |
| `IndexedDbSignalProtocolStore` | Record cipher (AES-256-GCM) | Same-origin (co-located) | Off unless `allow-co-located-key` | Metadata key names in cleartext |
| `KeyValueSignalProtocolStore` | Record cipher | Depends on vault | From vault declaration | App provides backend |
| `InMemorySignalProtocolStore` | None | None | Off (lost at restart) | Dev only |

### 5.3 Browser-Specific Limitations

| Limitation | Impact |
|------------|--------|
| **No constant-time execution** | Timing side channels observable (SECURITY.md §109-125) |
| **No guaranteed memory erasure** | GC, JIT, strings, copies retain secrets (SECURITY.md §127-146) |
| **Same-origin script compromise** | XSS/malicious dep can access keys and plaintext |
| **Storage rollback** | Backup restore breaks ratchet state (SECURITY.md §264-265) |
| **Web SQLite CSP** | Requires `'wasm-unsafe-eval'` — weakens CSP |
| **Web Locks** | Only orders within one origin/process; not cross-process |

### 5.4 Vite/React Integration

| Aspect | Assessment |
|--------|------------|
| **ESM + TypeScript** | ✅ Native support |
| **Vite CSP configuration** | ⚠️ Must add `wasm-unsafe-eval` for web-sqlite |
| **React 19 compatibility** | ✅ Should work (pure TS, no React deps in SDK) |
| **Bundle size** | ~2-3 MB (includes WASM SQLCipher for web-sqlite) |

---

## 6. FastAPI Relay Compatibility

### 6.1 Required `SignalProtocolRelayServer` Interface

The SDK requires implementing the `SignalProtocolRelayServer` TypeScript interface (819 lines in `types.d.ts`). Key operations:

| Category | Methods | EntroChat Mapping |
|----------|---------|-------------------|
| **Envelope delivery** | `send()`, `subscribe()`, `markDelivered()` | New FastAPI WebSocket + REST endpoints |
| **Device registry** | `registerDevice()`, `removeDevice()`, `getDevices()`, `getActiveDevices()` | Extend `participants` + new `devices` table |
| **Prekey management** | `uploadPreKeys()`, `fetchPreKeyBundle()`, `getPreKeyCount()`, `getPreKeyInventory()`, `clearStaleKemPreKeys()`, `publishPlannedPreKeys()` | New REST endpoints for prekey CRUD |
| **Identity management** | `provisionIdentityKey()`, `rotateIdentityKey()`, `getIdentityKey()` | Extend participant identity |
| **Device-set comparison** | `send()` with `declaredDeviceIds` | Relay compares declared vs stored device list |
| **Group support (optional)** | `createGroupState()`, `getGroupState()`, `submitGroupChange()`, `getGroupChanges()`, `issueAuthCredential()`, `issueProfileKeyCredential()` | Only if groups needed |
| **Sealed sender (optional)** | `sendMultiRecipientUnidentified()`, `fetchSenderCertificate()` | Only if sealed sender needed |

### 6.2 Envelope Format

```typescript
interface Envelope {
  targetUserId: string;
  targetDeviceId: number;
  senderUserId: string;
  senderDeviceId: number;
  ciphertext: string | Uint8Array;  // base64 or bytes
  messageType: 'ciphertext' | 'prekey_bundle' | 'sender_key' | 'unidentified_sender' | 'retry_request';
  deliveryClass: 'user-visible' | 'background-sync' | 'ephemeral';
  contentKind?: 'message' | 'receipt';
  id?: string;                    // server-assigned
  serverTimestamp?: number;
  timestamp: number;              // client timestamp (pre-encryption)
  clientMessageId?: string;       // UUID for idempotency
  operationEpochMilliseconds?: number;
  declaredDeviceIds?: readonly number[];
  recipientRegistrationId?: number;
  contentHint?: 'Default' | 'Resendable' | 'Implicit';
}
```

### 6.3 Backend Changes Required

| Component | Change |
|-----------|--------|
| **Database** | New `devices` table (user_id, device_id, identity_key, prekey_bundle, registration_id, enabled); extend `messages` with `sender_device_id`, `recipient_device_id`, `envelope` (BLOB), `is_e2ee` |
| **REST API** | New endpoints: `/api/v1/devices`, `/api/v1/prekeys`, `/api/v1/envelopes`, `/api/v1/identity` |
| **WebSocket** | New envelope types; device-set declaration; `recipientRegistrationId` validation |
| **Authentication** | Device token (15-min expiry) for WebSocket handshake; HTTP auth for REST |
| **Device-set comparison** | Compare `declaredDeviceIds` vs stored device list; return `DEVICE_SET_MISMATCH` (409) or `STALE_DEVICE` (410) |

### 6.4 Backend Must Never Receive

| Forbidden Data | Enforcement |
|----------------|-------------|
| Private identity keys | Relay interface has no private key fields |
| Prekey private keys | Only public keys uploaded via `uploadPreKeys()` |
| Session keys | Generated client-side; never leave device |
| Message plaintext | Only `ciphertext` (opaque bytes) in `Envelope` |
| Shared secrets | Derived client-side only |

---

## 7. Security Property Matrix

| Property | Finding | Evidence |
|----------|---------|----------|
| **Authenticated key exchange** | DOCUMENTED BUT NOT INDEPENDENTLY VERIFIED | PQXDH with ML-KEM-1024; info string names app+KEM; prekey signatures bind commitment+alg+keyID |
| **Identity verification** | DOCUMENTED BUT NOT INDEPENDENTLY VERIFIED | Safety numbers over composite commitment; QR v4; TOFU + `pendingVerification` gating; key transparency rechecks |
| **Authenticated encryption** | VERIFIED IN SOURCE | AES-256-CBC + 8-byte HMAC-SHA256; Triple Ratchet hybrid KDF; ISO 7816-4 padding |
| **Forward secrecy** | DOCUMENTED BUT NOT INDEPENDENTLY VERIFIED | Double Ratchet per-message; SPQR epoch ratchet; 7-day skipped key expiry bounds exposure |
| **Post-compromise security** | DOCUMENTED BUT NOT INDEPENDENTLY VERIFIED | DH ratchet + SPQR epoch ratchet; break-in recovery on uncompromised step; hybrid derivation |
| **Replay protection** | VERIFIED IN SOURCE | Per-chain skip limits (2000), 7-day TTL, processedChains map, self-session limit (100k) |
| **Message ordering** | PARTIALLY IMPLEMENTED | Receiver queue holds back out-of-order group content; 30-day expiry; direct chat progresses |
| **Key rotation** | DOCUMENTED BUT NOT INDEPENDENTLY VERIFIED | Auto prekey replenishment; identity rotation (CAS); device linking with fresh registration ID |
| **Device removal** | DOCUMENTED BUT NOT INDEPENDENTLY VERIFIED | Marks removed, keeps for MAXLATENCY (30 days); device-set comparison on send |
| **Session persistence** | DOCUMENTED BUT NOT INDEPENDENTLY VERIFIED | Multiple storage adapters; JSON serialization; 40 archived sessions; crash-safe transactions |
| **State rollback protection** | UNSUPPORTED | Explicit warning: backup restore breaks ratchet; no anti-rollback mechanism |
| **Browser security** | PARTIALLY IMPLEMENTED | Best-effort constant-time patterns; no guaranteed erasure; same-origin compromise in scope |
| **Independent audit** | UNSUPPORTED | "Not audited by any independent firm"; noble deps audited; no protocol-level audit |

---

## 8. Significant Cryptographic Concerns

1. **No independent protocol audit** — Only "adversarial AI agents" review; noble deps audited but not the protocol composition.

2. **JavaScript timing/erasure limitations** — No constant-time guarantee; GC/JIT/strings prevent erasure; same-origin compromise in threat model.

3. **Protocol deviations from Signal** — Several deviations weaken or break interop assumptions (ephemeral reuse, 7-day expiry, Braid `hek` order, composite identity).

4. **No state rollback protection** — Backup restore can revert ratchet state; application must prevent.

5. **Single maintainer concentration** — jackspirou appears to be sole maintainer; bus factor = 1.

6. **Open Issue #92 context** — References unmaintained `libsignal-protocol-javascript`; not directly applicable but indicates ecosystem trust issues.

7. **Braid mode not FIPS 203** — `hek` operand order follows spec but diverges from FIPS 203 serialization; Direct mode available for FIPS.

8. **Web SQLite CSP requirement** — `wasm-unsafe-eval` weakens Content Security Policy.

---

## 9. Final Decision: CONDITIONAL GO

**Conditions for EntroChat Research Prototype:**

1. ✅ Accept MIT OR Apache-2.0 license (verified in v15.0.0)
2. ✅ Accept all documented protocol deviations from Signal specifications
3. ✅ Accept JavaScript threat model (no constant-time, no erasure, same-origin compromise)
4. ✅ Accept no independent protocol audit
4. ✅ Implement `SignalProtocolRelayServer` on FastAPI per interface
5. ✅ Use `webSqliteStore` with CSP `wasm-unsafe-eval` or `IndexedDbSignalProtocolStore`
6. ✅ Explicitly document all limitations in user-facing UI and documentation
7. ✅ Commission independent audit before any production deployment
8. ✅ Do not claim Signal Messenger compatibility or interop

**Properties we MAY claim for the research prototype:**
- Post-quantum session establishment (PQXDH with ML-KEM-1024)
- Post-quantum continuous ratchet (SPQR with ML-KEM-768 Braid)
- Forward secrecy (Double Ratchet + SPQR epoch ratchet)
- Post-compromise security (hybrid DH + PQ ratchet)
- Authenticated encryption (AES-256-CBC + HMAC-SHA256 + Triple Ratchet KDF)
- Replay protection (skip limits, 7-day TTL, processed chains)
- Identity verification (safety numbers + key transparency)

**Properties we MAY NOT claim:**
- Signal Messenger interoperability or wire compatibility
- FIPS 203 conformance (Braid mode modifies `hek` derivation)
- Constant-time execution or guaranteed memory erasure
- Protection against same-origin script compromise
- State rollback resilience
- Independent security audit validation

---

## 10. Exact Next Development Task

**Phase 11 (conditional): Controlled Integration Prototype**

1. **Pin dependency:** `"@open-e2ee/signal-protocol-sdk": "^15.0.0"` in `frontend/package.json`
2. **Configure CSP:** Add `wasm-unsafe-eval` for web-sqlite store in `vite.config.ts`
3. **Implement storage adapter:** `webSqliteStore` or `IndexedDbSignalProtocolStore`
4. **Implement `SignalProtocolRelayServer` on FastAPI:**
   - Device registry endpoints
   - Prekey upload/fetch endpoints
   - Envelope send/subscribe/markDelivered
   - Device-set comparison logic
   - Identity provisioning/rotation
7. **Database migration:** Add `devices` table, envelope fields to `messages`
8. **Frontend integration:** `createSignalProtocolClient()` in `useChatSocket` or new crypto hook
9. **Verification UI:** Safety number display/comparison; `pendingVerification` handling
10. **Alice/Bob E2E test:** Encrypt → relay → decrypt through custom FastAPI relay
11. **Security documentation:** Record all accepted limitations in `SECURITY_MODEL.md`

**Do not proceed without explicit approval of the CONDITIONAL GO conditions above.**

---

*End of PHASE10E_CRYPTOGRAPHIC_SECURITY_ASSESSMENT.md*