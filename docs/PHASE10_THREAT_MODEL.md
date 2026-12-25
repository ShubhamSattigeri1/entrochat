# Phase 10 Threat Model

Status: design proposal; no E2EE implementation exists. Phase 9 remains plaintext messaging.

## Scope and security objective

Phase 10 proposes client-side encryption for EntroChat's one-to-one research chats. The backend should receive, relay, and persist ciphertext and public protocol data only. Only participating clients should be able to decrypt message bodies. This is not a production security claim.

Out of scope for the first research increment: group conversations, attachments, multi-device synchronization, contact discovery, sealed sender/metadata hiding, encrypted search, recovery, and production operation.

## Assets

- Message plaintext, drafts, decrypted history, and notifications.
- Device identity private keys, ratchet/session state, and backup/recovery secrets.
- Authenticated association between a participant and a cryptographic identity.
- Public identity keys, prekeys, ciphertext, conversation membership, and delivery metadata.
- Phase 7 and Phase 8 research data and safeguards. Camera frames/residuals are not cryptographic key material.

## Trust boundaries

1. **React browser client / device boundary:** plaintext and private cryptographic state exist here during use. Browser storage is exposed to same-origin script compromise and local device compromise. A malicious client update can steal plaintext or keys.
2. **Network boundary:** browser-to-FastAPI traffic crosses an untrusted network. WSS/TLS is still required for transport protection, availability, and metadata protection in transit; it does not replace E2EE.
3. **FastAPI backend boundary:** treated as an untrusted relay/storage service for message confidentiality. It may validate participant membership and ciphertext envelope shape, but must not receive private keys, shared secrets, plaintext, or decryption capability.
4. **SQLite boundary:** currently stores plaintext. The target schema stores ciphertext, protocol envelope, sender/conversation identifiers, timestamps, and idempotency metadata only.
5. **Identity and key discovery boundary:** current participant UUIDs and display names are unauthenticated. A key directory controlled by the backend can substitute public keys unless clients verify fingerprints or a separately trusted mechanism authenticates them.
6. **Phase 7/8 boundary:** the experimental camera pipeline remains separate from messaging key generation. OS CSPRNG remains authoritative; camera-derived entropy must never enter protocol key material.

## Attacker capabilities considered

- A passive network observer, and an active network attacker able to delay, replay, reorder, or drop traffic.
- A curious or compromised relay/database operator who reads, changes, replays, or withholds stored and live records and can return substituted public-key bundles.
- A conversation participant attempting to submit malformed ciphertext or claim another participant's ID under the current unauthenticated prototype model.
- A former member who retains ciphertext and any keys already obtained; removing membership cannot revoke plaintext already decrypted or securely erase a hostile member's copies.
- A database thief who can read message records but has no client keys.
- A local attacker or injected same-origin script, which can access rendered plaintext and likely client-held keys. E2EE does not defend a compromised endpoint.

## Desired protections and residual risks

| Property | Design target | Residual limitation |
|---|---|---|
| Confidentiality | Authenticated client-side encryption; server stores ciphertext only | Endpoint compromise, screenshots, plaintext notifications, malicious client code |
| Integrity/authentication | Protocol-authenticated ciphertext and transcript | No identity assurance until fingerprints are independently verified |
| Replay/reordering | Protocol message counters/epochs and replay state; relay idempotency remains separate | Backend can still deny service or suppress messages |
| Forward secrecy | Use a protocol/library session mechanism with documented FS and safely delete old state | Local backups, crashes, retained device state, or compromised endpoint can weaken it |
| Post-compromise security | Only claim if selected protocol ratchets and a future uncompromised update occurs | Compromise can persist until healing update; must be verified for chosen profile |
| Metadata privacy | Not a Phase 10 goal | Backend sees participant IDs, membership, timing, message size, and traffic patterns |
| Availability | Existing persistence/retry behavior retained where safe | Relay can drop, delay, reorder, or corrupt opaque messages |

## Identity and authorization assumptions

Conversation membership currently validates participant records and membership for history, socket connection, and each send. This is useful authorization consistency but not authentication: clients choose participant IDs and no credentials prove their ownership. Display names and the public conversation list are visible. Phase 10 must preserve membership checks while adding cryptographic device identities, authenticated key binding, and an explicit verification UI. Fingerprint comparison out of band is the minimum research-prototype trust establishment. A server-hosted directory alone is vulnerable to key substitution.

## Security invariants before E2EE claims

- Private identity keys, prekey private material, session secrets, and plaintext never cross into FastAPI or SQLite.
- Encrypt and decrypt occur in client code using the selected reviewed protocol implementation.
- API history and WebSocket relay expose only ciphertext envelopes after migration; no plaintext compatibility fallback is silently enabled.
- Authentication failures, unknown keys, replayed records, unsupported versions, and malformed envelopes fail closed and do not render plaintext.
- Tests inspect WebSocket frames, HTTP history, SQLite rows, and logs to show that a unique plaintext marker is absent.
- UI identifies unverified identities and key changes; the prototype does not imply verification from a display name or UUID.
- E2EE is not claimed until Alice and Bob demonstrate client encryption, relay-only ciphertext, and successful client decryption in an integration test.

## Existing safeguards retained

Phase 7's `PythonSecretsRandomSource` / OS-backed randomness remains the trusted source where the protocol implementation uses platform randomness. Phase 7/8 health checks, conditioner, entropy accounting, camera capture, and reports remain unchanged and are not repurposed for encryption. Existing Phase 9 authorization and payload limits remain and should be extended for ciphertext envelope limits rather than removed.
