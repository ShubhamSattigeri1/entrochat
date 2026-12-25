# Phase 10 Cryptographic Design Proposal

Status: architecture recommendation only. Phase 9 is not E2EE. No cryptographic implementation or dependency is added by this document.

## Recommendation

For the current React/TypeScript browser client, investigate the Matrix Rust SDK crypto WASM binding (`@matrix-org/matrix-sdk-crypto-wasm`) as the leading library candidate. It exposes a Rust crypto state machine in WebAssembly for JavaScript clients and implements Matrix's established Olm/Megolm encryption model. This avoids implementing a protocol in application code. The library is designed around Matrix semantics, however; it is not a generic drop-in encryption box for EntroChat's custom FastAPI endpoints. **A time-boxed integration and supportability spike is a decision gate before any crypto implementation.** If it cannot safely operate without unsafe custom protocol/state machinery, stop and choose a supported ecosystem or defer E2EE.

Do not select `@signalapp/libsignal-client` for this browser client: Signal says use outside official Signal apps is unsupported, and its Node TypeScript binding is not a browser-native package. Do not use abandoned legacy Signal JavaScript bindings. Signal's Double Ratchet and X3DH/PQXDH specifications remain useful comparison references, not an endorsement of implementing them in-house.

## Proposed high-level architecture

```text
React UI (plaintext only at render/edit boundary)
  -> CryptoAdapter (browser WASM state machine; opaque handles/state)
  -> API/socket adapter (versioned ciphertext envelope)
  -> FastAPI membership + size/schema validation + opaque persistence/relay
  -> SQLite (ciphertext envelope and routing metadata only)
```

Client crypto responsibilities: create and persist device identity, establish/verify peer device identity, initialize protocol sessions, encrypt before socket submission, decrypt only after protocol verification, maintain replay/session state, display verification/key-change state, and handle state backup/restore policy. The crypto adapter must not expose raw private key bytes to application networking code.

Backend responsibilities: retain authorization consistency checks; relay and store opaque protocol messages and required public key material; enforce size/version limits and idempotent delivery; expose ciphertext history. It may publish public keys/prekeys only if library integration requires it, but it must not generate, hold, or escrow client private material. No server-side decrypt, plaintext indexing, previews, or fallback path.

## Protocol properties to validate in the spike

The Matrix crypto implementation combines Olm pairwise sessions and Megolm group-room sessions. It supports authenticated cryptographic messages and session evolution, but its precise FS/PCS and replay guarantees depend on protocol version, room/session behavior, state persistence, and correct use. The selected binding must document the exact guarantees and support web-worker/browser persistence. The Phase 10 threat model requires explicit testing of:

- Authenticated key exchange and device/key binding, including what key directory can be maliciously changed by the relay.
- Manual fingerprint/QR verification and prominent detection of identity-key changes.
- Authenticated encryption and rejection of tampered ciphertext.
- Duplicate, delayed, reordered, and replayed messages across reconnects and client restarts.
- Key/session rotation, device removal, conversation membership changes, recovery, and state rollback.
- Whether forward secrecy and post-compromise security apply to the chosen direct-message profile, how quickly ratchets heal, and effects of retained backups.
- Safe persistence of protocol state and transactional update behavior when encryption/decryption or DB persistence fails.

Do not describe these properties as provided until verified against the exact selected library/version and tested end to end.

## Key lifecycle proposal

1. Generate keys only within the client library using the OS/browser cryptographic random source (`crypto.getRandomValues` through a maintained library/runtime). Never derive them from camera imagery, Phase 7 conditioning, user display names, or ordinary `Math.random`.
2. Create a device-scoped cryptographic identity distinct from the current participant UUID. Publish only public identity/prekey data required by the protocol.
3. Bind identity to a human-facing verification ceremony. For this prototype, out-of-band fingerprint comparison is the baseline; backend directory results remain untrusted until verified.
4. Establish per-peer sessions using protocol APIs. Encrypt every message on the sender before network submission. Decrypt on recipients only after protocol authentication succeeds.
5. Persist only protocol state required by the library in browser storage, with a documented at-rest exposure model. Prefer non-extractable browser key storage where supported, but do not represent it as protection from same-origin script compromise. Define clear-on-logout, device loss, and backup behavior before implementation.
6. Handle identity key changes as a security event; pause or clearly mark sending until the user re-verifies. Membership removal must prevent future delivery/session use where the protocol supports it, but cannot erase previously received data.
7. Use library-defined rotation and deletion semantics. Never roll keys manually or invent nonce, KDF, serialization, replay, or ratchet rules.

## Wire and persistence changes

Current Phase 9 `MessageSend` is `{type, client_message_id, content}`; `content` reaches `MessageService.create`, `Message.content`, and `message_payload.content`, then both WebSocket peers and history. Replace the application plaintext field with a strict, versioned ciphertext envelope, e.g. protocol identifier/version, opaque event bytes/base64, and library-required routing/header fields. Exact fields must come from the chosen library and protocol format; the example is not a cryptographic format. Preserve client message ID idempotency but bind duplicate submissions to envelope digest so reusing an ID with different ciphertext is rejected.

The `Message.content` column and REST `MessageRead.content` must become opaque envelope storage. Remove plaintext sender-name enrichment from message-level crypto assumptions; sender/conversation/time metadata may remain visible. Add schema migration rather than silently reinterpreting old plaintext rows. Legacy plaintext histories require an explicit transition policy (e.g. clearly marked legacy messages, unavailable in encrypted-only conversations); never pass old plaintext through an E2EE label.

WebSocket `send_message`, `new_message`, and `message_ack` should carry the same opaque envelope. History returns those envelopes. Backend checks continue using the socket's participant and conversation IDs and should verify that submitted protocol sender/device identifiers match authorized registration where feasible. The participant UUID itself remains unauthenticated until identity authentication is solved.

## Browser and storage constraints

The library must support the actual target browsers, bundled WASM, secure context requirements, and current Vite build. Threat-model browser storage against XSS, malicious dependency/update, profile access, and rollback. Restrict content security policy and dependency supply chain in later implementation. Do not persist plaintext drafts or decrypted caches unless explicitly justified. This prototype does not promise protection against a compromised browser or endpoint.

## Known limitations

- Identity verification remains a human/process dependency; a compromised client or malicious first-contact key directory can still impersonate.
- Backend continues to observe who talks to whom, membership, timestamps, message sizes, and delivery patterns.
- E2EE does not prevent denial of service, deletion, traffic analysis, screenshots, recipient disclosure, or compromised endpoints.
- Matrix crypto WASM binds EntroChat to Matrix protocol concepts; custom backend compatibility and interoperability need validation.
- Multi-device, recovery, encrypted backups, group lifecycle, attachment encryption, metadata hiding, and production-grade authentication are not in initial scope.
- Forward secrecy and post-compromise security remain **unconfirmed for the selected application profile** until spike evidence and end-to-end tests exist.

## Research references

- [Matrix Rust SDK crypto WASM](https://github.com/matrix-org/matrix-sdk-crypto-wasm) and [API documentation](https://matrix-org.github.io/matrix-sdk-crypto-wasm/).
- [Matrix Rust SDK crypto module](https://github.com/matrix-org/matrix-rust-sdk), described as a standalone encryption state machine for Matrix clients.
- [Signal X3DH specification](https://signal.org/docs/specifications/x3dh/) and [Double Ratchet specification](https://signal.org/docs/specifications/doubleratchet/).
- [Signal libsignal repository](https://github.com/signalapp/libsignal), whose README says use outside Signal is unsupported.
- [MLS RFC 9420](https://www.rfc-editor.org/rfc/rfc9420.html), an IETF Standards Track asynchronous group key establishment protocol with stated FS and PCS goals.
