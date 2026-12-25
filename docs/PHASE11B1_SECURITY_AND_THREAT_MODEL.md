# Phase 11B.1 — Security and Threat Model

**Date:** 2026-12-03  
**Status:** Design complete. No implementation performed.  
**Prerequisites:** Phase 11A POC verified; Phase 10E assessments accepted.

---

## 1. Integration-Specific Threat Model

### 1.1 Assets to Protect

| Asset | Location | Sensitivity |
|-------|----------|-------------|
| Private identity keys (Ed25519, X25519) | Client IndexedDB / WebSQLite | CRITICAL |
| Prekey private keys (EC, KEM) | Client storage | CRITICAL |
| Session keys (chain keys, message keys) | Client memory + storage | CRITICAL |
| Shared secrets (PQXDH SK, ratchet secrets) | Client memory | CRITICAL |
| Message plaintext | Client only | CRITICAL |
| Safety numbers / fingerprints | Client only | HIGH |
| Device registration IDs | Client + Relay (public) | MEDIUM |
| Composite identity public keys | Client + Relay (public) | PUBLIC |
| Prekey bundles (public) | Client + Relay (public) | PUBLIC |
| Envelope ciphertext | Relay + Client | OPAQUE |
| Device authentication tokens | Relay (hashed) + Client | MEDIUM |

### 1.2 Trust Boundaries

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         CLIENT DEVICE (Alice)                                │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌───────────────────┐  │
│  │ Private     │  │ Prekey      │  │ Session     │  │ Plaintext         │  │
│  │ Identity    │  │ Private     │  │ Keys        │  │ Messages          │  │
│  │ Keys        │  │ Keys        │  │             │  │                   │  │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └────────┬──────────┘  │
│         │                │                │                    │            │
│         ▼                ▼                ▼                    ▼            │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │              SIGNAL PROTOCOL SDK (Trusted Code)                     │   │
│  │  • Key generation    • Encryption/Decryption   • Ratchet management │   │
│  │  • Session creation  • Safety numbers         • Verification       │   │
│  └────────────────────────────────┬────────────────────────────────────┘   │
│                                   │                                        │
│                                   ▼                                        │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │              STORAGE ADAPTER (IndexedDB / WebSQLite)                │   │
│  │  • Encrypted at rest (record-cipher, co-located key)               │   │
│  │  • Private keys stored encrypted                                    │   │
│  └────────────────────────────────┬────────────────────────────────────┘   │
└───────────────────────────────────│────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         FASTAPI RELAY (Untrusted)                            │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌───────────────────┐  │
│  │ Public      │  │ Public      │  │ Envelope    │  │ Device            │  │
│  │ Identity    │  │ Prekeys     │  │ Ciphertext  │  │ Tokens (hashed)   │  │
│  │ Keys        │  │ (public)    │  │ (opaque)    │  │                   │  │
│  └─────────────┘  └─────────────┘  └─────────────┘  └───────────────────┘  │
│                                                                             │
│  NEVER RECEIVES: Private keys, session keys, plaintext, shared secrets     │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Threat Analysis

| # | Threat | Attack Scenario | Impact | Mitigation | Residual Risk | Test Required |
|---|--------|-----------------|--------|------------|---------------|---------------|
| **T1** | Unauthorized Participant Access | Attacker guesses/steals participant UUID, creates device as that user | Full impersonation | Device token auth (15-min expiry); require credential verification on registration | MEDIUM — depends on credential strength | Auth bypass tests; token theft simulation |
| **T2** | Device Impersonation | Attacker registers deviceId=2 as Alice using stolen token | Messages delivered to attacker's device | Device token bound to (user_id, device_id); token revocation on new registration | MEDIUM — token theft window | Device registration with stolen token test |
| **T3** | Device Registration Takeover | Attacker calls `provisionIdentityKey` with different identity tuple for existing device | Relay accepts new identity; peers get STALE_DEVICE | SDK contract: relay rejects different tuple without mutation; only CAS rotation replaces | LOW — enforced by relay | Identity tuple mismatch test |
| **T4** | Prekey Theft/Reuse | Attacker steals public prekeys, replays bundle | Session establishment with stolen prekey | One-time prekeys consumed atomically; signed prekey rotates; last-resort single use | LOW — atomic consumption | Concurrent fetch test; double-consumption test |
| **T5** | Replay Attacks | Attacker captures envelope, re-sends to recipient | Duplicate delivery, potential decryption | SDK: `clientMessageId` deduplication; ratchet state prevents replay; processedChains tracking | LOW — SDK handles | Replay envelope test; out-of-order test |
| **T6** | Envelope Tampering | Attacker modifies ciphertext in transit | Decryption failure (MAC mismatch) | AES-256-GCM authenticated encryption; any modification detected | NONE — cryptographic guarantee | Tampered ciphertext test |
| **T7** | Database Compromise | Attacker reads SQLite file | Sees public keys, ciphertext, metadata; NO private keys or plaintext | Private keys never stored; ciphertext opaque; tokens hashed | LOW — only metadata exposure | DB dump analysis test |
| **T8** | Backend Compromise | Attacker controls FastAPI process | Can route envelopes, see metadata, drop messages; CANNOT decrypt | Relay is ciphertext-only by design; no decryption code in backend | MEDIUM — metadata + traffic analysis | Backend compromise simulation |
| **T9** | WebSocket Interception | MITM on WS connection | Sees envelope ciphertext + metadata | TLS/WSS in production; envelope opaque | MEDIUM — requires TLS | WS interception test (without TLS) |
| **T10** | Browser Storage Extraction | XSS/malicious script reads IndexedDB | Gets encrypted records + database key (co-located) | CSP headers; `allow-co-located-key` accepted limitation | HIGH — browser threat model | XSS simulation; CSP validation |
| **T11** | Same-Origin JS Compromise | Malicious dependency accesses SDK | Can invoke client methods, send messages, read plaintext | SDK runs in same origin; accepted JS limitation | HIGH — fundamental browser limit | Dependency audit; CSP strict |
| **T12** | Session State Rollback | User restores IndexedDB backup | Ratchet state reverts; message decryption fails or replays | SDK warning: "application does not restore store from backup while client runs" | HIGH — no technical prevention | Backup restore test |
| **T13** | Identity Key Change | Alice rotates identity key | Bob sees `onIdentityChanged`, must re-verify | `pendingVerification` blocks send until explicit acceptance; safety number comparison | MEDIUM — social engineering risk | Identity rotation test; verification UI test |
| **T14** | Malicious Client | Compromised client sends malformed envelopes | Relay validation rejects; potential DoS | Strict schema validation; size limits; rate limiting | LOW — relay validates | Malformed envelope test; DoS test |

---

## 3. Security Controls by Layer

### 3.1 Cryptographic Layer (SDK)

| Control | Implementation | Verification |
|---------|----------------|--------------|
| Authenticated Key Exchange | PQXDH (ML-KEM-1024) + X3DH | Phase 11A test |
| Forward Secrecy | Double Ratchet + SPQR epoch ratchet | Phase 11A test |
| Post-Compromise Security | Hybrid DH + PQ ratchet | Phase 11A test |
| Authenticated Encryption | AES-256-CBC + 8-byte HMAC-SHA256 | Phase 11A tamper test |
| Replay Protection | Skip limits (2000), 7-day TTL, processedChains | Phase 11A replay test |
| Identity Verification | Safety numbers (60-digit composite) + key transparency | Phase 11A verify test |

### 3.2 Transport Layer

| Control | Implementation | Verification |
|---------|----------------|--------------|
| TLS | WSS in production; localhost for dev | TLS config test |
| Device Authentication | Short-lived tokens (15 min), SHA-256 hashed storage | Token expiry/revocation test |
| Device-Set Comparison | `declaredDeviceIds` vs stored enabled devices | Device-set mismatch test |
| STALE_DEVICE Check | `recipientRegistrationId` vs stored registrationId | STALE_DEVICE test |

### 3.3 Application Layer

| Control | Implementation | Verification |
|---------|----------------|--------------|
| Input Validation | Pydantic schemas on all endpoints | Schema validation test |
| Size Limits | 20KB WS payload; envelope size limits | Oversized payload test |
| Rate Limiting | Per-device token bucket (configurable) | Rate limit test |
| Audit Logging | Structured logs (no ciphertext/keys) | Log sanitization test |

### 3.4 Storage Layer

| Control | Implementation | Verification |
|---------|----------------|--------------|
| Encrypted at Rest | IndexedDB: record-cipher (AES-256-GCM); co-located key | Phase 11A storage test |
| Private Key Isolation | Never leave client; never in backend DB | DB dump analysis |
| Token Hashing | SHA-256 of opaque tokens | Token storage test |
| Retention | 30-day envelope expiry; auto-cleanup | Retention cleanup test |

---

## 4. Phase 10E Limitations (Retained)

| Limitation | Accepted? | Documentation |
|------------|-----------|---------------|
| No independent protocol audit | ✅ | SECURITY_MODEL.md |
| No FIPS 203 conformance (Braid mode) | ✅ | Use Direct mode if needed |
| No constant-time execution guarantee | ✅ | JavaScript limitation |
| No guaranteed memory erasure | ✅ | JavaScript limitation |
| No protection against same-origin compromise | ✅ | Browser threat model |
| No state rollback protection | ✅ | Explicit warning in docs |
| No Signal Messenger interoperability | ✅ | IndependentProfileV1 |
| Safety numbers not comparable to Signal | ✅ | Build own verification UI |

---

## 5. Test Matrix for Security Validation

| Test ID | Threat | Test Description | Expected Outcome |
|---------|--------|------------------|------------------|
| **SEC-01** | T1 | Register device with invalid/empty credentials | 401 Unauthorized |
| **SEC-02** | T1 | Use expired device token on REST endpoint | 401 TOKEN_EXPIRED |
| **SEC-03** | T1 | Use revoked device token | 401 TOKEN_REVOKED |
| **SEC-04** | T2 | Register device with stolen token (different device_id) | 409 DEVICE_ID_CONFLICT or new device created |
| **SEC-05** | T3 | Provision identity with different tuple for existing device | 409 IDENTITY_TUPLE_MISMATCH; device unchanged |
| **SEC-06** | T3 | Rotate identity with wrong expectedCurrentCommitment | 409 IDENTITY_ROTATION_FAILED |
| **SEC-07** | T4 | Fetch prekey bundle twice concurrently | Second returns different one-time keys; no double-consumption |
| **SEC-08** | T4 | Attempt to consume already-consumed one-time prekey | Returns next available; consumed key not returned |
| **SEC-09** | T5 | Replay exact envelope to recipient | SDK returns duplicate/pending; no second decrypt |
| **SEC-10** | T5 | Replay envelope with modified clientMessageId | New delivery; original acknowledged |
| **SEC-11** | T6 | Flip one bit in ciphertext envelope | SDK rejects: INVALID_CIPHERTEXT / MAC mismatch |
| **SEC-12** | T6 | Modify envelope metadata (sender, timestamp) | Relay rejects: DEVICE_SET_MISMATCH or STALE_DEVICE |
| **SEC-13** | T7 | Dump SQLite database; inspect tables | No private keys; no plaintext; ciphertext opaque |
| **SEC-14** | T8 | Compromise backend process; attempt decryption | No decryption code present; only ciphertext routing |
| **SEC-15** | T9 | Intercept WS traffic (no TLS) | Only ciphertext + metadata visible |
| **SEC-16** | T10 | XSS script reads IndexedDB | Can read encrypted records + DB key (co-located limitation) |
| **SEC-17** | T11 | Malicious npm package calls `client.send()` | Can send messages as user (same-origin limitation) |
| **SEC-18** | T12 | Restore IndexedDB backup; attempt decrypt | SDK detects version mismatch or fails to decrypt |
| **SEC-19** | T13 | Alice rotates identity; Bob receives message | Bob gets onIdentityChanged; send blocked until verify |
| **SEC-20** | T14 | Send envelope >20KB | 413 ENVELOPE_TOO_LARGE |
| **SEC-21** | T14 | Rapid envelope sends (1000/sec) | Rate limited; 429 TOO_MANY_REQUESTS |
| **SEC-22** | — | Alice/Bob full E2E: encrypt → relay → decrypt | Successful decryption; matching safety numbers |
| **SEC-23** | — | Multi-device: Alice device 1 & 2 both receive | Fan-out to all enabled devices |
| **SEC-24** | — | Device removal: Alice removes device 2 | Device 2 no longer receives; device-set mismatch on stale sends |
| **SEC-25** | — | Offline delivery: Bob offline, Alice sends | Envelope queued; delivered on Bob reconnect |
| **SEC-26** | — | Reconnection sync: Bob reconnects after 1hr | Pull returns missed envelopes; all decrypt |
| **SEC-27** | — | Prekey replenishment: count drops below 10 | Client auto-uploads new prekeys |
| **SEC-28** | — | Identity rotation CAS: Alice rotates, Bob re-verifies | New safety number; old messages still decrypt with old keys |

---

## 6. Residual Risk Summary

| Risk | Likelihood | Impact | Acceptance |
|------|------------|--------|------------|
| Browser same-origin compromise (XSS, malicious dep) | HIGH | CRITICAL | Accepted for research prototype; CSP + dependency audit |
| Database key co-location in IndexedDB | MEDIUM | HIGH | Accepted with `allow-co-located-key`; documented |
| State rollback via backup restore | MEDIUM | HIGH | Accepted; explicit warning in docs |
| No independent protocol audit | LOW | CRITICAL | Accepted for research; required before production |
| Braid mode not FIPS 203 | LOW | MEDIUM | Accepted; Direct mode available |
| Metadata leakage (traffic analysis) | HIGH | MEDIUM | Accepted; relay is untrusted by design |

---

## 7. Security Documentation Requirements

| Document | Location | Status |
|----------|----------|--------|
| `SECURITY_MODEL.md` | `docs/SECURITY_MODEL.md` | Update with integration specifics |
| `PHASE11A_RUNTIME_POC_REPORT.md` | `docs/PHASE11A_RUNTIME_POC_REPORT.md` | ✅ Complete |
| `PHASE10E_CRYPTOGRAPHIC_SECURITY_ASSESSMENT.md` | `docs/PHASE10E_CRYPTOGRAPHIC_SECURITY_ASSESSMENT.md` | ✅ Complete |
| `PHASE10E_PROTOCOL_DEVIATIONS_REVIEW.md` | `docs/PHASE10E_PROTOCOL_DEVIATIONS_REVIEW.md` | ✅ Complete |
| `PHASE10E_FASTAPI_INTEGRATION_ASSESSMENT.md` | `docs/PHASE10E_FASTAPI_INTEGRATION_ASSESSMENT.md` | ✅ Complete |
| Integration threat model | This document | ✅ Complete |

---

*End of PHASE11B1_SECURITY_AND_THREAT_MODEL.md*