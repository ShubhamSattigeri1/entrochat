# Phase 10 Protocol and Library Comparison

Research snapshot: 2026-11-29. This is a design comparison, not a security audit or claim that EntroChat implements any option.

## Candidates

| Candidate | Protocol / library fit | Strengths | Material issues for EntroChat | Recommendation |
|---|---|---|---|---|
| Signal Protocol (X3DH/PQXDH + Double Ratchet) / `@signalapp/libsignal-client` | Mature asynchronous 1:1 protocol family; current Signal library has TypeScript/Node support | Reviewed specifications; per-message ratchet; asynchronous prekeys; known protocol and library | Signal states libsignal use outside its own apps is unsupported. Published TypeScript binding targets native Node, not a standard browser React environment; GPL/AGPL licensing and platform binaries need review. No verified browser integration path for current app. | Do not select as direct browser dependency. Keep as protocol reference; reassess only if supported client platform and license/support terms change. |
| Matrix Olm/Megolm / `@matrix-org/matrix-sdk-crypto-wasm` | Rust crypto state machine with JavaScript/WASM binding for Matrix clients | Browser-oriented WASM binding; maintained Matrix SDK ecosystem; library manages protocol state rather than app inventing ratchets | Tied to Matrix device, room, event, and key-sharing semantics. Current custom FastAPI API is not Matrix homeserver protocol; adapter needs a viable way to provide required state transitions and key exchange. Guarantees depend on chosen mode/version and state persistence. | **Leading candidate for a bounded feasibility spike**, not approved for implementation until integration, support, and security-property checks pass. |
| MLS / RFC 9420 plus a browser-capable maintained implementation | IETF standards-track group messaging protocol | RFC 9420 specifies asynchronous group key establishment and targets FS and PCS; covers groups beyond simple 1:1 | Requires reliable group state, epoch commits, membership convergence, delivery/replay handling, and a maintained browser binding with suitable operational maturity. More machinery than Phase 10's initial two-person research scope. | Strong future group-chat direction; not the simplest immediate choice. Select only after naming and validating a specific supported browser implementation. |
| Web Crypto primitives used directly | Browser APIs provide primitives, not a messaging protocol | Native browser cryptographic APIs and OS/browser randomness | Does not provide authenticated asynchronous key exchange, identity verification, ratchets, replay/session semantics, or safe key lifecycle. App would have to invent/compose protocol behavior. | Reject as a standalone E2EE solution. Use only beneath an established library if that library requires it. |

## Decision rationale

EntroChat is React/TypeScript in a browser with a FastAPI/SQLite relay. Library runtime fit and a maintained, high-level protocol state machine matter as much as the protocol paper. `libsignal` is a poor direct fit because the official repository explicitly limits supported use to Signal and the current TS package is for native Node. Matrix crypto WASM is the most plausible browser client library found, but EntroChat's custom API cannot be assumed compatible with Matrix crypto's state machine. Therefore the justified outcome is a **conditional Matrix crypto WASM feasibility spike**, not an unconditional protocol commitment. No fallback should be improvised if that spike fails.

## Required comparison dimensions before final approval

The spike must give evidence for authenticated key exchange, identity/key verification, session lifecycle, authenticated message encryption, replay/reordering behavior, key rotation, device/membership change, forward secrecy, post-compromise security, key storage/recovery, browser support, WASM bundling, licensing, release cadence, security review history, and compatibility with a backend that stores/relays opaque protocol messages only.

## Sources

- [Signal X3DH specification](https://signal.org/docs/specifications/x3dh/) describes asynchronous authenticated key agreement and forward secrecy.
- [Signal Double Ratchet specification](https://signal.org/docs/specifications/doubleratchet/) describes per-message key evolution and DH ratcheting.
- [Signal libsignal README](https://github.com/signalapp/libsignal) says use outside Signal is unsupported and documents native platform bindings.
- [Matrix crypto WASM repository](https://github.com/matrix-org/matrix-sdk-crypto-wasm) and [generated API docs](https://matrix-org.github.io/matrix-sdk-crypto-wasm/).
- [Matrix Rust SDK](https://github.com/matrix-org/matrix-rust-sdk) describes `matrix-sdk-crypto` as a standalone encryption state machine for Matrix clients.
- [RFC 9420](https://www.rfc-editor.org/rfc/rfc9420.html), the IETF MLS specification.
