# Phase 11B.1 — API Contract: SDK Relay Interface to FastAPI Mapping

**Date:** 2026-12-03  
**Status:** Design complete. No implementation performed.  
**Source:** `@open-e2ee/signal-protocol-sdk@15.0.0` `SignalProtocolRelayServer` interface (819 lines in `dist/remote/signal-relay/types.d.ts`)

---

## 1. Complete Interface Mapping

| # | SDK Operation | FastAPI Endpoint | Method | Auth | DB Operation | Notes |
|---|---------------|------------------|--------|------|--------------|-------|
| **DEVICE REGISTRY** |
| 1 | `registerDevice(userId, device)` | `POST /api/v1/devices/{user_id}` | POST | Device Token | INSERT devices | Client proposes deviceId (1-5); returns assigned deviceId |
| 2 | `removeDevice(userId, deviceId)` | `DELETE /api/v1/devices/{user_id}/{device_id}` | DELETE | Device Token | UPDATE devices.enabled=FALSE | Soft delete; keeps for 30 days |
| 3 | `getDevices(userId)` | `GET /api/v1/devices/{user_id}` | GET | Device Token | SELECT devices | Returns all devices with registrationId |
| 4 | `getActiveDevices(userId)` | `GET /api/v1/devices/{user_id}/active` | GET | Device Token | SELECT devices WHERE enabled=TRUE | For fan-out routing |
| **IDENTITY MANAGEMENT** |
| 5 | `provisionIdentityKey(request)` | `POST /api/v1/identity/{user_id}/{device_id}` | POST | Device Token | INSERT/UPDATE devices.identity_key_b64, registration_id | Enforces SDK tuple contract |
| 6 | `rotateIdentityKey(request)` | `PUT /api/v1/identity/{user_id}/{device_id}` | PUT | Device Token | UPDATE devices.identity_key_b64, registration_id | CAS with expectedCurrentCommitment |
| 7 | `getIdentityKey(userId, identityType?)` | `GET /api/v1/identity/{user_id}` | GET | Device Token | SELECT devices.identity_key_b64 | Returns primary device (device_id=1) |
| **PREKEY MANAGEMENT** |
| 8 | `uploadPreKeys(userId, deviceId, keys[], identityType?)` | `POST /api/v1/prekeys/{user_id}/{device_id}` | POST | Device Token | INSERT prekeys (batch) | Validates key types, signatures |
| 9 | `fetchPreKeyBundle(userId, deviceId, fetcherUserId?, identityType?)` | `GET /api/v1/prekeys/{user_id}/{device_id}/bundle?fetcher={fetcherUserId}` | GET | Device Token | Atomic SELECT+UPDATE (consume one-time) | Returns PreKeyBundle with consumed one-time keys |
| 10 | `getPreKeyCount(userId, deviceId, type, identityType?)` | `GET /api/v1/prekeys/{user_id}/{device_id}/count?type={ec\|kem}` | GET | Device Token | COUNT prekeys WHERE consumed=FALSE | |
| 11 | `getPreKeyInventory(userId, deviceId, identityType?)` | `GET /api/v1/prekeys/{user_id}/{device_id}/inventory` | GET | Device Token | SELECT signed + last-resort + counts | For `publishPlannedPreKeys` |
| 12 | `clearStaleKemPreKeys(userId, deviceId, identityType?)` | `POST /api/v1/prekeys/{user_id}/{device_id}/clear-stale-kem` | POST | Device Token | DELETE prekeys WHERE key_type LIKE 'kem%' AND consumed=TRUE | |
| 13 | `publishPlannedPreKeys(userId, deviceId, plan, identityType?)` | `POST /api/v1/prekeys/{user_id}/{device_id}/planned` | POST | Device Token | Calls client plan, then uploadPreKeys | Client provides plan result |
| **ENVELOPE DELIVERY** |
| 14 | `send(envelope)` | `POST /api/v1/envelopes` | POST | Device Token | INSERT envelopes + messages | Validates device-set, registrationId, idempotency |
| 15 | `subscribe(userId, deviceId, onEnvelope)` | `WS /api/ws/conversations/{conv_id}?device_token={token}` | WS | Device Token (handshake) | Persistent connection | Pushes envelopes for subscribed device |
| 16 | `markDelivered(envelopeId)` | `POST /api/v1/envelopes/{envelope_id}/delivered` | POST | Device Token | UPDATE envelopes.status='acknowledged' | Idempotent |
| **DEVICE-SET COMPARISON** |
| 17 | (embedded in `send`) | Middleware on `POST /api/v1/envelopes` | — | — | Compare `declaredDeviceIds` vs stored enabled devices | Returns `409 DEVICE_SET_MISMATCH` |
| **CONNECTION STATE** |
| 18 | `relayConnectionState` | `GET /api/v1/relay/state` | GET | Device Token | Return connection state | For SDK subscription |
| 19 | `subscribeRelayConnectionState(listener)` | WS connection state events | WS | — | Broadcast on connect/disconnect | `connected`/`reconnecting`/`stopped` |
| **GROUP / SEALED SENDER** |
| 20-28 | Group operations | Not implemented for 1:1 MVP | — | — | — | `groupServer?: GroupServer` optional |
| 29-30 | Sealed sender | Not implemented for 1:1 MVP | — | — | — | Optional |

---

## 2. Request/Response Schemas

### 2.1 Device Registration

```typescript
// POST /api/v1/devices/{user_id}
interface DeviceRegistrationRequest {
  deviceId?: number;           // 1-5, optional (auto-assign if omitted)
  deviceType?: 'web' | 'mobile' | 'desktop' | 'tablet';
  encryptedDeviceNameB64?: string;  // Optional, AES-256-CTR + HMAC
}

interface DeviceRegistrationResponse {
  deviceId: number;
  registered: boolean;
}
```

### 2.2 Device List

```typescript
// GET /api/v1/devices/{user_id}
interface DeviceInfoResponse {
  deviceId: number;
  deviceType: 'web' | 'mobile' | 'desktop' | 'tablet';
  registered: boolean;
  linked: boolean;
  enabled: boolean;
  createdAt: string;           // ISO 8601
  registrationId: number;
}

// GET /api/v1/devices/{user_id}/active
interface ActiveDeviceResponse {
  userId: string;
  deviceId: number;
  registrationId: number;
}
```

### 2.3 Identity Provisioning

```typescript
// POST /api/v1/identity/{user_id}/{device_id}
interface IdentityProvisioningRequest {
  identity: {
    version: 1;
    x25519PublicKey: string;   // base64
    ed25519PublicKey: string;  // base64
  };
  registrationId: number;      // 1-16383
  identityType?: 'aci' | 'pni'; // default 'aci'
}

interface IdentityProvisioningResponse {
  provisioned: boolean;
  registrationIdChanged?: boolean;  // true if reinstall with new registrationId
}

// PUT /api/v1/identity/{user_id}/{device_id}
interface IdentityRotationRequest {
  identity: {
    version: 1;
    x25519PublicKey: string;
    ed25519PublicKey: string;
  };
  registrationId: number;
  identityType?: 'aci' | 'pni';
  expectedCurrentCommitment: string;  // base64, 32 bytes SHA-256
}

interface IdentityRotationResponse {
  rotated: boolean;
}
```

### 2.4 Prekey Upload

```typescript
// POST /api/v1/prekeys/{user_id}/{device_id}
interface PreKeyUpload {
  type: 'ecPreKey' | 'ecSignedPreKey' | 'kemOneTimePreKey' | 'kemLastResortPreKey';
  keyId: number;
  publicKey: string;           // base64
  signature?: string;          // base64, required for signed prekeys
}

interface PreKeyUploadResponse {
  uploaded: number;
}
```

### 2.5 Prekey Bundle Fetch

```typescript
// GET /api/v1/prekeys/{user_id}/{device_id}/bundle?fetcher={fetcherUserId}
interface PreKeyBundleResponse {
  registrationId: number;
  deviceId: number;
  identity: {
    version: 1;
    x25519PublicKey: string;
    ed25519PublicKey: string;
  };
  ecSignedPreKey: {
    keyId: number;
    publicKey: string;
    signature: string;
  } | null;
  oneTimePreKeys: Array<{
    keyId: number;
    publicKey: string;
  }>;
  kemOneTimePreKey: {
    keyId: number;
    publicKey: string;
    signature: string;
  } | null;
  kemLastResortPreKey: {
    keyId: number;
    publicKey: string;
    signature: string;
  } | null;
}
```

### 2.6 Prekey Inventory

```typescript
// GET /api/v1/prekeys/{user_id}/{device_id}/inventory
interface PreKeyInventoryResponse {
  ecSignedPreKey: {
    keyId: number;
    createdAt: string;
    expiresAt: string;
    publicKey: string;
  } | null;
  kemLastResortPreKey: {
    keyId: number;
    createdAt: string;
    expiresAt: string;
    publicKey: string;
  } | null;
  ecOneTimePreKeyCount: number;
  kemOneTimePreKeyCount: number;
}
```

### 2.7 Envelope Submission

```typescript
// POST /api/v1/envelopes
interface EnvelopeSendRequest {
  targetUserId: string;
  targetDeviceId: number;
  senderUserId: string;
  senderDeviceId: number;
  ciphertext: string;           // base64
  messageType: 'ciphertext' | 'prekey_bundle' | 'sender_key' | 'unidentified_sender' | 'retry_request';
  deliveryClass: 'user-visible' | 'background-sync' | 'ephemeral';
  contentKind?: 'message' | 'receipt';
  timestamp: number;            // client timestamp (ms since epoch)
  clientMessageId?: string;     // UUID for idempotency
  operationEpochMilliseconds?: number;
  declaredDeviceIds?: number[]; // Sorted array of enabled device IDs
  recipientRegistrationId?: number;
  contentHint?: 'Default' | 'Resendable' | 'Implicit';
}

interface EnvelopeSendResponse {
  messageId: string;            // Server-assigned UUID
  serverTimestamp: number;      // ms since epoch
  duplicate: boolean;
  expiresAt: number;
  deviceSetChecked: boolean;
  needsSync: boolean;
}
```

### 2.8 Envelope Delivery (WebSocket)

```typescript
// Client -> Server: send envelope
interface WSSendEnvelope {
  type: 'send_envelope';
  envelope: EnvelopeSendRequest;  // Same as REST envelope
}

// Server -> Client: new envelope
interface WSNewEnvelope {
  type: 'new_envelope';
  envelope: {
    id: string;                 // Server messageId
    serverTimestamp: number;
    targetUserId: string;
    targetDeviceId: number;
    senderUserId: string;
    senderDeviceId: number;
    ciphertext: string;
    messageType: 'ciphertext' | 'prekey_bundle' | 'sender_key' | 'retry_request';
    deliveryClass: 'user-visible' | 'background-sync' | 'ephemeral';
    contentKind?: 'message' | 'receipt';
    timestamp: number;
    clientMessageId?: string;
    recipientRegistrationId?: number;
  };
}

// Client -> Server: mark delivered
interface WSMarkDelivered {
  type: 'mark_delivered';
  envelopeId: string;
}

// Server -> Client: connection state
interface WSConnectionState {
  type: 'connection_state';
  state: 'connected' | 'reconnecting' | 'stopped';
  reason?: 'handshake' | 'protocol' | 'closed' | 'error' | 'frame' | 'authentication' | 'silent';
}
```

### 2.9 Envelope Pull (Reconnection Sync)

```typescript
// GET /api/v1/envelopes/pull?since={timestamp}&device_id={id}&limit={100}
interface EnvelopePullRequest {
  since: number;              // ms since epoch
  device_id: number;
  limit?: number;             // default 100, max 500
}

interface EnvelopePullResponse {
  envelopes: WSNewEnvelope['envelope'][];
  nextSince?: number;         // For pagination
}
```

### 2.10 Error Responses

```typescript
interface APIError {
  error: {
    code: string;
    detail: string;
  };
}

// Common error codes
const ERROR_CODES = {
  // Auth
  'UNAUTHENTICATED': 401,
  'TOKEN_EXPIRED': 401,
  'TOKEN_REVOKED': 401,
  'DEVICE_TOKEN_INVALID': 401,
  
  // Device
  'DEVICE_NOT_FOUND': 404,
  'DEVICE_ALREADY_REGISTERED': 409,
  'DEVICE_LIMIT_EXCEEDED': 409,      // >5 devices
  'DEVICE_ID_CONFLICT': 409,
  'INVALID_REGISTRATION_ID': 422,    // Not in 1-16383
  
  // Identity
  'IDENTITY_TUPLE_MISMATCH': 409,    // Different tuple on provision
  'IDENTITY_ROTATION_FAILED': 409,   // CAS mismatch
  'INVALID_COMMITMENT': 422,         // expectedCurrentCommitment not 32 bytes
  
  // Prekeys
  'PREKEY_NOT_FOUND': 404,
  'PREKEY_EXHAUSTED': 409,           // No unconsumed one-time keys
  'INVALID_PREKEY_SIGNATURE': 422,
  'INVALID_PREKEY_TYPE': 422,
  
  // Envelope
  'STALE_DEVICE': 410,               // recipientRegistrationId mismatch
  'DEVICE_SET_MISMATCH': 409,        // declaredDeviceIds != stored
  'ENVELOPE_TOO_LARGE': 413,
  'DUPLICATE_MESSAGE_ID': 409,       // clientMessageId already exists
  'RECIPIENT_NOT_FOUND': 404,
  'RECIPIENT_DEVICE_DISABLED': 410,
  
  // WebSocket
  'WS_AUTH_FAILED': 1008,
  'WS_PAYLOAD_TOO_LARGE': 1009,
  'WS_PROTOCOL_ERROR': 1002,
};
```

---

## 3. Authentication Flow

### 3.1 Device Token Issuance

```
POST /api/v1/auth/device-token
Content-Type: application/json

{
  "user_id": "alice-uuid",
  "device_id": 1,
  "credentials": { "display_name": "Alice" }  // or other proof
}
```

**Response:**
```json
{
  "device_token": "opaque-base64-token",
  "expires_in_seconds": 900
}
```

### 3.2 Token Usage

| Endpoint | Token Location |
|----------|----------------|
| REST API | `Authorization: Bearer <device_token>` |
| WebSocket | Query param: `?device_token=<device_token>` |

### 3.3 Token Validation Middleware

```python
async def verify_device_token(
    request: Request,
    token: str = Depends(oauth2_scheme)  # or query param for WS
) -> DeviceToken:
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    db_token = session.get(DeviceToken, token_hash)
    
    if not db_token:
        raise HTTPException(401, detail={"code": "TOKEN_INVALID", "detail": "Token not found"})
    if db_token.revoked:
        raise HTTPException(401, detail={"code": "TOKEN_REVOKED", "detail": "Token revoked"})
    if db_token.expires_at < datetime.now(timezone.utc):
        raise HTTPException(401, detail={"code": "TOKEN_EXPIRED", "detail": "Token expired"})
    
    # Attach to request state
    request.state.device_token = db_token
    request.state.user_id = db_token.user_id
    request.state.device_id = db_token.device_id
    return db_token
```

---

## 4. Device-Set Comparison Logic

### 4.1 On Every Envelope Send

```python
async def validate_device_set(
    sender_user_id: str,
    declared_device_ids: list[int],
    session: Session
) -> None:
    # Get stored enabled devices
    stored_devices = session.execute(
        select(Device.device_id)
        .where(Device.user_id == sender_user_id, Device.enabled == True)
    ).scalars().all()
    
    declared_sorted = sorted(declared_device_ids)
    stored_sorted = sorted(stored_devices)
    
    if declared_sorted != stored_sorted:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "DEVICE_SET_MISMATCH",
                "detail": "Device set mismatch",
                "declared": declared_sorted,
                "actual": stored_sorted
            }
        )
```

### 4.2 STALE_DEVICE Validation

```python
async def validate_registration_id(
    target_user_id: str,
    target_device_id: int,
    recipient_registration_id: int,
    session: Session
) -> None:
    device = session.get(Device, (target_user_id, target_device_id))
    if not device or not device.enabled:
        raise HTTPException(410, detail={"code": "RECIPIENT_DEVICE_DISABLED", ...})
    
    if device.registration_id != recipient_registration_id:
        raise HTTPException(
            status_code=410,
            detail={
                "code": "STALE_DEVICE",
                "detail": "Recipient registration ID mismatch",
                "expected": device.registration_id,
                "received": recipient_registration_id
            }
        )
```

---

## 5. Atomic One-Time Prekey Consumption

### 5.1 Critical Section (Single Transaction)

```python
async def fetch_prekey_bundle_atomic(
    user_id: str,
    device_id: int,
    fetcher_user_id: str,
    session: Session
) -> PreKeyBundleResponse:
    async with session.begin():  # Explicit transaction
        device = session.get(Device, (user_id, device_id))
        if not device or not device.enabled:
            raise HTTPException(404, ...)
        
        # Lock the prekey rows for this device
        prekeys = session.execute(
            select(PreKey)
            .where(
                PreKey.user_id == user_id,
                PreKey.device_id == device_id
            )
            .with_for_update()  # SELECT FOR UPDATE
        ).scalars().all()
        
        # Find and consume one EC one-time prekey
        ec_one_time = next(
            (pk for pk in prekeys 
             if pk.key_type == 'ecOneTimePreKey' and not pk.consumed),
            None
        )
        if ec_one_time:
            ec_one_time.consumed = True
            ec_one_time.consumed_at = datetime.now(timezone.utc)
            ec_one_time.consumed_by_fetcher_id = fetcher_user_id
        
        # Find and consume one KEM one-time prekey
        kem_one_time = next(
            (pk for pk in prekeys 
             if pk.key_type == 'kemOneTimePreKey' and not pk.consumed),
            None
        )
        if kem_one_time:
            kem_one_time.consumed = True
            kem_one_time.consumed_at = datetime.now(timezone.utc)
            kem_one_time.consumed_by_fetcher_id = fetcher_user_id
        
        # Get signed prekey (not consumed)
        ec_signed = next(
            (pk for pk in prekeys if pk.key_type == 'ecSignedPreKey'),
            None
        )
        
        # Get KEM last-resort prekey (not consumed)
        kem_last_resort = next(
            (pk for pk in prekeys if pk.key_type == 'kemLastResortPreKey'),
            None
        )
        
        # Build response
        return build_prekey_bundle_response(device, ec_signed, ec_one_time, kem_one_time, kem_last_resort)
```

---

## 6. Envelope Idempotency

### 6.1 Client-Side

```typescript
// Client generates UUID for each send
const clientMessageId = crypto.randomUUID();

// On retry, reuse SAME clientMessageId
await sendEnvelope({ ..., clientMessageId });
```

### 6.2 Server-Side Deduplication

```python
async def submit_envelope(
    envelope: EnvelopeSendRequest,
    user_id: str,
    device_id: int,
    session: Session
) -> EnvelopeSendResponse:
    # Check idempotency key
    if envelope.client_message_id:
        existing = session.execute(
            select(Envelope)
            .where(Envelope.client_message_id == envelope.client_message_id)
        ).scalar_one_or_none()
        
        if existing:
            return EnvelopeSendResponse(
                messageId=existing.id,
                serverTimestamp=int(existing.server_timestamp.timestamp() * 1000),
                duplicate=True,
                expiresAt=int(existing.expires_at.timestamp() * 1000),
                deviceSetChecked=True,
                needsSync=False
            )
    
    # ... process new envelope ...
```

---

## 7. Unmapped SDK Methods

| SDK Method | Status | Reason |
|------------|--------|--------|
| `createGroupState()` | ❌ Not mapped | Groups not in 1:1 MVP |
| `getGroupState()` | ❌ Not mapped | Groups not in 1:1 MVP |
| `getGroupJoinInfo()` | ❌ Not mapped | Groups not in 1:1 MVP |
| `getGroupChanges()` | ❌ Not mapped | Groups not in 1:1 MVP |
| `submitGroupChange()` | ❌ Not mapped | Groups not in 1:1 MVP |
| `issueAuthCredential()` | ❌ Not mapped | Groups not in 1:1 MVP |
| `issueProfileKeyCredential()` | ❌ Not mapped | Groups not in 1:1 MVP |
| `sendMultiRecipientUnidentified()` | ❌ Not mapped | Sealed sender not in 1:1 MVP |
| `fetchSenderCertificate()` | ❌ Not mapped | Sealed sender not in 1:1 MVP |
| `getEcSignedPreKeyMetadata()` | ❌ Not mapped | Not required; bundle includes metadata |
| `getKemLastResortPreKeyMetadata()` | ❌ Not mapped | Not required; bundle includes metadata |
| `refreshGroupSendEndorsements()` | ❌ Not mapped | Groups not in 1:1 MVP |

---

## 8. Versioning

| Version | Base Path | Status |
|---------|-----------|--------|
| v1 | `/api/v1/` | Current design |

All endpoints prefixed with `/api/v1/` for future versioning.

---

*End of PHASE11B1_API_CONTRACT.md*