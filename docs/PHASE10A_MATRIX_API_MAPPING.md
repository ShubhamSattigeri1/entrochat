# Phase 10A Matrix API Mapping

The WASM binding is a cryptographic state machine without network I/O. It does not adapt EntroChat's WebSocket messages into Matrix client-server operations. Its `OlmMachine.outgoingRequests()` yields Matrix request types; the caller sends them to a Matrix server and passes each response to `markRequestAsSent(request_id, request_type, response)`. Sync/event processing likewise has to deliver protocol inputs to the machine.

| Operation / behavior | Existing FastAPI support | Classification for integration |
|---|---|---|
| Device-key upload | None | Requires Matrix protocol/server endpoint and response handling |
| Device-key query | None | Requires Matrix protocol/server endpoint, device-list handling, and response processing |
| One-time-key upload | None | Requires Matrix protocol/server endpoint and response handling |
| One-time-key claim | None | `getMissingSessions()` can create the documented request; fulfilling it requires Matrix server semantics and feeding response back |
| Device-list changes | None | Requires Matrix sync/device-list protocol and processing |
| To-device messages | Room WebSocket broadcast only | Requires Matrix event types, device routing, delivery, and sync; room broadcast is not equivalent |
| Room membership | UUID membership rows | Requires Matrix room membership/state events and rules; current membership is not equivalent |
| Room state | None | Requires Matrix room-state protocol/events |
| Encrypted room events | Plaintext `content` persisted and relayed | Requires Matrix room event format and state. Opaque storage by itself is not a safe adaptation |
| Sync responses and received events | None | Requires Matrix sync and client-side event ingestion/state processing |
| Key verification messages | None | Requires Matrix verification protocol messages and to-device routing/state |
| Olm/Megolm operations | None | Library provides state-machine operations; safe use depends on Matrix client-server lifecycle above |
| Authentication and identity binding | Client-provided UUID, no credentials | Requires separate identity and verification design; Matrix user IDs alone do not prove a human identity |

The low-level cryptographic methods are library-handled. A hypothetical bespoke implementation of key-directory, claim races, event delivery, sync, verification routing, or room-state rules would be custom protocol/server implementation and is not acceptable for this spike. No safe adapter-only path is documented for the present FastAPI API.

Existing participant/conversation membership, bounded WebSocket payloads, persistence, history, and in-process broadcast remain useful generic app functions, but do not provide key discovery/claim, to-device transport, device lists, room state, or sync. An arbitrary ciphertext envelope is insufficient: the state machine needs protocol inputs and outputs across its lifecycle. No adapter or two-client demo was attempted.

Primary API evidence:

- [WASM OlmMachine API](https://matrix-org.github.io/matrix-sdk-crypto-wasm/classes/OlmMachine.html): outgoing request types include key upload/query/claim, to-device, room-message, and backup requests; responses must be passed to `markRequestAsSent`.
- [OlmMachine API (Rust SDK)](https://matrix-org.github.io/matrix-rust-sdk/matrix_sdk_crypto/struct.OlmMachine.html): missing sessions result in key-claim requests; room-key sharing emits to-device requests; room-event decryption consumes encrypted room events.
- [Crypto tutorial](https://matrix-org.github.io/matrix-rust-sdk/matrix_sdk_crypto/tutorial/index.html): establishes sessions from claimed one-time keys, shares room keys via to-device requests, and sends responses back to state machine.
- [IndexedDB store API](https://matrix-org.github.io/matrix-rust-sdk/matrix_sdk_indexeddb/struct.IndexeddbCryptoStore.html): persistent crypto store and passphrase opening are documented at Rust SDK layer.
