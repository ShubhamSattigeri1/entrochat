# E2EE API Reference

**Base Path:** `/api/v1`  
**Authentication:** Bearer token (device_token) for REST; query param for WebSocket

---

## Device Token

### Create Device Token
```http
POST /api/v1/auth/device-token
Content-Type: application/json
Authorization: Bearer <device_token>  -- Not required for initial token

{
  "user_id": "uuid",
  "device_id": 1,
  "credentials": { "display_name": "Alice" }
}
```

**Response (201):**
```json
{
  "device_token": "opaque-base64-token",
  "expires_in_seconds": 900
}
```

**Errors:** 401 Unauthenticated, 404 DeviceNotFound

---

## Device Registration

### Register Device
```http
POST /api/v1/devices/{user_id}
Authorization: Bearer <device_token>

{
  "device_id": 1,           // optional, 1-5, auto-assign if omitted
  "device_type": "web",     // web | mobile | desktop | tablet
  "encrypted_device_name_b64": "optional-base64"
}
```

**Response (201):**
```json
{
  "device_id": 1,
  "registered": true
}
```

**Errors:** 401 Unauthenticated, 409 DeviceIdConflict/DeviceLimitExceeded, 422 InvalidRegistrationId

### Remove Device
```http
DELETE /api/v1/devices/{user_id}/{device_id}
Authorization: Bearer <device_token>
```

**Response (204):** No content

**Errors:** 401 Unauthenticated, 404 DeviceNotFound

### List Devices
```http
GET /api/v1/devices/{user_id}
Authorization: Bearer <device_token>
```

**Response (200):**
```json
[
  {
    "device_id": 1,
    "device_type": "web",
    "registered": true,
    "linked": false,
    "enabled": true,
    "created_at": "2026-12-04T12:00:00Z",
    "registration_id": 12345
  }
]
```

### List Active Devices
```http
GET /api/v1/devices/{user_id}/active
Authorization: Bearer <device_token>
```

**Response (200):**
```json
[
  { "user_id": "uuid", "device_id": 1, "registration_id": 12345 }
]
```

---

## Identity Management

### Provision Identity Key
```http
POST /api/v1/identity/{user_id}/{device_id}
Authorization: Bearer <device_token>

{
  "identity": {
    "version": 1,
    "x25519_public_key": "base64",
    "ed25519_public_key": "base64"
  },
  "registration_id": 12345,
  "identity_type": "aci"
}
```

**Response (200):**
```json
{
  "provisioned": true,
  "registration_id_changed": false
}
```

**Errors:** 409 IdentityTupleMismatch, 422 InvalidRegistrationId

### Rotate Identity Key
```http
PUT /api/v1/identity/{user_id}/{device_id}
Authorization: Bearer <device_token>

{
  "identity": {
    "version": 1,
    "x25519_public_key": "base64",
    "ed25519_public_key": "base64"
  },
  "registration_id": 12345,
  "identity_type": "aci",
  "expected_current_commitment": "sha256-hex-of-current-identity"
}
```

**Response (200):**
```json
{
  "rotated": true
}
```

**Errors:** 409 IdentityRotationFailed, 422 InvalidRegistrationId/InvalidCommitment

### Get Identity Key
```http
GET /api/v1/identity/{user_id}?identity_type=aci
Authorization: Bearer <device_token>
```

**Response (200):**
```json
{
  "version": 1,
  "x25519_public_key": "base64",
  "ed25519_public_key": "base64"
}
```

---

## Prekey Management

### Upload Prekeys
```http
POST /api/v1/prekeys/{user_id}/{device_id}
Authorization: Bearer <device_token>

[
  {
    "type": "ecSignedPreKey",
    "key_id": 1,
    "public_key": "base64",
    "signature": "base64"
  },
  {
    "type": "ecPreKey",
    "key_id": 1,
    "public_key": "base64"
  },
  {
    "type": "kemLastResortPreKey",
    "key_id": 1,
    "public_key": "base64",
    "signature": "base64"
  },
  {
    "type": "kemOneTimePreKey",
    "key_id": 1,
    "public_key": "base64",
    "signature": "base64"
  }
]
```

**Response (200):**
```json
{ "uploaded": 4 }
```

**Errors:** 422 InvalidPreKeyType, InvalidPreKeySignature

### Fetch Prekey Bundle
```http
GET /api/v1/prekeys/{user_id}/{device_id}/bundle?fetcher={fetcher_user_id}
Authorization: Bearer <device_token>
```

**Response (200):**
```json
{
  "registration_id": 12345,
  "device_id": 1,
  "identity": {
    "version": 1,
    "x25519_public_key": "base64",
    "ed25519_public_key": "base64"
  },
  "ec_signed_pre_key": {
    "key_id": 1,
    "public_key": "base64",
    "signature": "base64"
  },
  "one_time_pre_keys": [
    { "key_id": 5, "public_key": "base64" }
  ],
  "kem_one_time_pre_key": {
    "key_id": 3,
    "public_key": "base64",
    "signature": "base64"
  },
  "kem_last_resort_pre_key": {
    "key_id": 1,
    "public_key": "base64",
    "signature": "base64"
  }
}
```

**Errors:** 404 PreKeyNotFound

### Get Prekey Count
```http
GET /api/v1/prekeys/{user_id}/{device_id}/count?type=ec
Authorization: Bearer <device_token>
```

**Response (200):**
```json
{ "count": 8 }
```

### Get Prekey Inventory
```http
GET /api/v1/prekeys/{user_id}/{device_id}/inventory
Authorization: Bearer <device_token>
```

**Response (200):**
```json
{
  "ec_signed_pre_key": {
    "key_id": 1,
    "created_at": "2026-12-04T12:00:00Z",
    "expires_at": "2026-12-11T12:00:00Z",
    "public_key": "base64"
  },
  "kem_last_resort_pre_key": {
    "key_id": 1,
    "created_at": "2026-12-04T12:00:00Z",
    "expires_at": "2026-12-11T12:00:00Z",
    "public_key": "base64"
  },
  "ec_one_time_pre_key_count": 8,
  "kem_one_time_pre_key_count": 3
}
```

### Clear Stale KEM Prekeys
```http
POST /api/v1/prekeys/{user_id}/{device_id}/clear-stale-kem
Authorization: Bearer <device_token>
```

**Response (200):**
```json
{ "cleared": 5 }
```

---

## Envelope Submission

### Send Envelope
```http
POST /api/v1/envelopes
Authorization: Bearer <device_token>

{
  "target_user_id": "bob-uuid",
  "target_device_id": 1,
  "sender_user_id": "alice-uuid",
  "sender_device_id": 1,
  "ciphertext": "base64-ciphertext",
  "message_type": "ciphertext",
  "delivery_class": "user-visible",
  "content_kind": "message",
  "timestamp": 1701700000000,
  "client_message_id": "uuid",
  "declared_device_ids": [1],
  "recipient_registration_id": 12345,
  "content_hint": "Resendable"
}
```

**Response (200):**
```json
{
  "message_id": "uuid",
  "server_timestamp": 1701700000000,
  "duplicate": false,
  "expires_at": 1704292000000,
  "device_set_checked": true,
  "needs_sync": false
}
```

**Errors:**
- 401 Unauthenticated/TokenExpired/TokenRevoked
- 404 RecipientNotFound/RecipientDeviceDisabled
- 409 DeviceSetMismatch/DuplicateMessageId
- 410 StaleDevice
- 413 EnvelopeTooLarge
- 422 Invalid input

### Mark Envelope Delivered
```http
POST /api/v1/envelopes/{envelope_id}/delivered
Authorization: Bearer <device_token>
```

**Response (204):** No content

---

## Envelope Pull (Reconnection Sync)

```http
GET /api/v1/envelopes/pull?since=1701700000000&device_id=1&limit=100&user_id=alice-uuid
Authorization: Bearer <device_token>
```

**Response (200):**
```json
{
  "envelopes": [
    {
      "id": "uuid",
      "server_timestamp": 1701700000000,
      "target_user_id": "alice-uuid",
      "target_device_id": 1,
      "sender_user_id": "bob-uuid",
      "sender_device_id": 1,
      "ciphertext": "base64",
      "message_type": "ciphertext",
      "delivery_class": "user-visible",
      "content_kind": "message",
      "timestamp": 1701699999000,
      "client_message_id": "uuid",
      "recipient_registration_id": 12345
    }
  ],
  "next_since": 1701700001000
}
```

---

## WebSocket Protocol

### Connection
```javascript
const ws = new WebSocket(
  `wss://host/api/v1/ws/conversations/${conv_id}?device_token=${token}`
);
```

### Client → Server Messages

#### Send Envelope
```json
{
  "type": "send_envelope",
  "envelope": { /* EnvelopeSendRequest */ }
}
```

#### Mark Delivered
```json
{
  "type": "mark_delivered",
  "envelope_id": "uuid"
}
```

### Server → Client Messages

#### Connected
```json
{
  "type": "connected",
  "conversation_id": "uuid",
  "user_id": "uuid",
  "device_id": 1
}
```

#### New Envelope
```json
{
  "type": "new_envelope",
  "envelope": {
    "id": "uuid",
    "server_timestamp": 1701700000000,
    "target_user_id": "alice-uuid",
    "target_device_id": 1,
    "sender_user_id": "bob-uuid",
    "sender_device_id": 1,
    "ciphertext": "base64",
    "message_type": "ciphertext",
    "delivery_class": "user-visible",
    "content_kind": "message",
    "timestamp": 1701699999000,
    "client_message_id": "uuid",
    "recipient_registration_id": 12345
  }
}
```

#### Envelope Ack
```json
{
  "type": "envelope_ack",
  "client_message_id": "uuid",
  "duplicate": false,
  "message_id": "uuid",
  "server_timestamp": 1701700000000
}
```

#### Connection State
```json
{
  "type": "connection_state",
  "state": "connected",
  "reason": "handshake"
}
```

#### Error
```json
{
  "type": "error",
  "code": "STALE_DEVICE",
  "detail": "Recipient registration ID mismatch"
}
```

---

## Error Codes

| Code | HTTP | Description |
|------|------|-------------|
| UNAUTHENTICATED | 401 | No valid device token |
| TOKEN_EXPIRED | 401 | Device token expired |
| TOKEN_REVOKED | 401 | Device token revoked |
| DEVICE_TOKEN_INVALID | 401 | Device token not found |
| DEVICE_NOT_FOUND | 404 | Device not registered |
| DEVICE_ALREADY_REGISTERED | 409 | Device ID already in use |
| DEVICE_LIMIT_EXCEEDED | 409 | Max 5 devices per user |
| DEVICE_ID_CONFLICT | 409 | Requested device_id taken |
| INVALID_REGISTRATION_ID | 422 | registration_id not in 1-16383 |
| IDENTITY_TUPLE_MISMATCH | 409 | Different identity for existing device |
| IDENTITY_ROTATION_FAILED | 409 | CAS commitment mismatch |
| INVALID_COMMITMENT | 422 | expectedCurrentCommitment not 32 bytes |
| PREKEY_NOT_FOUND | 404 | No prekey bundle available |
| PREKEY_EXHAUSTED | 409 | No unconsumed one-time prekeys |
| INVALID_PREKEY_SIGNATURE | 422 | Missing required signature |
| INVALID_PREKEY_TYPE | 422 | Unknown prekey type |
| STALE_DEVICE | 410 | Recipient registration_id mismatch |
| DEVICE_SET_MISMATCH | 409 | declared_device_ids != stored enabled |
| ENVELOPE_TOO_LARGE | 413 | Envelope exceeds size limit |
| DUPLICATE_MESSAGE_ID | 409 | client_message_id already exists |
| RECIPIENT_NOT_FOUND | 404 | Target user/device not found |
| RECIPIENT_DEVICE_DISABLED | 410 | Target device not enabled |
| WS_AUTH_FAILED | 1008 | WebSocket device token invalid |
| WS_PAYLOAD_TOO_LARGE | 1009 | WebSocket frame too large |
| WS_PROTOCOL_ERROR | 1002 | Invalid WebSocket message |

---

## Data Types

### IdentityKey
```typescript
{
  version: 1,
  x25519_public_key: string,  // base64, 32 bytes
  ed25519_public_key: string  // base64, 32 bytes
}
```

### PreKeyUpload
```typescript
{
  type: 'ecPreKey' | 'ecSignedPreKey' | 'kemOneTimePreKey' | 'kemLastResortPreKey',
  key_id: number,
  public_key: string,    // base64
  signature?: string     // base64, required for signed types
}
```

### Envelope
```typescript
{
  target_user_id: string,
  target_device_id: number,
  sender_user_id: string,
  sender_device_id: number,
  ciphertext: string,     // base64
  message_type: 'ciphertext' | 'prekey_bundle' | 'sender_key' | 'unidentified_sender' | 'retry_request',
  delivery_class: 'user-visible' | 'background-sync' | 'ephemeral',
  content_kind?: 'message' | 'receipt',
  timestamp: number,
  client_message_id?: string,
  declared_device_ids?: number[],
  recipient_registration_id?: number,
  content_hint?: 'Default' | 'Resendable' | 'Implicit'
}
```

### SendOptions
```typescript
{
  contentHint?: 'Default' | 'Resendable' | 'Implicit'
}
```

### SendResult
```typescript
{
  messageId: string,
  serverTimestamp: number,
  duplicate: boolean,
  expiresAt: number,
  deviceSetChecked: boolean,
  needsSync: boolean
}
```

### SafetyNumber
```typescript
{
  numeric: string,        // 60-digit, groups of 5
  emojis: string,         // 30 emojis
  hex: string,            // raw hex fingerprint
  qrData: string,         // base64 protobuf for QR
  scannable: ScannableFingerprint,
  confirmation: SafetyNumberConfirmation
}
```

---

## Rate Limits

| Endpoint | Limit |
|----------|-------|
| POST /envelopes | 30 req/min per device |
| POST /prekeys | 10 req/min per device |
| GET /prekeys/*/bundle | 20 req/min per device |
| WebSocket messages | 100 msg/min per connection |

Exceeding limits returns 429 Too Many Requests.

---

## Versioning

Current version: `v1`  
All endpoints prefixed with `/api/v1/` for future versioning.

---

*End of E2EE_API_REFERENCE.md*