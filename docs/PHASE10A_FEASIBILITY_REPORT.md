# Phase 10A Feasibility Report

Status: investigation complete. No E2EE implementation or dependency installation was performed.

## Decision

**NO-GO for direct integration of `@matrix-org/matrix-sdk-crypto-wasm` with the current FastAPI relay.** The upstream binding describes `OlmMachine` as a no-network-I/O Matrix crypto state machine. It requires Matrix client-server requests and responses/events to drive its lifecycle. EntroChat provides neither those APIs nor those event semantics. A meaningful two-browser test would require implementing a Matrix server subset, which is explicitly outside scope. Investigate adopting a Matrix-compatible homeserver and supported client stack, or evaluate a different maintained browser protocol implementation designed for an application-specific relay.

The safe demonstration was not attempted after this blocker was established from the library documentation. No Phase 7/8 or Phase 9 source/test changes were made. E2EE is not implemented.

## Library and environment

- Package: `@matrix-org/matrix-sdk-crypto-wasm`; latest stable observed from upstream releases as of 2026-11-29: **18.9.0**. Upstream `matrix-js-sdk` development manifest also pins 18.9.0.
- License: **Apache-2.0**, per upstream repository.
- npm registry integrity for `18.9.0`: `sha512-NtLzNDTEfNASBjNCTGZHuk7N0jrQhS6Zx2CM857rCHZYYh/rpbKGQNrJ7azktm4S1P5Jy3WU3nwJTGohGw26qQ==` (queried directly with `npm view`). This is the registry SRI value, not an independently downloaded-and-hashed tarball verification.
- `npm view` reported no `dependencies` field for the published package (no required npm runtime dependencies). The WASM contains Rust code; upstream source manifest names Matrix Rust SDK crypto and IndexedDB crates, wasm-bindgen, serde, and futures among build/runtime dependencies. A complete transitive Rust license inventory was not generated.
- Frontend: React 19.3.1, TypeScript ~7.0.2, Vite 8.4.0, ES modules, ES2023 + DOM. Vite proxies `/api` and WebSockets. No explicit browser target list is configured.
- Upstream says Web usage must call `initAsync()` first; web entrypoints fetch WASM; the basic `OlmMachine.initialize()` example uses memory and recommends IndexedDB for persistence. The Rust SDK IndexedDB store docs expose `open_with_passphrase`, but an actual Vite app configuration through this binding was not exercised. Secure-context/browser compatibility and browser storage lifecycle were not tested.

## Existing architecture

Phase 9 uses unauthenticated UUID participants, SQLite membership/message rows, REST participant/conversation/history routes, and WebSocket `send_message`/`new_message`/`message_ack`. The `content` field is validated and persisted as plaintext. Membership checks are authorization consistency checks, not identity authentication. The Vite proxy is not a Matrix client-server API.

## Baseline snapshot

No source files were changed for these checks.

- Frontend tests: **7 passed** (3 files).
- Frontend production build: passed (TypeScript build and Vite build).
- Frontend lint: passed.
- Backend full suite: **61 passed, 27 setup errors**. The errors stem from `PermissionError` when pytest scans `C:\Users\Admin\AppData\Local\Temp\pytest-of-Admin` for tests using `tmp_path`. A first pytest executable invocation also failed collection because it did not honor the project import path. Therefore a clean 88-test baseline was not established here.
- Phase 7/8 files and Phase 9 source/tests were untouched.

## Integration and demonstration

No browser integration or two-client crypto demo was run. The compatibility gate fails first: two `OlmMachine` instances do not establish a Matrix room/session over an arbitrary relay. Required flows include key upload/query/claim, device-list changes, to-device delivery, room membership/state, encrypted room events, sync/event processing, and verification-message routing. Inventing a subset would not test correct Matrix state-machine use.

## Security and lifecycle

No property was tested in an EntroChat integration. Device identity verification, substitution resistance, authenticated key exchange, FS/PCS for a selected profile, replay/reordering, rotation/removal, rollback, recovery, and browser compromise handling remain unverified for this architecture. See the security assessment.

## Estimated architectural change

A compatible route is to adopt a Matrix homeserver and use a supported Matrix client stack/API for sync, rooms, devices, keys, verification, and encrypted events. Keeping FastAPI would require substantial Matrix client-server protocol support and is not recommended as a relay adapter project. Alternatively, assess another maintained browser library whose documented high-level protocol and server contract match this application.

## Evidence

- [Upstream WASM binding README](https://github.com/matrix-org/matrix-sdk-crypto-wasm)
- [Upstream releases](https://github.com/matrix-org/matrix-sdk-crypto-wasm/releases)
- [Upstream package source manifest](https://github.com/matrix-org/matrix-sdk-crypto-wasm/blob/main/Cargo.toml)
- [Matrix Rust SDK encryption overview](https://matrix-org.github.io/matrix-rust-sdk/matrix_sdk/encryption/index.html)
- [Matrix Rust SDK overview and license](https://github.com/matrix-org/matrix-rust-sdk)

