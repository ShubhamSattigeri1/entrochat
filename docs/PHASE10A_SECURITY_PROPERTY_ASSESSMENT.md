# Phase 10A Security Property Assessment

Scope: documentary assessment of `@matrix-org/matrix-sdk-crypto-wasm` for EntroChat's existing FastAPI/SQLite relay. No package was installed and no cryptographic behavior was exercised. No property below is verified in an EntroChat integration.

| Property / lifecycle | Evidence available | Result for EntroChat |
|---|---|---|
| Device identity | SDK has Matrix user/device identifiers and device-scoped crypto state; app has unauthenticated participant UUIDs | Unverified; UUID/display name do not authenticate a person or bind a device |
| Device verification | Binding provides Matrix verification APIs as part of Matrix client workflows | Unverified; app has no verification transport, device list, or UX |
| Public-key substitution | Requires correctly processed Matrix device identity/signatures and verification | Unverified; a server-controlled directory can substitute keys without authenticated comparison |
| Authenticated key exchange | Olm and Megolm are Matrix crypto mechanisms in the SDK | Unverified here; key upload/query/claim and event flows are absent |
| Forward secrecy (FS) | Depends on exact Matrix profile, session lifecycle, event delivery, and persistence | No selected profile or EntroChat evidence |
| Post-compromise security (PCS) | Depends on protocol/session evolution and correct client processing | No selected profile or EntroChat evidence |
| Replay/reordering | Requires protocol event processing, cryptographic state, and delivery semantics | Unverified; current idempotency key is not cryptographic replay protection |
| Rotation/device removal | Matrix device and room-key lifecycle is driven by Matrix state/events | Unverified; current leave operation removes membership/socket only |
| IndexedDB at rest | Upstream recommends IndexedDB; browser store API supports persistent configuration | Not tested; does not protect against hostile same-origin scripts, profile access, or rollback |
| Passphrase | Rust SDK `IndexeddbCryptoStore` API documents `open_with_passphrase`; binding-to-app setup not exercised | Not tested; exact binding configuration, UX, recovery, and deployment were not reviewed |
| State rollback | Browser state may be restored or rolled back by user/browser/profile attacker | No freshness or anti-rollback mechanism designed/tested for this app |
| Browser compromise/XSS | WASM does not isolate secrets from same-origin JavaScript or compromised runtime | Hostile script can observe plaintext or invoke crypto operations |
| Recovery/loss | Broader Matrix client-server ecosystem has backup/recovery workflows | Not designed here; local state loss may make history unavailable absent explicit recovery |
| Backend confidentiality | Current backend stores plaintext and returns it over history/WebSocket | No E2EE today; opaque relay alone would not solve protocol compatibility or identity trust |

## Assessment

This package is not a generic channel API. Without Matrix client-server key/event/sync behavior, its device verification, substitution resistance, FS/PCS, replay/reordering, rotation, and recovery properties cannot be validated for EntroChat. Do not claim those properties for this proposed integration.

IndexedDB is a plausible persistence mechanism, but same-origin script compromise, browser profile theft, state rollback, local backup, and recovery remain separate risks. The current backend receives plaintext and must continue to be described as a plaintext relay unless a separately reviewed client-side system is implemented.

Recommendation: **NO-GO** for direct WASM integration with the current FastAPI relay. Investigate a Matrix-compatible server/client architecture or a maintained browser library whose documented protocol fits an application relay.

References: [WASM binding README](https://github.com/matrix-org/matrix-sdk-crypto-wasm), [Matrix Rust SDK encryption overview](https://matrix-org.github.io/matrix-rust-sdk/matrix_sdk/encryption/index.html), [Matrix Rust SDK](https://github.com/matrix-org/matrix-rust-sdk).

