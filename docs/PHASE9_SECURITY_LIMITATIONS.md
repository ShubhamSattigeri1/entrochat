# Phase 9 Security Limitations

## Not end-to-end encrypted

Messages are stored as plaintext in SQLite and sent as plaintext application
payloads over the development WebSocket. The prototype has no message
encryption, key exchange, forward secrecy, device verification, or authenticated
identity. WebSocket transport does not provide end-to-end encryption. Even
HTTPS/WSS would protect only the transport hop to its TLS endpoint; it would
not make this application end-to-end encrypted.

Do not use this prototype for sensitive conversations or expose it to an
untrusted network. The development server binds to loopback by default in the
documented command. Production deployment, TLS termination, authentication,
authorization hardening, abuse controls, backups, and secure key management are
out of scope.

## Prototype identity and authorization

Participants are created by display name; their IDs are stored in browser local
storage and sent by the client. The backend checks that participant records
exist and are members of the requested conversation, but a UUID is not proof of
identity. There are no credentials, authenticated sessions, or access tokens.
Anyone who obtains a participant ID may impersonate it. Available conversation
IDs and member names are listed without authentication. Treat the API as a
single-operator local research prototype.

Membership checks are still applied to conversation join, message history,
WebSocket establishment, and each persisted message. Leaving removes membership
and closes that participant's active in-process sockets. These checks are
authorization consistency checks, not identity authentication.

## Data, availability, and abuse

- Messages persist in a local SQLite file in plaintext. File-system access is
  therefore equivalent to access to the conversation history.
- Message content is limited to 4,000 characters and WebSocket input payloads
  to 20,000 UTF-8 bytes. There are no rate limits, quotas, spam controls,
  moderation tools, or retention policy.
- Conversation listing and participant names are visible to anyone able to
  reach this API.
- The WebSocket manager stores connections in one process. It is not a
  distributed broker and does not support multiple worker processes.
- Schema creation is automatic but migrations, encrypted backups, and database
  lifecycle management are not implemented.
- The browser stores a participant ID in local storage. Same-origin script
  compromise can read or alter it.

## Cryptographic boundary

Messaging has no dependency on EntroChat's camera pipeline or key derivation.
Camera data is not used for message encryption, keys, or random numbers.
Python's OS-backed `secrets` remains the trusted randomness source elsewhere
in the research project. No cryptographic security, end-to-end encryption, or
camera entropy claim is made by this phase.
