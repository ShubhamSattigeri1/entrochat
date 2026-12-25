/**
 * GroupServer adapter for the Signal Protocol SDK v15 GroupManager.
 *
 * Implements the SDK GroupServer interface using the EntroChat REST API.
 * All data is transported as base64-encoded opaque blobs - the backend never
 * sees plaintext group state, keys, or message content.
 */

import {
  type GroupChangeLogEntry,
  type GroupServer,
  type GroupSnapshot,
} from '@open-e2ee/signal-protocol-sdk/groups'
import {
  getGroupChanges,
  getGroupState,
  joinGroup,
  submitGroupState,
} from '../api'

// GroupAuthorization is not re-exported from the SDK groups entry point.
export interface GroupAuthorization {
  authorityKeyId?: string
  presentation: Uint8Array
  groupPublicParams: Uint8Array
}

function base64ToBytes(base64: string): Uint8Array {
  if (!base64) return new Uint8Array(0)
  const binary = atob(base64)
  const bytes = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i++) {
    bytes[i] = binary.charCodeAt(i)
  }
  return bytes
}

function bytesToBase64(bytes: Uint8Array): string {
  let binary = ''
  for (let i = 0; i < bytes.length; i++) {
    binary += String.fromCharCode(bytes[i])
  }
  return btoa(binary)
}

/**
 * REST-based GroupServer implementation.
 *
 * The backend stores only opaque encrypted group protocol state and signed
 * change log entries. It never decrypts group content or sees private keys.
 */
export class RestGroupServer implements GroupServer {
  private groupId: string
  private deviceToken: string

  constructor(groupId: string, deviceToken: string) {
    this.groupId = groupId
    this.deviceToken = deviceToken
  }

  async createGroup(
    _groupId: Uint8Array,
    _encryptedState: Uint8Array,
    _authorization: GroupAuthorization,
  ): Promise<void> {
    // Group creation metadata is handled via the REST createGroup endpoint.
    // The protocol state is stored via submitGroupState after the initial
    // state is created.
    return
  }

  async getGroup(
    _groupId: Uint8Array,
    _authorization: GroupAuthorization,
    version?: number,
  ): Promise<GroupSnapshot | null> {
    const snapshot = await getGroupState(this.groupId, this.deviceToken, version)
    if (!snapshot || !snapshot.encrypted_state) {
      return null
    }
    return {
      encryptedState: base64ToBytes(snapshot.encrypted_state),
      version: snapshot.version,
      baselineSignature: snapshot.baseline_signature
        ? base64ToBytes(snapshot.baseline_signature)
        : new Uint8Array(0),
    }
  }

  async getGroupJoinInfo(
    _groupId: Uint8Array,
    inviteLinkPassword: Uint8Array,
    _authorization: GroupAuthorization,
  ): Promise<{
    encryptedJoinInfo: Uint8Array
    version: number
  } | null> {
    const passwordB64 = bytesToBase64(inviteLinkPassword)
    const response = await joinGroup(this.groupId, passwordB64, this.deviceToken)
    return {
      encryptedJoinInfo: base64ToBytes(response.encrypted_join_info),
      version: response.version,
    }
  }

  async getGroupChanges(
    _groupId: Uint8Array,
    fromVersion: number,
    _authorization: GroupAuthorization,
  ): Promise<{
    entries: GroupChangeLogEntry[]
    hasMore: boolean
  }> {
    const page = await getGroupChanges(this.groupId, this.deviceToken, fromVersion)
    return {
      entries: page.entries.map((e) => ({
        version: e.version,
        actions: base64ToBytes(e.actions),
        serverSignature: base64ToBytes(e.server_signature),
        changeEpoch: e.change_epoch,
        timestamp: e.timestamp_ms,
      })),
      hasMore: page.has_more,
    }
  }

  async submitGroupChange(
    _groupId: Uint8Array,
    expectedVersion: number,
    actions: Uint8Array,
    inviteLinkPassword: Uint8Array,
    _authorization: GroupAuthorization,
  ): Promise<{
    version: number
    actions: Uint8Array
    serverSignature: Uint8Array
    changeEpoch: number
    timestamp: number
  }> {
    const response = await submitGroupState(
      this.groupId,
      {
        expected_version: expectedVersion,
        actions: bytesToBase64(actions),
        invite_link_password: inviteLinkPassword.length > 0
          ? bytesToBase64(inviteLinkPassword)
          : undefined,
      },
      this.deviceToken,
    )
    return {
      version: response.version,
      actions: base64ToBytes(response.actions),
      serverSignature: base64ToBytes(response.server_signature),
      changeEpoch: response.change_epoch,
      timestamp: response.timestamp_ms,
    }
  }
}
