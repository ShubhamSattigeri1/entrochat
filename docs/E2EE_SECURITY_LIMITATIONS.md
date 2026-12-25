# E2EE Security Limitations and Known Issues

This document accurately describes the security limitations of the EntroChat E2EE implementation. **Do not claim guarantees that are not implemented or verified.**

---

## 1. Cryptographic Limitations

### 1.1 No Independent Protocol Audit
- **Status**: Not audited
- **Impact**: The `@open-e2ee/signal-protocol-sdk@15.0.0` has not undergone independent third-party security audit
- **Mitigation**: Required before any production deployment

### 1.2 No FIPS 203 Conformance (Braid Mode)
- **Status**: Not FIPS 203 validated
- **Impact**: The ML-KEM-1024 implementation in Braid mode is not FIPS 203 certified
- **Alternative**: Direct mode available if FIPS required

### 1.3 No Constant-Time Execution Guarantee
- **Status**: JavaScript limitation
- **Impact**: Timing side-channels possible in cryptographic operations
- **Root Cause**: JavaScript/JIT compilation does not guarantee constant-time execution

### 1.4 No Guaranteed Memory Erasure
- **Status**: JavaScript limitation
- **Impact**: Private keys may remain in memory after use
- **Root Cause**: Garbage-collected runtime; no secure memory zeroization

---

## 2. Browser Environment Limitations

### 2.1 Same-Origin Compromise (XSS, Malicious Dependencies)
- **Severity**: HIGH
- **Impact**: Attacker with same-origin code execution can:
  - Read all IndexedDB data (including encrypted database + co-located key)
  - Invoke `client.send()`, `client.verify()`, etc.
  - Extract plaintext messages from `onMessageDecrypted` hook
  - Impersonate the user completely
- **Accepted**: Fundamental browser threat model limitation
- **Mitigation**: 
  - Strict CSP headers (see below)
  - Dependency audit and pinning
  - Subresource integrity (SRI)
  - No `eval()` or dynamic code loading

### 2.2 Co-Located Key Custody (IndexedDB)
- **Severity**: HIGH
- **Impact**: Database encryption key stored in same IndexedDB as encrypted data
- **Protection Level**: `co-located` (record-cipher + same-origin key custody)
- **Threats Mitigated**: Network eavesdropping, server compromise, relay compromise
- **Threats NOT Mitigated**: XSS, malicious browser extensions, compromised OS/user account, physical device access
- **Future Hardening**: Migrate to `require-protected` with WebSQLite + OPFS + platform keychain when available

### 2.3 State Rollback via Backup Restore
- **Severity**: HIGH
- **Impact**: Restoring IndexedDB from backup reverts ratchet state, causing:
  - Message decryption failures
  - Potential replay vulnerabilities
  - Safety number mismatches
- **SDK Warning**: "Application does not restore store from backup while client runs"
- **Accepted**: No technical prevention in browser environment
- **Mitigation**: Document clearly; warn users against backup/restore

### 2.4 No Protection Against Compromised Browser/OS
- **Severity**: HIGH
- **Impact**: Malware, keyloggers, screen capture, memory dumpers can extract keys/plaintext
- **Accepted**: Outside threat model for research prototype

---

## 3. Protocol-Specific Limitations

### 3.1 No Official Signal Compatibility
- **Status**: Independent implementation
- **Impact**: Not wire-compatible with Signal Messenger or libsignal
- **Profile**: Uses `IndependentProfileV1` identity namespace
- **Safety Numbers**: Not comparable to Signal's safety numbers

### 3.2 Forward Secrecy / Post-Compromise Security
- **Status**: Depends on SDK implementation correctness
- **Claim**: SDK implements Double Ratchet + SPQR with stated FS/PCS goals
- **Verification**: Not independently verified for this integration
- **Testing Required**: Ratchet advancement, session healing after compromise

### 3.3 Replay Protection
- **Mechanism**: 
  - `clientMessageId` deduplication (server)
  - Skip limits (2000 messages) per SESAME spec
  - 7-day TTL for processed chains
  - `processedChains` tracking
- **Verification**: Tested in Phase 11A PoC; integration tests needed

### 3.4 Device-Set Comparison
- **Mechanism**: `declaredDeviceIds` vs stored enabled devices on every send
- **Enforcement**: 409 DEVICE_SET_MISMATCH on mismatch
- **Client Repair**: SDK re-fetches device list, rebuilds session, retries

### 3.5 STALE_DEVICE Protection
- **Mechanism**: `recipientRegistrationId` in envelope vs stored device registration_id
- **Enforcement**: 410 STALE_DEVICE on mismatch
- **Client Repair**: SDK refreshes session with new bundle

---

## 4. Backend Security Boundaries

### 4.1 Data Backend NEVER Receives (Enforced)
| Data | Enforcement |
|------|-------------|
| Private identity keys | No API fields; client-only generation |
| Private prekey keys | Only public keys in `uploadPreKeys` |
| Session keys | Generated client-side; never leave device |
| Message plaintext | Only `ciphertext` in envelope |
| Shared secrets | Derived client-side only |
| Safety numbers | Computed client-side only |

### 4.2 Data Backend DOES Receive (Visible)
| Data | Exposure |
|------|----------|
| Composite identity public keys | Public |
| Prekey bundles (public) | Public |
| Envelope ciphertext | Opaque; metadata visible |
| Envelope metadata | Visible (routing, timing, size, device IDs) |
| Device registration IDs | Public (STALE_DEVICE validation) |
| Device-set declarations | Visible |
| Device tokens | Hashed (SHA-256) |

---

## 5. Implementation-Specific Limitations

### 5.1 Relay-Side Prekey Generation (Development Only)
- **Issue**: Phase 11A relay generates mock KEM last-resort prekey and signs prekeys using stored Ed25519 private key
- **Production Requirement**: Backend must require client-uploaded signed prekeys; reject bundles without them
- **Current Backend**: Accepts client prekeys only; does not generate keys

### 5.2 Identity Rotation CAS Enforcement
- **Issue**: `rotateIdentityKey` endpoint accepts `expected_current_commitment` but comparison logic needs verification
- **Requirement**: Strict compare-and-swap; reject if commitment mismatch

### 5.3 Envelope Size Limits
- **Current**: 20KB WebSocket payload limit
- **Need**: Explicit envelope size validation and rejection

### 5.4 Rate Limiting
- **Current**: Not implemented
- **Need**: Per-device token bucket rate limiting

### 5.5 Audit Logging
- **Current**: Structured logs; no ciphertext/keys
- **Need**: Verify no accidental plaintext/secret leakage in logs

---

## 6. Content Security Policy (Recommended)

```http
Content-Security-Policy:
  default-src 'self';
  script-src 'self';
  style-src 'self' 'unsafe-inline';
  connect-src 'self' ws: wss:;
  worker-src 'self' blob:;
  font-src 'self';
  img-src 'self' data:;
  frame-ancestors 'none';
  base-uri 'self';
  form-action 'self';
```

### Vite Configuration
```typescript
// vite.config.ts
export default defineConfig({
  server: {
    headers: {
      'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self' ws: wss:; worker-src 'self' blob:;",
    },
  },
});
```

---

## 7. Dependency Supply Chain

### 7.1 Pinned Dependencies
- `@open-e2ee/signal-protocol-sdk@15.0.0` (exact version)
- `idb@^8.0.3` (IndexedDB wrapper)

### 7.2 Transitive Dependencies
Key transitive deps to monitor:
- `@noble/curves` (elliptic curves, ML-KEM)
- `@noble/hashes` (SHA-256, HMAC, HKDF)
- `idb` (IndexedDB wrapper)

### 7.3 Supply Chain Mitigations
- `package-lock.json` committed
- `npm audit` in CI
- Dependabot/auto-update monitoring
- Subresource integrity for CDN resources (if any)

---

## 8. Testing Requirements for Production

Before any production use, the following must be verified:

| Test | Status | Required |
|------|--------|----------|
| Independent protocol audit | ❌ Not done | ✅ Yes |
| FIPS 203 validation (if required) | ❌ Not done | ⚠️ Conditional |
| Penetration testing | ❌ Not done | ✅ Yes |
| Dependency audit | ⚠️ Partial | ✅ Yes |
| CSP header validation | ⚠️ Not deployed | ✅ Yes |
| Rate limiting verification | ❌ Not implemented | ✅ Yes |
| Backup/restore warning UX | ❌ Not implemented | ✅ Yes |
| Identity rotation CAS test | ⚠️ Partial | ✅ Yes |

---

## 9. Honest Claims

### What We CAN Claim
- Messages are encrypted client-side using Signal Protocol (PQXDH + Double Ratchet + SPQR)
- Backend never receives plaintext or private keys
- Safety numbers enable out-of-band identity verification
- Sessions persist across browser refresh
- Tampered ciphertext is rejected (MAC failure)
- Replayed envelopes are not decrypted twice
- Wrong identity is rejected at bundle, envelope, and relay levels

### What We CANNOT Claim
- "Independently audited" — **False**
- "FIPS 203 compliant" — **False** (Braid mode)
- "Constant-time execution" — **False** (JavaScript)
- "Memory-safe key erasure" — **False** (JavaScript)
- "Protected against XSS" — **False** (browser limitation)
- "Protected against state rollback" — **False** (no technical prevention)
- "Signal Messenger compatible" — **False** (independent profile)
- "Forward secrecy guaranteed" — **Unverified** (depends on SDK correctness)
- "Post-compromise security guaranteed" — **Unverified** (depends on SDK correctness)

---

## 10. Responsible Disclosure

If you discover a security vulnerability, please report it privately. Do not open public issues for security vulnerabilities.

---

*End of E2EE_SECURITY_LIMITATIONS.md*