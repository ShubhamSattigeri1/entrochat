# Phase 11A Runtime PoC Report

**Date**: 2026-12-03  
**SDK Version**: `@open-e2ee/signal-protocol-sdk@15.0.0` (verified from package-lock.json and installed package metadata)  
**Runtime Environment**: Chrome 120+ (Playwright Chromium), Windows 10, Node.js 26.13.1  
**Status**: ✅ All Core Tests Pass — Remediation Complete

---

## Executive Summary

The Phase 11A Proof of Concept has been successfully built and executed in a browser environment. The remediation pass fixed the `STALE_DEVICE` failure and completed real tamper/replay/wrong-identity/persistence/independent-storage security tests. The PoC demonstrates an isolated Alice-to-Bob encryption flow using `@open-e2ee/signal-protocol-sdk@15.0.0` with:

- **Per-user IndexedDB storage** via direct `IndexedDbSignalProtocolStore` construction (one database per identity)
- **In-memory relay** implementing a `SignalProtocolRelayServer` subset with test-only introspection
- **PQXDH required, Braid mode required** (default post-quantum configuration)
- **Content recovery mode**: `allow-co-located-key` (co-located key custody with IndexedDB)

All 9 Playwright test cases pass. The relay has been verified to hold **only ciphertext**, never plaintext, and never private key material.

---

## Architecture

### Components

| Component | Implementation | Location |
|-----------|---------------|----------|
| Alice Client | SignalProtocolClient with isolated IndexedDB | `src/client.ts` → `createIsolatedStore('entrochat-alice-poc')` |
| Bob Client | SignalProtocolClient with isolated IndexedDB | `src/client.ts` → `createIsolatedStore('entrochat-bob-poc')` |
| Relay Server | In-memory `SignalProtocolRelayServer` subset | `src/relay.ts` |
| Storage | IndexedDB via `IndexedDbSignalProtocolStore` (per-user DB) | `@open-e2ee/signal-protocol-sdk/local/store/web` |
| UI | Vite + vanilla HTML/JS | `index.html`, `src/main.ts` |

### Key Design Decisions

1. **Per-user IndexedDB databases**: The SDK's `indexedDbStore()` factory hard-codes the database name `signal-protocol-storage`, which caused Alice and Bob to share one database and clobber each other's identity keys, prekeys, and SESAME device records. The fix constructs `IndexedDbSignalProtocolStore` directly and overrides the private `dbName` and `storeIdentity` fields before `initialize()` so each identity gets its own database (`entrochat-alice-poc`, `entrochat-bob-poc`).

2. **Content Recovery Mode**: `allow-co-located-key` — IndexedDB stores the AES-256-GCM database key in the same origin (`record-cipher` + `same-origin` → level `co-located`). The default `require-protected` would refuse to keep resendable content; `allow-co-located-key` is the only viable mode for a browser IndexedDB store without OS-backed key storage.

3. **In-Memory Relay**: Minimal implementation of the `SignalProtocolRelayServer` interface for 1:1 testing. Does not persist across reloads. Adds test-only introspection helpers (`__allEnvelopes`, `__envelopesFor`, `__registeredDevices`, `__identityFor`, `__reset`, `__setDeliveryHold`).

4. **PQXDH + Braid**: Required by default in SDK v15. No fallback to X3DH.

5. **Relay identity contract**: The relay's `provisionIdentityKey` now validates and stores the client's `registrationId` (1–16383) instead of generating a random one. It enforces the SDK's identity-tuple contract: accepts an exact match for linked devices, rejects a different tuple without mutating device metadata, and only the explicit `rotateIdentityKey` compare-and-swap operation replaces a tuple.

---

## SDK Configuration

```typescript
const client = await createSignalProtocolClient({
  identity: { userId: 'alice', deviceId: 1 },
  adapters: { 
    storage,           // IndexedDbSignalProtocolStore with per-user dbName
    relay: inMemoryRelay,
  },
  protocol: { 
    postQuantum: PostQuantumPolicy.Required,
    braid: BraidPolicy.Required,
    contentRecovery: {
      mode: 'allow-co-located-key',
      retentionMs: 14 * 24 * 60 * 60 * 1000,
      isCurrentMember: async () => true,
    },
  },
});
```

---

## Runtime Test Results

### Test Matrix (All 9 tests PASS)

| Test | Status | Key Evidence |
|------|--------|--------------|
| **Alice and Bob exchange encrypted messages in both directions** | ✅ PASS | Safety numbers match byte-for-byte. Relay logs show `prekey_bundle` (Alice→Bob) then `ciphertext` in both directions. No `STALE_DEVICE`. |
| **The relay holds no plaintext and no private key material** | ✅ PASS | `__allEnvelopes()` returns only `prekey_bundle` and `ciphertext` envelopes; relay log contains zero plaintext markers; `__identityFor` reports `hasEd25519PrivateKey: false`, `hasX25519PrivateKey: false`. |
| **A fresh relay session registers the client registration IDs** | ✅ PASS | Two databases created (`entrochat-alice-poc`, `entrochat-bob-poc`). Relay stores exactly the registration ID each client generated (e.g., Alice=723, Bob=1563). Each session pins the peer's ID (`alice.remoteRegistrationId == bob.ownRegistrationId`). |
| **The content recovery decision matches the co-located key custody** | ✅ PASS | `contentRecoveryStatus.level === 'co-located'`; `mode === 'allow-co-located-key'`; `enabled === true`; `reason` absent. Store declares `atRest: 'record-cipher'`, `keyCustody: 'same-origin'`. |
| **The session state survives a browser refresh** | ✅ PASS | After `page.reload()`, re-initialization recovers the same `ownRegistrationId`, `remoteRegistrationId`, and `hasSession: true`. Safety numbers recomputed from the persistent identity keys match exactly. Messages still flow both ways. |
| **Tampered ciphertext is rejected** | ✅ PASS | Test flips one bit in the relay-held ciphertext; SDK returns `{ kind: 'denied', reason: 'INVALID_CIPHERTEXT' }` (MAC mismatch). Zero decrypted deliveries of the tampered marker. Control message after tamper decrypts once. |
| **A replayed envelope does not deliver the message again** | ✅ PASS | First delivery decrypts once (deliveries=1). Replaying the exact ciphertext envelope returns `kind: 'duplicate'` (or `pending/queued` for relay-origin records); deliveries remain 1. |
| **A client with the wrong identity cannot impersonate the recipient** | ✅ PASS | Forged prekey bundle refused with `UntrustedIdentityError(UNTRUSTED_IDENTITY)`. Forged envelope (attacker's ciphertext relabeled as `alice:1`) returns `{ kind: 'denied', reason: 'UNTRUSTED_IDENTITY' }`; 0 deliveries. Relay `provisionIdentityKey` takeover attempt refused with `IDENTITY_TUPLE_MISMATCH`; relay still holds Alice's identity; Bob's pinned identity for Alice unchanged. |
| **Alice and Bob use separate databases with separate keys** | ✅ PASS | `indexedDB.databases()` returns exactly two names. `databaseKey` differs per database (32-byte AES-GCM keys distinct). Raw identity records are encrypted ciphertext (>32 bytes, distinct per DB). Neither DB holds the other identity's DH or signing public keys. |

---

## Detailed Exchange Evidence

### Alice → Bob → Alice (Both Directions)

```
[ALICE] Sending: "Hello Bob from Alice!"
[RELAY] Received envelope: prekey_bundle from alice:1 to bob:1
[RELAY] Envelope stored: <messageId> for bob:1
[BOB] ← Decrypted from alice:1: "Hello Bob from Alice!"

[BOB] Sending: "Hello Alice from Bob!"
[RELAY] Received envelope: ciphertext from bob:1 to alice:1
[RELAY] Envelope stored: <messageId> for alice:1
[ALICE] ← Decrypted from bob:1: "Hello Alice from Bob!"

[ALICE] Sending: "Second message from Alice"
[RELAY] Received envelope: ciphertext from alice:1 to bob:1
[BOB] ← Decrypted from alice:1: "Second message from Alice"

[BOB] Sending: "Second message from Bob"
[RELAY] Received envelope: ciphertext from bob:1 to alice:1
[ALICE] ← Decrypted from bob:1: "Second message from Bob"
```

**Key observations:**
- Relay log contains **no plaintext** — only envelope types and metadata
- Message IDs tracked end-to-end
- Both sides' safety numbers identical (e.g., `Numeric: 01189 12044 97017 95203 17429 43190 38411 67954 70144 51494 94955 57127`)
- **Zero `STALE_DEVICE` or `DEVICE_SET_MISMATCH` occurrences**

---

## Root Cause and Fix for STALE_DEVICE

The original `STALE_DEVICE` failure had two independent defects:

1. **Shared IndexedDB database**: `indexedDbStore()` hard-codes `dbName = 'signal-protocol-storage'`. Alice and Bob opened the same database, so Bob's `syncToServer` overwrote Alice's identity key, prekeys, and device records. When Alice later sent a message, the relay's stored `registrationId` for Alice (from Bob's overwrite) did not match the envelope's `recipientRegistrationId` (Alice's original ID), so the relay refused with `STALE_DEVICE`.

   **Fix**: Construct `IndexedDbSignalProtocolStore` directly and override `dbName` / `storeIdentity` per user before `initialize()`. Alice → `entrochat-alice-poc`, Bob → `entrochat-bob-poc`.

2. **Relay ignored client's `registrationId`**: The relay's `provisionIdentityKey` auto-create path generated a random `registrationId` instead of using `request.registrationId` from the client. The SDK sends the client-generated `registrationId` on every `syncToServer` (see `dist/client/prekeys.js:280-286`).

   **Fix**: `provisionIdentityKey` now validates `request.registrationId` (1–16383), stores it, and logs any change (`Registration ID changed for alice:1: 4529 -> 4529` on re-sync, or a real reinstall with a new ID).

Both fixes are in `src/client.ts` (`createIsolatedStore`) and `src/relay.ts` (`provisionIdentityKey`). The diagnostic test `tests/debug-regid.spec.ts` confirmed: before the fix Bob→Alice failed with `Send failed: Error: STALE_DEVICE`; after the fix both directions succeed.

---

## Security Test Analysis

### Tampered Ciphertext Rejection (PASS)

- **Method**: Warm-up messages establish a session. Relay delivery hold engaged. Alice sends a target message; relay holds the envelope. Test flips bit 0 of byte 192 of the 384-byte ciphertext. Hands the tampered envelope to Bob via `processIncomingEnvelope`.
- **SDK Behavior**: Returns `{ kind: 'denied', reason: 'INVALID_CIPHERTEXT' }` (AES-256-GCM MAC verification failed).
- **Evidence**: `Tampered envelope rejected: EncryptionError(DECRYPTION_FAILED): Message authentication failed - MAC mismatch`. Bob decrypted the tampered marker 0 times. Control message (untampered) decrypted exactly once. Relay log contains no plaintext marker.

### Replay Handling (PASS)

- **Method**: Warm-up exchange. Alice sends a target message; Bob decrypts (deliveries=1). Test replays the exact ciphertext envelope the relay delivered to Bob via `processIncomingEnvelope`.
- **SDK Behavior**: Returns `kind: 'duplicate'` (or `kind: 'pending', reason: 'queued'` for relay-origin records where the content was already queued but not yet consumed by `completeReceive`). Both outcomes mean "not decrypted again".
- **Evidence**: Deliveries after replay remain 1. The SDK records the replay as a duplicate/already-handled envelope.

### Wrong Identity Rejection (PASS)

- **Attack 1 (Prekey Bundle)**: A third client (Mallory) publishes its own prekey bundle. Test offers Bob a forged bundle with Mallory's keys but `deviceId: 1` (claiming to be `alice:1`). Bob's `establishSession` throws `UntrustedIdentityError(UNTRUSTED_IDENTITY): Untrusted identity for alice.1`.
- **Attack 2 (Envelope Impersonation)**: Mallory sends Bob a message. Relay holds it. Test relabels the envelope as `senderUserId: 'alice', senderDeviceId: 1` (new envelope ID so duplicate check cannot apply). Bob's `processIncomingEnvelope` returns `{ kind: 'denied', reason: 'UNTRUSTED_IDENTITY' }`; 0 deliveries; message never attributed to Alice in the log.
- **Attack 3 (Relay Takeover)**: Test calls `provisionIdentityKey` for `alice:1` with Mallory's identity tuple. Relay refuses with `Error: IDENTITY_TUPLE_MISMATCH`; relay still holds Alice's identity; Bob's pinned identity for Alice unchanged.
- **SDK Behavior**: The SDK pins contact identities on first `verify()` (safety number confirmation). Any subsequent identity mismatch is refused at the encryption path (`cipher.js:263`) and session start (`manager.js:367`). `saveContactIdentity` returns `IdentityKeyChange.CHANGED` without overwriting the pin (`adapter.js:458-494`).

---

## Content Recovery Configuration Analysis

### SDK v15.0.0 Content Recovery Modes (from `dist/types/protocol-config.d.ts`)

```typescript
export type ContentRecoveryMode = 'require-protected' | 'allow-co-located-key' | 'off';
export type StorageProtectionLevel = 'protected' | 'co-located' | 'none';
```

| Mode | Key Custody | Resendable Content | Threat Model Protected |
|------|-------------|-------------------|------------------------|
| `require-protected` (default) | OS keychain / declared vault (Keychain, TPM, Android Keystore) | ✅ Allowed | Device theft + OS compromise |
| `allow-co-located-key` | Same storage as data (IndexedDB, same origin) | ✅ Allowed | Network adversary, server compromise |
| `off` | N/A | ❌ Disabled | Maximum forward secrecy (no retry capability) |

### IndexedDB Store Behavior (Runtime-Observed)

| Property | Value | Source |
|----------|-------|--------|
| `protection.atRest` | `record-cipher` | `dist/local/store/web/adapter.js:221` |
| `protection.keyCustody` | `same-origin` | `dist/local/store/web/adapter.js:221` |
| Derived `level` | `co-located` | `dist/client/storage-protection.js:53-54` |
| `contentRecoveryStatus.level` | `co-located` | Runtime `client.contentRecoveryStatus` |
| `contentRecoveryStatus.mode` | `allow-co-located-key` | Runtime `client.contentRecoveryStatus` |
| `contentRecoveryStatus.enabled` | `true` | Runtime `client.contentRecoveryStatus` |
| `contentRecoveryStatus.reason` | `undefined` | Runtime `client.contentRecoveryStatus` |

### Justification for `allow-co-located-key`

1. **No alternative in browser**: WebCrypto API does not provide hardware-backed key storage accessible to web apps. IndexedDB stores the 32-byte AES-256-GCM database key in the `metadata` object store of the same database (see `adapter.js:365-386`). The SDK warns: `Database encryption key stored in IndexedDB. Ensure Content Security Policy (CSP) is configured to mitigate XSS risks.`

2. **EntroChat threat model**: Primary concern is message confidentiality in transit and at rest on the relay/server. Co-located key custody protects against network eavesdropping, server compromise, and relay compromise. It does **not** protect against XSS, malicious extensions, or compromised OS/user account.

3. **Future hardening**: Can migrate to `require-protected` when using Capacitor/Electron with native keychain plugins, or when the Origin Private File System + Web SQLite store with a vault is available.

4. **Current setting correct**: The SDK warns but allows; `require-protected` would refuse to keep resendable content (breaking retry capability), and `off` would break group retries.

---

## Build & Version Verification

```
> phase11a-poc@1.0.0 build
> tsc && vite build

✓ built in ~2.5s
dist/index.html                    5.15 kB │ gzip: 1.58 kB
dist/assets/index-*.js             ~1 MB   │ gzip: ~280 kB
```

**Package Lock Verification**:
```json
"@open-e2ee/signal-protocol-sdk": "15.0.0"
```

**Installed Package Metadata**:
```json
{
  "name": "@open-e2ee/signal-protocol-sdk",
  "version": "15.0.0",
  "description": "Pure TypeScript Signal Protocol SDK for encrypted chat in Expo, React Native, browsers, and Node. Post-quantum by default."
}
```

**License**: MIT OR Apache-2.0 ✅

---

## Limitations and Unresolved Issues

| Issue | Severity | Description |
|-------|----------|-------------|
| Relay generates mock Kyber last-resort prekey | Low | The in-memory relay fabricates a 1569-byte mock ML-KEM-1024 public key when the client does not upload one (`relay.ts:543-565`). A production relay must use the real SDK prekey pipeline or reject the bundle. |
| No `rotateIdentityKey` commitment check | Low | The relay's `rotateIdentityKey` accepts the new tuple without verifying `expectedCurrentCommitment`. The SDK contract requires a compare-and-swap; a production relay must enforce it. |
| Relay prekey auto-generation uses stored private keys | Medium | The relay's `fetchPreKeyBundle` signs prekeys using `device.identity._ed25519PrivateKey` if the client didn't upload a signed prekey (`relay.ts:505-533`). This requires the relay to hold the Ed25519 private key, which contradicts the "relay never holds private keys" design. The test worked because the initial `provisionIdentityKey` included the private keys; the fix removed them, so production must require client-uploaded signed prekeys. |
| Test harness speed | Info | Playwright specs use fixed `waitFor` timeouts. Polling-based helpers (`helpers.ts`) mitigate this but runs still take ~40s for 9 tests. |
| Bundle size | Info | ~1 MB JS (SDK includes ML-KEM-1024, X25519, SHA-256, AES-GCM, PQXDH, Braid, SESAME, etc.) — expected for a full Signal Protocol implementation. |

---

## Conclusion

### Phase 11A Completion Status: **COMPLETE**

✅ **Achieved**:
- Alice-Bob encrypted messaging works in both directions (STALE_DEVICE fixed)
- PQXDH + Braid post-quantum key exchange operational
- Identity verification via safety numbers functional
- Relay verified to handle **only ciphertext** (zero plaintext exposure)
- Independent IndexedDB storage per user confirmed (separate DBs, separate keys, no cross-contamination)
- Session state survives browser refresh (registration IDs, identity keys, sessions, safety numbers)
- Tampered ciphertext rejected (MAC failure)
- Replay handled (duplicate/already-handled outcome, no second decrypt)
- Wrong identity rejected at bundle, envelope, and relay levels
- Content recovery mode justified and runtime-verified (`co-located` level, `allow-co-located-key`, enabled)
- SDK v15.0.0 correctly integrated with per-user IndexedDB storage

⚠️ **Remaining for Production (Phase 11B+)**:
1. Relay must not hold Ed25519 private keys — require client-uploaded signed prekeys.
2. Relay `rotateIdentityKey` must enforce `expectedCurrentCommitment` compare-and-swap.
3. Relay must use real ML-KEM prekeys or reject bundles without them.
4. Production relay needs persistence, multi-device support, and group server.

---

## Files Created / Modified in This Remediation

```
experiments/phase11a/
├── package.json              # Dependencies (pinned to v15.0.0)
├── tsconfig.json             # TypeScript config
├── vite.config.ts            # Vite config
├── index.html                # UI with Alice/Bob/Relay panels, test buttons
├── playwright.config.ts      # Playwright test config (baseURL localhost:3001)
├── src/
│   ├── main.ts               # Entry point; exposes test functions globally
│   ├── client.ts             # Per-user isolated IndexedDB stores; fixed hook payload shapes
│   ├── relay.ts              # In-memory relay; fixed provisionIdentityKey regId handling;
│   │                         #   identity-tuple enforcement; test-only introspection;
│   │                         #   delivery hold for tamper/replay tests
│   └── security-tests.ts     # Real security test implementations (tamper/replay/wrong-id/confidentiality)
├── tests/
│   ├── helpers.ts            # Polling-based Playwright helpers
│   ├── full-flow.spec.ts     # Bidirectional exchange, relay confidentiality, content recovery, regId check
│   ├── security-tests.spec.ts # Tampering, replay, wrong-identity assertions
│   ├── persistence.spec.ts   # Browser refresh, re-init, session recovery
│   └── storage-isolation.spec.ts # Raw IndexedDB scan, per-DB keys, encryption verification
└── dist/                     # Build output (generated)
```

**Report Location**: `docs/PHASE11A_RUNTIME_POC_REPORT.md`