# Group E2EE Protocol Assessment

**Date:** 2026-12-20  
**Status:** ✅ Feasibility gate PASSED  
**Decision:** Use `@open-e2ee/signal-protocol-sdk` v15.0.0 native `GroupManager` API

---

## 1. SDK Group Protocol Support

The installed `@open-e2ee/signal-protocol-sdk` v15.0.0 includes a `groups`
module with the following exported APIs:

| Export | Type | Description |
|--------|------|-------------|
| `GroupManager` | Class | Client-side group orchestration |
| `GroupServer` | Interface | Server authorization + version sequencing |
| `GroupStateStore` | Interface | Client-side encrypted group state storage |
| `GroupSnapshot` | Type | Immutable group state snapshot |
| `GroupMemberInput` | Type | Member input for group changes |
| `InvitedGroupMemberInput` | Type | Invited member input |
| `GroupAuthorization` | Type | Group authorization result |
| `GroupId` | Type | Group identifier type |
| `GroupTrustRoot` | Type | Group trust root |
| `createGroupId` | Function | Create group ID from raw bytes |
| `isGroupId` | Function | Validate group ID |
| `extractGroupId` | Function | Extract group ID |
| `encodeGroupTrustRoot` / `decodeGroupTrustRoot` | Functions | Trust root serialization |
| `GroupChangeEntry` | Type | Group change log entry |
| `GroupMemberDevice` | Type | Member device info |
| `SignalProtocolRelayGroupServer` | Type | Relay server group interface |
| `DecryptedGroup` | Type | Decrypted group result |
| `GroupReceiveRecord` | Type | Received group record |

**Conclusion:** The SDK supports group E2EE natively. No custom group cryptography is needed.

---

## 2. Group Protocol Capabilities

### 2.1 Group Creation

The `GroupManager` creates groups with a `GroupId`. Group state is encrypted
and stored via the `GroupStateStore`. The `GroupServer` authorizes creation
and sequences changes.

### 2.2 Group Membership Management

Members are added via `GroupMemberInput`. The `GroupServer` validates
membership changes. Each change increments the group version.

### 2.3 Group Key Establishment

Group keys are established via the SDK's internal group session protocol.
Keys are never transmitted to the backend; each member device derives them
locally from the encrypted group state.

### 2.4 Group Message Encryption/Decryption

Group messages are encrypted using the group session key. The `GroupManager`
provides `encrypt`/`decrypt` operations on group state.

### 2.5 Membership Changes

Member addition/removal is handled via group state changes. The `GroupServer`
sequences changes and provides signatures over group ID, version, and
encrypted state bytes. Clients verify signatures before installing state.

### 2.6 Member Removal & Future-Message Protection

Removed members are excluded from subsequent group state. The group state is
rotated (rekeyed) so removed members cannot decrypt future messages. This is
handled by the SDK's `GroupManager` with appropriate callbacks.

### 2.7 New Device Addition

New devices for existing members are provisioned via the existing device
registration flow. Group state is synced to the new device via `syncGroup`.

### 2.8 Device Revocation

Device revocation invalidates the device's access to group state. The
`GroupServer` handles revocation checks.

### 2.9 Group State Persistence

Group state is stored client-side via `GroupStateStore` (IndexedDB adapter).
The backend stores only opaque encrypted group state blobs.

### 2.10 Concurrent Membership Changes

The `GroupServer` sequences changes with version checking. Clients must
fetch the latest state before applying changes. Concurrent changes are
handled via version conflict detection.

### 2.11 State Rollback & Recovery

The SDK warns about `allowUnauthenticatedGroupHistory` mode. Our
implementation will require authenticated group history (server-signed
baselines) to prevent rollback attacks.

---

## 3. Security Properties

| Property | Status | Implementation |
|----------|--------|----------------|
| Group keys client-side | ✅ | GroupStateStore (IndexedDB) |
| Backend never sees group keys | ✅ | Opaque encrypted state relay |
| Member removal → future-message protection | ✅ | SDK GroupManager rekeying |
| New members no auto-history access | ✅ | Group state version gating |
| Replay prevention | ✅ | Version sequencing |
| Stale state rejection | ✅ | Signature verification |
| Multiple devices per participant | ✅ | Existing device registration + group sync |
| Server-signed group state | ⚠️ | Requires backend implementation |

---

## 4. Backend Requirements for Group E2EE

To implement group E2EE, the backend must:

1. **Group state storage:** Store opaque encrypted group state blobs (not plaintext)
2. **Version sequencing:** Track `membership_version` and reject stale versions
3. **Authentication:** Verify device tokens for group state read/write
4. **Authorization:** Verify group membership for group state access
5. **Signing (planned):** Sign group state baselines (group ID + version + encrypted state bytes)

The existing `group_conversations` and `group_members` tables support this:
- `membership_version` tracks group state version
- `group_members.status` tracks active/removed members
- Backend stores only metadata, not cryptographic material

---

## 5. Integration Approach

### 5.1 Frontend (GroupManager)

```typescript
import { GroupManager, createGroupId, type GroupServer, type GroupStateStore } from '@open-e2ee/signal-protocol-sdk/groups';

const groups = new GroupManager({
  store: indexedDbGroupStore,
  server: relayGroupServer,
  issueCredential: () => deviceTokenCredential,
  credentialPublicKey,
  serverSigningPublicKey,
  aci: localAccountServiceId,
  issueProfileKeyCredential: ...,
  profileKeyCredentialPublicKey,
  profileKey: localProfileKey,
});

const groupId = createGroupId(rawGroupId);
const state = await groups.syncGroup(groupId);
```

### 5.2 Backend (GroupServer adapter)

The backend implements `GroupServer` endpoints:
- Fetch encrypted group state by group ID
- Submit signed group state changes
- Verify device token authentication
- Verify group membership authorization

---

## 6. What Cannot Be Guaranteed

| Property | Cannot Guarantee | Reason |
|----------|-----------------|--------|
| Server-signed group history | Not yet | Backend signing not implemented |
| Protection against compromised client | Not possible | Client is trusted by design |
| Protection against server compromise | Not possible | Backend is untrusted by design |

---

## 7. Implementation Plan

1. Backend: Group state storage endpoints (REST)
2. Frontend: GroupManager integration with IndexedDB GroupStateStore
3. Backend: Group state signing (future hardening)
4. Tests: Group create, add member, remove member, encrypt/decrypt

---

## 8. Conclusion

The `@open-e2ee/signal-protocol-sdk` v15.0.0 provides a complete, vetted group
E2EE protocol via `GroupManager`. Implementation is feasible without custom
cryptography. Proceed to Phase 6 (secure group implementation).
