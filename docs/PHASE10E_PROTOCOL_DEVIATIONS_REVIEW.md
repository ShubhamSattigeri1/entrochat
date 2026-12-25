# Phase 10E — Protocol Deviations Review

**Date:** 2026-12-02  
**Subject:** `@open-e2ee/signal-protocol-sdk@15.0.0` deviations from Signal Protocol specifications  
**Source:** `docs/DEVIATIONS.md` in published v15.0.0 package

---

## 1. Overview

The SDK implements "IndependentProfileV1" — a distinct wire profile that shares the Signal Protocol's cryptographic design but **deliberately does not share its encoding**. It is explicitly **not wire-compatible** with Signal Messenger or libsignal.

### Deviation Categories

| Label | Meaning |
|-------|---------|
| **Deviation** | Does something different from the specification or libsignal, deliberately |
| **Extension** | Adds a mechanism the specification does not describe |
| **Independent design** | Shares name/goal with Signal system but is SDK's own construction |
| **Faithful** | Follows specification closely (included only to delimit neighbors) |

---

## 2. Detailed Deviation Analysis

### 2.1 Identity Keys and Signatures

#### 2.1.1 Composite Identity Replaces Single Curve25519 Key
- **Type:** Deviation
- **Specification:** X3DH §2.2; libsignal `identity_key.rs`
- **Change:** 67-byte composite tuple (version + X25519 + Ed25519) replaces 33-byte `0x05 || Curve25519`
- **Reason:** XEdDSA has no vetted JS implementation; conversion has sign-bit pitfalls; Ed25519 independently verifiable
- **Security Impact:** 
  - ✅ Stronger: standard Ed25519 signatures, auditable
  - ❌ Cost: two keys to manage, larger identity, **no wire compatibility** for any identity-bearing material (prekeys, initial messages, sender certs, safety numbers)
  - libsignal's `IdentityKey::decode` reads leading `0x01` as unknown type and errors

#### 2.1.2 Prekey Signatures: Ed25519 Over Domain-Separated Context
- **Type:** Deviation (stronger)
- **Specification:** X3DH §2.2, §4.5
- **Change:** Signs `UTF8("signal-protocol-js prekey signature v1") || SHA-256 identity commitment || alg-tag (1 byte) || key-ID (uint32) || serialized pubkey` instead of bare key with XEdDSA
- **ML-KEM prekeys:** Must carry `0x0A` tag inside signed bytes
- **Security Impact:** 
  - ✅ Stronger: defeats cross-algorithm and cross-key-ID substitution
  - ❌ Wire incompatible; signatures unverifiable by Signal Messenger

#### 2.1.3 Safety Numbers Not Comparable to Signal Messenger
- **Type:** Deviation
- **Specification:** libsignal `fingerprint.rs`
- **Change:** Computed over composite commitment with SDK domain string; QR version 4; order of halves faithful
- **Security Impact:** 
  - ❌ **Never matches** Signal Messenger safety numbers
  - User cannot verify contact across applications
  - Single-key path equals libsignal v2 fingerprint (faithful)

#### 2.1.4 Registration ID Range
- **Type:** Faithful (stricter)
- **Change:** Generates `[1, 16383]` (strictly inside 14 bits); libsignal accepts `[1, 16380]`
- **Reason:** Wire format reserves 14 bits; `16384` would reach wire as `0` in multi-recipient encoding

### 2.2 X3DH and PQXDH

#### 2.2.1 Faithful Core
- **DH order, 0xFF×32 prefix, zero-salt HKDF, single-step derivation, KEM secret appended, 96-byte split** — all match libsignal exactly
- **Hardening extensions:** Validates remote X25519 points before DH; validates prekey bundles more strictly

#### 2.2.2 Info Strings Name This Application and KEM
- **Type:** Deviation (required by spec)
- **Change:** Uses `OpenE2EE_X25519_SHA-256_ML-KEM-1024` instead of libsignal's `WhisperText_X25519_SHA-256_CRYSTALS-KYBER-1024`
- **Reason:** 
  1. `pqkem` would name a KEM the SDK does not run (ML-KEM-1024 vs round-3 Kyber1024) — violates PQXDH §2.2
  2. `info` would name Signal Messenger instead of this application — violates X3DH §2.1
- **Security Impact:** Sessions under libsignal's labels derive different `SK`; cannot continue. Domain separation is the info string's only job.

#### 2.2.3 Associated Data Binds Identity Commitments
- **Type:** Deviation (stronger)
- **Specification:** X3DH §3.3 specifies `AD = Encode(IK_A) || Encode(IK_B)` with raw 33-byte keys
- **Change:** HMAC-SHA256 over both composite identity commitments (SHA-256 of each)
- **Reason:** With two-key identity, AD over DH key alone leaves Ed25519 component unbound
- **Security Impact:** Stronger binding; largest wire deviation in message path; incompatible

#### 2.2.4 One-Time Prekey Deletion Timing
- **Type:** Deviation (letter-compliant, window-widened)
- **Change:** Records pending deletion; commits only once prekey message decrypts
- **Security Impact:** Widens window for replay of first ciphertext before commit; SDK refuses auto-recovery for duplicate/missing-prekey

#### 2.2.5 Ratchet Initialization Details
- **Alice ephemeral reuse (weaker):** Alice reuses PQXDH ephemeral as first ratchet key; libsignal generates fresh sending ratchet key. Weakens key separation; wire-visible.
- **Bob no initial sending chain:** Bob derives chains on first DH ratchet; libsignal seeds sending chain immediately. Bytes 32-64 of 96-byte derivation unused.

#### 2.2.6 PQXDH Required (No Classical Fallback)
- **Type:** Faithful to libsignal's current policy
- **Change:** Every new session uses PQXDH with ML-KEM-1024; no setting enables classical X3DH; peer without ML-KEM prekey fails with `PQXDH_REQUIRED`

### 2.3 Double Ratchet and Wire Format

#### 2.3.1 Ratchet Core Faithful
- Chain-key seeds `0x01`/`0x02`, WhisperMessageKeys 80-byte split, DH ratchet ordering, `MAX_RECEIVER_CHAINS=5`, AES-256-CBC, `0x44` version byte, 8-byte MAC truncation — all byte-for-byte with libsignal

#### 2.3.2 Added Fields and Address Binding
- **Extension (fields 100+):** `recipientIdentityType` on messages; `kemOneTimePreKeyId`/`kemOneTimeCiphertext` on prekey messages
- **Deviation (address binding):** Varint UTF-8 user ID + 4-byte device ID vs libsignal's 17-byte ServiceId + 1-byte device ID
- **Stricter decode:** Requires fields libsignal treats as optional; enforces exact lengths

#### 2.3.3 Skipped-Key Retention: 7-Day Expiry Added
- **Type:** Deviation (stronger per Double Ratchet §8.4 recommendation)
- **Change:** 2000 keys per chain + 7-day TTL expiry; libsignal has no time-based expiry
- **Security Impact:** Message >7 days out of order undecryptable (libsignal decrypts it); bounds compromise exposure

#### 2.3.4 Session Archiving and Serialization
- **Faithful:** 40 archived states, oldest-insertion eviction, clears unacknowledged prekey state
- **Deviation:** JSON serialization (not protobuf); immutable JS strings prevent zeroization; includes KEM ciphertexts

#### 2.3.5 Padding Extension
- **Extension:** ISO 7816-4 bit padding to 160-byte buckets inside library; `libsignal` leaves to app
- **Imprecision:** PKCS#7 adds full extra block; ciphertext sits 16 bytes past boundary

### 2.4 SPQR and ML-KEM Braid

#### 2.4.1 High-Fidelity Port
- KDF labels byte-identical (including double space in `"Signal PQ Ratchet V1 Chain  Start"`)
- Authenticator construction matches: `PROTOCOL_INFO = "Signal_PQCKA_V1_MLKEM768"`
- Reed-Solomon: GF(2^16), primitive `0x1100b`, 32-byte chunks, 16 polynomials, degree bound 35
- Wire framing byte-compatible: `VERSION || LEB128(epoch) || LEB128(chain_index) || MSG_TYPE || [LEB128(chunk_index) || CHUNK]`
- ML-KEM-768 incremental split: 32-byte seed, 1152-byte vector, 960/128-byte ciphertext parts

#### 2.4.2 `hek` Operand Order Divergence (Critical)
- **Type:** Deviation (breaks interop completely)
- **SDK:** `hek = SHA3-256(ek_seed || ek_vector)` (seed-first, per spec normative text)
- **libsignal:** `SHA3-256(ek_vector || ek_seed)` (vector-first, per FIPS 203)
- **Consequences:** Different header bytes, ciphertext, shared secret, epoch secret, authenticator ratchet
- **Result:** **Braid session cannot complete a single epoch with libsignal**
- **FIPS 203:** Braid mode KEM is NOT FIPS 203 ML-KEM-768; Direct mode uses stock ML-KEM-768
- **Inconsistency:** SDK follows spec for `hek` but follows libsignal for `KDF_AUTH`

#### 2.4.3 Direct Mode Extension
- **Extension:** Opt-in `braid: 'disabled'` uses stock ML-KEM-768; wire types `0x80`-`0x82` (libsignal rejects >6)
- **Independent design:** Flat 20-field SPQR state vs libsignal's 11-variant oneof; not portable

#### 2.4.4 Triple Ratchet Faithful
- PQ secret enters as HKDF salt at message-key expansion; classical message key = IKM; label `WhisperMessageKeys`
- Unused hybrid KDF under `'Signal Triple Ratchet V1'` exported but not called

### 2.5 Sesame (Multi-Device)

#### 2.5.1 Faithful to Spec Rev 2
- User/device record structure, per-device session fan-out, bounded send loop, transactional discard, session creation only from initiating message

#### 2.5.2 Removed Device Marking
- **Deviation on cleanup timing:** Marks removed, keeps for MAXLATENCY (30 days); cleanup runs after resume, not after full mailbox fetch as §3.1 recommends
- **Clock skew caveat:** Client clock vs Relay clock; message accepted up to skew before removal can fail to decrypt
- **Memory relay:** No TTL; bound doesn't hold

#### 2.5.3 Session Expiry Only for Unacknowledged
- **Deviation:** Spec §4.2 unconditional; SDK applies only to sessions that never received reply (`maxUnacknowledgedSessionAge`)

#### 2.5.4 Device Limit (5)
- **Extension:** Spec recommends a limit; libsignal permits up to 127; SDK caps at 5 (product decision)

#### 2.5.5 Extensions
- **Device transfer:** Copies identity private key; new device generates own prekeys/sessions
- **Encrypted device names:** AES-256-CTR with HMAC-derived synthetic IV (SIV pattern)
- **Identity-change gating:** TOFU pinning; `pendingVerification` blocks send until accepted
- **Missing:** Proof of possession at registration (trusts relay more than §6.3 assumes)

#### 2.5.6 Device-Set Reconciliation
- **Signal Protocol Relay & memory relay:** Compare declared device IDs; refuse with `DEVICE_SET_MISMATCH`/`STALE_DEVICE`; SDK repairs and reposts
- **Convex relay:** No comparison; reads device list every 60s; device linked/removed <60s before send can miss/receive it
- **10-restart bound** per phase (stricter than Android's 4; matches Desktop)
- **D1-D15 deviations documented** in DEVIATIONS.md §5.6 table

#### 2.5.7 Registration IDs of Linked Devices
- **R1:** 12.0.x linked devices keep active device's registration ID (two devices can share ID)
- **R2:** Incomplete 12.0.x link keeps stored ID

#### 2.5.8 Group Keys of Linked Devices
- **G1:** Link copies group master keys in calling process (no Relay transfer)
- **G2:** Pre-12.0.0 groups not copied unless active device has read them

#### 2.5.9 Posting Deadline and Send Progress
- **Faithful:** 24-hour window from first store and from clientTimestamp
- **Deviations:** No message-expiry term; deadline never moves on restart/replay; lost answer = acceptance-unknown; automatic retry posts same bytes/epoch; manual resend = fresh operation with original timestamp in content

### 2.6 Sealed Sender

#### 2.6.1 Multi-Recipient Transport Faithful
- HKDF labels, KEM construction, auth tag, AES-256-GCM-SIV, binary format, `0x3FFF` registration ID mask
- **Extension:** `PLAINTEXT_CONTENT (8)` carries SDK retry request (not libsignal's `DecryptionErrorMessage`)

#### 2.6.2 Delivery Token Faithful
- `deriveAccessKey` reproduces libsignal's `ProfileKey::derive_access_key` known-answer values
- Certificate signatures: Ed25519 (not XEdDSA); signed Relay scope + issuer validity (deployment extensions)

### 2.7 Sender Keys and Groups

#### 2.7.1 Sender Key Format
- **Deviations:** Frame version `0x44` (libsignal `0x33`); `distributionUuid` as 36-char UTF-8 UUIDv4 (libsignal 16 raw bytes); Ed25519 signatures (libsignal XEdDSA)
- **Format break:** Requires `senderKeyVersion: 'v2'`; rejects old state

#### 2.7.2 Message-Key Derivation Faithful
- HKDF-SHA256 Extract+Expand; input `HMAC-SHA256(chain_key, 0x01)`; salt 32 zero bytes; info `WhisperGroup`; 48-byte output (16-byte IV + 32-byte cipher key)

#### 2.7.3 Groups: Independent Design
- **Not Signal Private Group System**
- **Faithful ZK layer:** Ristretto255 KVAC + Sigma protocols; verified against libsignal KAT
- **Independent enforcement contract (S1-S14):** Server validates ZK presentations, signs accepted result
- **Blinded credential issuance:** Issuer sees ACI + redemption time, not raw profile key
- **JSON serialization** (not protobuf) for group state and encrypted blobs
- **Invite links:** `https://join.open-e2ee.dev/#` with 49-byte payload (libsignal `https://signal.group/#` protobuf)

---

## 3. Security Impact Summary

### 3.1 Deviations That Weaken Guarantees

| Deviation | Weakened Property | Severity |
|-----------|-------------------|----------|
| Alice ephemeral key reuse | Key separation | Medium — no known attack, wire-visible |
| Bob no initial sending chain | Key derivation symmetry | Low — shape compatibility only |
| 7-day skipped key expiry | Out-of-order decryption | Medium — breaks libsignal behavior; §8.4 recommends |
| Braid `hek` operand order | Interop + FIPS 203 claim | High — no interop; Braid not FIPS 203 |
| Composite identity tuple | Wire compatibility | High — no identity-bearing material interop |
| JSON session serialization | Key zeroization | Medium — immutable JS strings |
| No state rollback protection | Backup restore safety | High — explicit warning |
| No proof of possession | Registration trust | Medium — trusts relay more than spec |

### 3.2 Deviations That Strengthen Guarantees

| Deviation | Strengthened Property |
|-----------|----------------------|
| Prekey signature domain separation | Cross-algorithm/key-ID substitution resistance |
| AD binds both identity components | Ed25519 signing component now authenticated |
| 7-day skipped key TTL | Bounds retained key lifetime (Double Ratchet §8.4) |
| Processed chains replay detection | Closes replay gap beyond 5-chain window |
| Self-session skip limit (100k) | Prevents unbounded memory growth |
| Identity-change gating (`pendingVerification`) | Explicit acceptance required for key rotation |

### 3.3 Independent Designs (No Signal Equivalent)

| Feature | Security Note |
|---------|---------------|
| ZK group credentials | Real Ristretto255 KVAC; faithful port; not interchangeable with Signal |
| Group enforcement contract (S1-S14) | SDK's own specification; server validates ZK proofs |
| Blinded profile-key issuance | Issuer sees ACI + redemption window, not raw profile key |
| Group invite link format | Package-owned; not interchangeable |

---

## 4. Test Coverage of Deviations

| Deviation | Test Coverage |
|-----------|---------------|
| Composite identity | Guarantee tests pin format; decode fails closed |
| Prekey signature binding | Tests verify domain-separated context |
| Safety number incompatibility | Tests assert never-equal with libsignal |
| PQXDH required | Tests fail peer without ML-KEM prekey |
| 7-day skipped key expiry | Guarantee tests assert TTL behavior |
| Processed chains replay | Tests verify replay rejection |
| Braid `hek` order | Tests pin seed-first ordering |
| Device-set reconciliation | Relay tests assert D1-D15 behavior |
| Session expiry (unacknowledged only) | Tests verify renamed config field |
| Device transfer | Tests verify identity key copy, fresh prekeys |

---

## 5. Recommendations for EntroChat

### Must Accept
1. **No Signal interoperability** — Explicitly document and communicate
2. **Safety numbers not comparable** — Build verification UI around SDK's 60-digit composite numbers
3. **Braid mode not FIPS 203** — Use Direct mode if FIPS required
4. **No state rollback protection** — Prevent backup restore; document limitation
5. **No independent protocol audit** — Commission before production

### Should Monitor
1. **Issue #92** — Inbound PreKey trust-check bypass in unmaintained libsignal; not directly applicable but indicates ecosystem risk
2. **Braid `hek` order inconsistency** — SDK follows spec for `hek` but libsignal for `KDF_AUTH`; may be resolved in future spec revision
3. **Clock skew in device removal** — Monitor Relay TTL vs client cleanup

### May Extend
1. **Proof of possession** — Add at application layer if deployment requires
2. **Group system** — Only if managed groups needed; independent design
3. **Sealed sender** — Only if anonymous delivery required

---

## 6. Source References

| Document | Location | Accessed |
|----------|----------|----------|
| DEVIATIONS.md | `docs/DEVIATIONS.md` in v15.0.0 tarball | 2026-12-02 |
| SECURITY.md | `docs/SECURITY.md` in v15.0.0 tarball | 2026-12-02 |
| PROTOCOL_POLICY.md | `docs/PROTOCOL_POLICY.md` in v15.0.0 tarball | 2026-12-02 |
| GitHub v15.0.0 tag | https://github.com/open-e2ee/signal-protocol-js/tree/v15.0.0 | 2026-12-02 |
| Published tarball | https://registry.npmjs.org/@open-e2ee/signal-protocol-sdk/-/signal-protocol-sdk-15.0.0.tgz | 2026-12-02 |

---

*End of PHASE10E_PROTOCOL_DEVIATIONS_REVIEW.md*