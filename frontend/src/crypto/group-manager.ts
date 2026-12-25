/**
 * GroupManager wrapper for EntroChat group E2EE.
 *
 * Integrates the Signal Protocol SDK v15 GroupManager with the EntroChat
 * backend (RestGroupServer) and client-side storage (IndexedDbGroupStateStore).
 *
 * All group cryptographic state remains client-side. The backend only relays
 * opaque encrypted protocol state and never sees plaintext or private keys.
 */

import {
  GroupManager,
  type GroupManagerOptions,
  type GroupMemberInput,
  type MemberRole,
  type PresentedGroupMemberInput,
  type InvitedGroupMemberInput,
} from '@open-e2ee/signal-protocol-sdk/groups'
import { IndexedDbGroupStateStore } from './group-store'
import { RestGroupServer } from './group-server'

// Group manager instances per (userId, groupId)
const managerInstances = new Map<string, GroupManager>()

// Minimal GroupAuthorization type (not re-exported from SDK groups entry point)
export interface EntroChatGroupAuthorization {
  authorityKeyId?: string
  presentation: Uint8Array
  groupPublicParams: Uint8Array
}

/**
 * Get or create a GroupManager for a user and group.
 */
export function getGroupManager(
  userId: string,
  groupId: string,
  deviceToken: string,
  aciBytes: Uint8Array,
  profileKey: Uint8Array,
  issueCredential: () => Promise<Uint8Array>,
  issueProfileKeyCredential: (request: Uint8Array) => Promise<Uint8Array>,
): GroupManager {
  const key = `${userId}:${groupId}`
  const existing = managerInstances.get(key)
  if (existing) return existing

  const store = new IndexedDbGroupStateStore(userId)
  const server = new RestGroupServer(groupId, deviceToken)

  // For this research prototype, we use allowUnauthenticatedGroupHistory=true
  // since the backend does not yet sign baselines. In production, the backend
  // should sign baselines and serverSigningPublicKey should be provided.
  const options: GroupManagerOptions = {
    store,
    server,
    aci: aciBytes as any,
    issueCredential,
    credentialPublicKey: { C_W: new Uint8Array(0), I: [] } as any,
    profileKeyCredentialPublicKey: { C_W: new Uint8Array(0), I: [] } as any,
    profileKey,
    issueProfileKeyCredential,
    allowUnauthenticatedGroupHistory: true,
    onConfigurationWarning: (warning) => {
      console.warn('Group configuration warning:', warning.code, warning.message)
    },
  }

  const manager = new GroupManager(options)
  managerInstances.set(key, manager)
  return manager
}

/**
 * Create a new group with the given members.
 *
 * All members must satisfy the ancestor-descendant contact policy (validated
 * by the backend). The creator becomes the group's first member.
 */
export async function createEntroChatGroup(
  manager: GroupManager,
  creatorAci: Uint8Array,
  creatorProfileKey: Uint8Array,
  members: GroupMemberInput[],
  title: string,
): Promise<{ groupId: string; masterKey: Uint8Array }> {
  const result = await manager.createGroup(creatorAci, creatorProfileKey, members, title)
  return {
    groupId: String(result.groupId),
    masterKey: result.masterKey,
  }
}

/**
 * Sync group state from the server.
 */
export async function syncGroupState(
  manager: GroupManager,
  groupId: string,
): Promise<unknown> {
  return manager.syncGroup(groupId as any)
}

/**
 * Add a member to the group.
 */
export async function addGroupMember(
  manager: GroupManager,
  groupId: string,
  editorAci: Uint8Array,
  member: GroupMemberInput,
): Promise<void> {
  await manager.addMember(groupId as any, editorAci, member)
}

/**
 * Remove a member from the group (triggers sender key rotation).
 */
export async function removeGroupMember(
  manager: GroupManager,
  groupId: string,
  editorAci: Uint8Array,
  targetAci: Uint8Array,
): Promise<void> {
  await manager.removeMember(groupId as any, editorAci, targetAci)
}

/**
 * Leave the group (self-remove).
 */
export async function leaveEntroChatGroup(
  manager: GroupManager,
  groupId: string,
  userAci: Uint8Array,
): Promise<void> {
  await manager.leaveGroup(groupId as any, userAci)
}

/**
 * Get the decrypted group state (cached or from server).
 */
export async function getGroupDecryptedState(
  manager: GroupManager,
  groupId: string,
): Promise<unknown> {
  return manager.getGroupState(groupId as any)
}

/**
 * Build group authorization for a group operation.
 */
export async function buildGroupAuthorization(
  manager: GroupManager,
  rawGroupId: string,
): Promise<EntroChatGroupAuthorization> {
  return manager.getAuthorization(rawGroupId)
}

/**
 * Assert that the client is allowed to send to the group.
 */
export async function assertGroupSendAllowed(
  manager: GroupManager,
  groupId: string,
): Promise<void> {
  await manager.assertGroupSendAllowed(groupId as any)
}

/**
 * Create a presented group member input (for immediate addition with profile key).
 */
export function createPresentedMemberInput(
  aciBytes: Uint8Array,
  profileKey: Uint8Array,
  profileKeyCredential: unknown,
  role?: MemberRole,
): PresentedGroupMemberInput {
  return {
    aciBytes,
    profileKey,
    profileKeyCredential: profileKeyCredential as any,
    role: (role ?? 1) as MemberRole,
  }
}

/**
 * Create an invited group member input (for invitation without profile key).
 */
export function createInvitedMemberInput(
  serviceIdBytes: Uint8Array,
  role?: MemberRole,
): InvitedGroupMemberInput {
  return {
    serviceIdBytes,
    role: (role ?? 1) as MemberRole,
  }
}

/**
 * Clear the manager instance cache (useful for testing).
 */
export function clearGroupManagerCache(): void {
  managerInstances.clear()
}
