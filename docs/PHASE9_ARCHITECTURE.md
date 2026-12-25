# Phase 9 Messaging Architecture

## Scope and separation

Phase 9 adds a small two-participant messaging foundation. It is separate from
the camera capture, entropy, conditioning, and key-derivation modules. Messaging
does not read camera data, generate cryptographic keys, or assign camera entropy
credit.

The current prototype stores and transports plaintext messages. It does **not**
provide end-to-end encryption.

## Components and request flow

```text
React + TypeScript + Vite
  ├─ REST client: participant / conversation / history
  └─ WebSocket hook: reconnect + idempotent send retry
             │ Vite /api proxy
             ▼
FastAPI routes and WebSocket endpoint
  ├─ Pydantic input validation
  ├─ ConversationService / MessageService
  ├─ ChatRepository
  ├─ SQLAlchemy 2.0 models and session
  └─ SQLite database
             │
             └─ in-process ConnectionManager broadcasts to room sockets
```

- `src/entrochat/messaging/database.py` creates the SQLite engine, session
  scope, schema, and SQLite foreign-key enforcement.
- `models.py` defines participants, conversations, memberships, and messages.
- `repository.py` contains persistence queries; `services.py` applies membership,
  conversation, message, and duplicate-submission rules.
- `routes.py` provides REST operations; `websocket_routes.py` validates
  real-time messages; `connection_manager.py` manages in-process room sockets.
- `frontend/src/api.ts` contains REST calls. `hooks/useChatSocket.ts` handles
  connection status, reconnect backoff, queued retries, message acknowledgements,
  and server events.
- React components separate identity setup, conversation management, and chat.

## Persistence and delivery

Messages are committed to SQLite before the WebSocket manager broadcasts them.
The sender receives `message_ack`; other connected members receive
`new_message`. Each client submission has a UUID `client_message_id`. A database
unique constraint on `(conversation_id, sender_id, client_message_id)` makes
retries idempotent: a retry returns the prior acknowledgement and is not
broadcast a second time.

The WebSocket manager is process-local. Running multiple backend workers would
not share live socket state; this prototype should run as one Uvicorn worker.
Message persistence itself is shared through SQLite.

## Database

The default SQLite URL is `sqlite:///./data/entrochat_chat.db`, relative to the
backend working directory. Override it with `ENTROCHAT_CHAT_DATABASE_URL`.
Tables are created at startup with SQLAlchemy metadata. There are no migrations
yet; schema changes require a research-prototype database reset until a
migration strategy is added.

## Identity and authorization boundary

Participants choose a display name and the browser remembers the participant
record in local storage. Conversation and history operations check that the
participant exists and belongs to the conversation. WebSocket connections are
checked at connection time and each submitted message is checked again.

This is **not authentication**. A participant ID is a client-provided identifier,
not proof of a real-world identity. Do not expose this service to an untrusted
network or use it for sensitive communication. See
[PHASE9_SECURITY_LIMITATIONS.md](./PHASE9_SECURITY_LIMITATIONS.md).
