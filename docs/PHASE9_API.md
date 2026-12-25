# Phase 9 API

The development server exposes HTTP and WebSocket APIs under `/api`. Vite
proxies `/api` and WebSocket upgrades to `http://127.0.0.1:8000`.

All IDs are UUID strings. Timestamps are ISO-8601 UTC. The prototype returns
JSON errors as `{"error":{"code":"...","detail":"..."}}` for domain errors;
FastAPI request-validation failures use its standard 422 response.

## REST endpoints

### `POST /api/participants`

Create a prototype participant. Display names are trimmed and limited to 40
characters.

```json
{"display_name":"Alice"}
```

Returns `201`:

```json
{
  "id":"a-uuid",
  "display_name":"Alice",
  "created_at":"2026-11-29T00:00:00+00:00"
}
```

### `GET /api/conversations`

List available conversation IDs, creation times, and participant display names.
This list is unauthenticated in the prototype.

### `POST /api/conversations`

Create a conversation and add the supplied existing participant as its first
member.

```json
{"participant_id":"a-uuid"}
```

Returns `201` with the conversation object.

### `POST /api/conversations/{conversation_id}/join`

Add an existing participant to a conversation. Repeating the same join is
idempotent.

```json
{"participant_id":"b-uuid"}
```

### `DELETE /api/conversations/{conversation_id}/participants/{participant_id}`

Leave a conversation. The backend removes that membership and closes the
participant's active sockets for the room. Message history remains stored.
Returns `204`.

### `GET /api/conversations/{conversation_id}/messages?participant_id={uuid}&limit=100`

Return the member's most recent messages in chronological order. `limit` is
between 1 and 200. A non-member receives `403`; unknown conversations return
`404`.

Message object:

```json
{
  "id":"message-uuid",
  "conversation_id":"conversation-uuid",
  "sender_id":"participant-uuid",
  "sender_display_name":"Alice",
  "client_message_id":"client-generated-uuid",
  "content":"Hello",
  "created_at":"2026-11-29T00:01:00+00:00"
}
```

`GET /healthz` returns `{"status":"ok"}`.

## WebSocket

Connect as a conversation member:

```text
ws://127.0.0.1:8000/api/ws/conversations/{conversation_id}?participant_id={uuid}
```

The server checks conversation and membership before accepting. A failed
membership check closes with code `1008`. On connect:

```json
{
  "type":"connected",
  "conversation_id":"conversation-uuid",
  "participant_id":"participant-uuid"
}
```

Client sends:

```json
{
  "type":"send_message",
  "client_message_id":"client-generated-uuid",
  "content":"Hello"
}
```

Content must contain non-whitespace text and be at most 4,000 characters. The
WebSocket payload is capped at 20,000 UTF-8 bytes.

The sending participant receives an acknowledgement after persistence and peer
broadcast:

```json
{
  "type":"message_ack",
  "client_message_id":"client-generated-uuid",
  "duplicate":false,
  "message":{ "...": "message object" }
}
```

Other room members receive:

```json
{"type":"new_message","message":{"...":"message object"}}
```

Invalid input returns an error event and leaves the socket open:

```json
{"type":"error","code":"invalid_payload","detail":"Expected send_message ..."}
```

Other error codes include `payload_too_large`, `not_conversation_member`,
`conversation_not_found`, and `message_persistence_failed`. Re-submitting the
same client ID returns `message_ack` with `"duplicate":true` and does not
broadcast another copy.
