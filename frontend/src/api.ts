import type { ChatMessage, Conversation, Participant } from './types'

interface ApiErrorBody {
  error?: { detail?: string; code?: string }
  detail?: string | Array<{ msg?: string }>
}

export class ApiError extends Error {
  readonly status: number
  readonly code?: string

  constructor(message: string, status: number, code?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

function authHeaders(deviceToken?: string): HeadersInit {
  return deviceToken ? { Authorization: `Bearer ${deviceToken}` } : {}
}

async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json')
  if (init.body !== undefined) headers.set('Content-Type', 'application/json')

  const response = await fetch(path, { ...init, headers })
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    let code: string | undefined
    try {
      const body = (await response.json()) as ApiErrorBody
      code = body.error?.code
      if (body.error?.detail) message = body.error.detail
      else if (typeof body.detail === 'string') message = body.detail
      else if (Array.isArray(body.detail)) {
        message = body.detail.map((item) => item.msg).filter(Boolean).join('; ') || message
      }
    } catch {
      message = response.statusText || message
    }
    throw new ApiError(message, response.status, code)
  }
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

// =============================================================================
// Participants and conversations
// =============================================================================

export function createParticipant(displayName: string): Promise<Participant> {
  return requestJson('/api/participants', {
    method: 'POST',
    body: JSON.stringify({ display_name: displayName }),
  })
}

export function listConversations(deviceToken: string): Promise<Conversation[]> {
  return requestJson('/api/conversations', { headers: authHeaders(deviceToken) })
}

export function getConversation(conversationId: string, deviceToken: string): Promise<Conversation> {
  return requestJson(`/api/conversations/${encodeURIComponent(conversationId)}`, {
    headers: authHeaders(deviceToken),
  })
}

export function createConversation(participantId: string, deviceToken: string): Promise<Conversation> {
  return requestJson('/api/conversations', {
    method: 'POST',
    headers: authHeaders(deviceToken),
    body: JSON.stringify({ participant_id: participantId }),
  })
}

export function joinConversation(
  conversationId: string,
  participantId: string,
  joinToken: string,
  deviceToken: string,
): Promise<Conversation> {
  return requestJson(`/api/conversations/${encodeURIComponent(conversationId)}/join`, {
    method: 'POST',
    headers: authHeaders(deviceToken),
    body: JSON.stringify({ participant_id: participantId, join_token: joinToken }),
  })
}

export function leaveConversation(
  conversationId: string,
  participantId: string,
  deviceToken: string,
): Promise<void> {
  return requestJson(`/api/conversations/${conversationId}/participants/${participantId}`, {
    method: 'DELETE',
    headers: authHeaders(deviceToken),
  })
}

export function getConversationHistory(
  conversationId: string,
  participantId: string,
  deviceToken: string,
): Promise<ChatMessage[]> {
  const query = new URLSearchParams({ participant_id: participantId })
  return requestJson(`/api/conversations/${conversationId}/messages?${query.toString()}`, {
    headers: authHeaders(deviceToken),
  })
}

export function conversationSocketUrl(conversationId: string, participantId: string): string {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const query = new URLSearchParams({ participant_id: participantId })
  return `${protocol}//${window.location.host}/api/ws/conversations/${conversationId}?${query.toString()}`
}

// =============================================================================
// E2EE endpoints
// =============================================================================

export interface DeviceRegistrationRequest {
  device_id?: number
  device_type?: 'web' | 'mobile' | 'desktop' | 'tablet'
  encrypted_device_name_b64?: string
}

export interface DeviceRegistrationResponse {
  device_id: number
  registered: boolean
}

export interface DeviceInfoResponse {
  device_id: number
  device_type: 'web' | 'mobile' | 'desktop' | 'tablet'
  registered: boolean
  linked: boolean
  enabled: boolean
  created_at: string
  registration_id: number
}

export interface DeviceTokenResponse {
  device_token: string
  expires_in_seconds: number
}

export interface IdentityKey {
  version: number
  x25519_public_key: string
  ed25519_public_key: string
}

export interface IdentityProvisioningRequest {
  identity: IdentityKey
  registration_id: number
  identity_type?: 'aci' | 'pni'
}

export interface IdentityProvisioningResponse {
  provisioned: boolean
  registration_id_changed?: boolean
}

export interface PreKeyUpload {
  type: 'ecPreKey' | 'ecSignedPreKey' | 'kemOneTimePreKey' | 'kemLastResortPreKey'
  key_id: number
  public_key: string
  signature?: string
}

export interface PreKeyBundleResponse {
  registration_id: number
  device_id: number
  identity: IdentityKey
  ec_signed_pre_key: { key_id: number; public_key: string; signature: string } | null
  one_time_pre_keys: Array<{ key_id: number; public_key: string }>
  kem_one_time_pre_key: { key_id: number; public_key: string; signature: string } | null
  kem_last_resort_pre_key: { key_id: number; public_key: string; signature: string } | null
}

export interface EnvelopeSendRequest {
  conversation_id: string
  target_user_id: string
  target_device_id: number
  sender_user_id: string
  sender_device_id: number
  ciphertext: string
  message_type: 'ciphertext' | 'prekey_bundle' | 'sender_key' | 'unidentified_sender' | 'retry_request'
  delivery_class: 'user-visible' | 'background-sync' | 'ephemeral'
  content_kind?: 'message' | 'receipt'
  timestamp: number
  client_message_id?: string
  operation_epoch_milliseconds?: number
  declared_device_ids?: number[]
  recipient_registration_id?: number
  content_hint?: 0 | 1 | 2
}

export interface EnvelopeSendResponse {
  message_id: string
  server_timestamp: number
  duplicate: boolean
  expires_at: number
  device_set_checked: boolean
  needs_sync: boolean
}

export async function createDeviceToken(
  userId: string,
  deviceId: number,
  credentials: Record<string, unknown> = {},
  deviceToken?: string,
): Promise<DeviceTokenResponse> {
  return requestJson('/api/v1/auth/device-token', {
    method: 'POST',
    headers: authHeaders(deviceToken),
    body: JSON.stringify({ user_id: userId, device_id: deviceId, credentials }),
  })
}

export async function registerDevice(
  userId: string,
  payload: DeviceRegistrationRequest,
  deviceToken: string,
): Promise<DeviceRegistrationResponse> {
  return requestJson(`/api/v1/devices/${userId}`, {
    method: 'POST',
    headers: authHeaders(deviceToken),
    body: JSON.stringify(payload),
  })
}

export async function getDevices(userId: string, deviceToken: string): Promise<DeviceInfoResponse[]> {
  return requestJson(`/api/v1/devices/${userId}`, { headers: authHeaders(deviceToken) })
}

export async function provisionIdentityKey(
  userId: string,
  deviceId: number,
  payload: IdentityProvisioningRequest,
  deviceToken: string,
): Promise<IdentityProvisioningResponse> {
  return requestJson(`/api/v1/identity/${userId}/${deviceId}`, {
    method: 'POST',
    headers: authHeaders(deviceToken),
    body: JSON.stringify(payload),
  })
}

export async function uploadPreKeys(
  userId: string,
  deviceId: number,
  keys: PreKeyUpload[],
  deviceToken: string,
): Promise<{ uploaded: number }> {
  return requestJson(`/api/v1/prekeys/${userId}/${deviceId}`, {
    method: 'POST',
    headers: authHeaders(deviceToken),
    body: JSON.stringify(keys),
  })
}

export async function fetchPreKeyBundle(
  userId: string,
  deviceId: number,
  deviceToken: string,
): Promise<PreKeyBundleResponse> {
  return requestJson(`/api/v1/prekeys/${userId}/${deviceId}/bundle`, {
    headers: authHeaders(deviceToken),
  })
}

export interface WSTicketRequest {
  conversation_id: string
  device_token: string
}

export interface WSTicketResponse {
  ws_ticket: string
  expires_in_seconds: number
}

export async function getWSTicket(payload: WSTicketRequest): Promise<WSTicketResponse> {
  return requestJson('/api/v1/ws/ticket', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function sendEnvelope(
  payload: EnvelopeSendRequest,
  deviceToken: string,
): Promise<EnvelopeSendResponse> {
  return requestJson('/api/v1/envelopes', {
    method: 'POST',
    headers: authHeaders(deviceToken),
    body: JSON.stringify(payload),
  })
}

export async function pullEnvelopes(
  userId: string,
  deviceId: number,
  since: number,
  deviceToken: string,
): Promise<{ envelopes: any[]; next_since: number | null }> {
  const query = new URLSearchParams({
    user_id: userId,
    device_id: String(deviceId),
    since: String(since),
    limit: '500',
  })
  return requestJson(`/api/v1/envelopes/pull?${query.toString()}`, {
    headers: authHeaders(deviceToken),
  })
}

export function e2eeConversationSocketUrl(conversationId: string, wsTicket: string): string {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const query = new URLSearchParams({ ticket: wsTicket })
  return `${protocol}//${window.location.host}/api/v1/ws/conversations/${conversationId}?${query.toString()}`
}

// =============================================================================
// Organization and Hierarchy API (Phase 4)
// =============================================================================

export interface Organization {
  id: string
  name: string
  owner_user_id: string
  status: string
  created_at: string
}

export interface OrganizationMember {
  id: string
  user_id: string
  parent_member_id: string | null
  status: string
  created_at: string
}

export interface OrganizationTree {
  organization_id: string
  organization_name: string
  root_user_id: string
  tree: {
    member_id: string
    user_id: string
    status: string
    parent_member_id: string | null
    children: OrganizationTree['tree'][]
  }
}

export interface ContactPermission {
  can_contact: boolean
}

export interface GroupConversation {
  id: string
  organization_id: string
  name: string
  created_by: string
  crypto_protocol: string
  membership_version: number
  status: string
  created_at: string
}

export interface GroupMember {
  id: string
  user_id: string
  membership_role: string
  status: string
  joined_at: string
  removed_at: string | null
}

export interface GroupMemberRead {
  id: string
  user_id: string
  membership_role: string
  status: string
  joined_at: string
  removed_at: string | null
}

export interface CreateOrganizationRequest {
  name: string
}

export interface AddMemberRequest {
  user_id: string
  parent_user_id?: string
}

export interface UpdateMemberRequest {
  parent_user_id?: string
  status?: string
}

export interface CreateGroupRequest {
  name: string
}

export async function createOrganization(
  displayName: string,
  deviceToken: string,
): Promise<Organization> {
  return requestJson('/api/v1/organizations', {
    method: 'POST',
    headers: authHeaders(deviceToken),
    body: JSON.stringify({ name: displayName }),
  })
}

export async function getOrganizationTree(
  organizationId: string,
  deviceToken: string,
): Promise<OrganizationTree> {
  return requestJson(`/api/v1/organizations/${encodeURIComponent(organizationId)}/tree`, {
    headers: authHeaders(deviceToken),
  })
}

export async function listOrganizationMembers(
  organizationId: string,
  deviceToken: string,
): Promise<OrganizationMember[]> {
  return requestJson(`/api/v1/organizations/${encodeURIComponent(organizationId)}/members`, {
    headers: authHeaders(deviceToken),
  })
}

export async function addOrganizationMember(
  organizationId: string,
  payload: AddMemberRequest,
  deviceToken: string,
): Promise<OrganizationMember> {
  return requestJson(`/api/v1/organizations/${encodeURIComponent(organizationId)}/members`, {
    method: 'POST',
    headers: authHeaders(deviceToken),
    body: JSON.stringify(payload),
  })
}

export async function updateOrganizationMember(
  organizationId: string,
  memberId: string,
  payload: UpdateMemberRequest,
  deviceToken: string,
): Promise<OrganizationMember> {
  return requestJson(`/api/v1/organizations/${encodeURIComponent(organizationId)}/members/${encodeURIComponent(memberId)}`, {
    method: 'PATCH',
    headers: authHeaders(deviceToken),
    body: JSON.stringify(payload),
  })
}

export async function suspendOrganizationMember(
  organizationId: string,
  memberId: string,
  deviceToken: string,
): Promise<{ status: string }> {
  return requestJson(`/api/v1/organizations/${encodeURIComponent(organizationId)}/members/${encodeURIComponent(memberId)}/suspend`, {
    method: 'POST',
    headers: authHeaders(deviceToken),
  })
}

export async function reactivateOrganizationMember(
  organizationId: string,
  memberId: string,
  deviceToken: string,
): Promise<{ status: string }> {
  return requestJson(`/api/v1/organizations/${encodeURIComponent(organizationId)}/members/${encodeURIComponent(memberId)}/reactivate`, {
    method: 'POST',
    headers: authHeaders(deviceToken),
  })
}

export async function listContacts(
  organizationId: string,
  deviceToken: string,
): Promise<Array<{ user_id: string; status: string }>> {
  return requestJson(`/api/v1/organizations/${encodeURIComponent(organizationId)}/contacts`, {
    headers: authHeaders(deviceToken),
  })
}

export async function checkContactPermission(
  organizationId: string,
  targetUserId: string,
  deviceToken: string,
): Promise<ContactPermission> {
  return requestJson(`/api/v1/organizations/${encodeURIComponent(organizationId)}/contacts/${encodeURIComponent(targetUserId)}/permission`, {
    headers: authHeaders(deviceToken),
  })
}

export async function listGroups(
  deviceToken: string,
): Promise<GroupConversation[]> {
  return requestJson('/api/v1/groups', {
    headers: authHeaders(deviceToken),
  })
}

export async function createGroup(
  name: string,
  deviceToken: string,
): Promise<GroupConversation> {
  return requestJson('/api/v1/groups', {
    method: 'POST',
    headers: authHeaders(deviceToken),
    body: JSON.stringify({ name }),
  })
}

// =============================================================================
// Group Server Protocol API (Phase 6)
// =============================================================================

export interface GroupStateSnapshot {
  encrypted_state: string
  version: number
  baseline_signature: string | null
}

export interface GroupChangeLogEntry {
  version: number
  actions: string
  server_signature: string
  change_epoch: number
  timestamp_ms: number
}

export interface GroupChangeLogPage {
  entries: GroupChangeLogEntry[]
  has_more: boolean
}

export interface SubmitGroupChangeRequest {
  expected_version: number
  actions: string
  invite_link_password?: string
}

export interface SubmitGroupChangeResponse {
  version: number
  actions: string
  server_signature: string
  change_epoch: number
  timestamp_ms: number
}

export interface GroupJoinInfoRequest {
  invite_link_password: string
}

export interface GroupJoinInfoResponse {
  encrypted_join_info: string
  version: number
}

export async function getGroupState(
  groupId: string,
  deviceToken: string,
  version?: number,
): Promise<GroupStateSnapshot> {
  const query = version !== undefined ? `?version=${version}` : ''
  return requestJson(`/api/v1/groups/${encodeURIComponent(groupId)}/state${query}`, {
    headers: authHeaders(deviceToken),
  })
}

export async function submitGroupState(
  groupId: string,
  payload: SubmitGroupChangeRequest,
  deviceToken: string,
): Promise<SubmitGroupChangeResponse> {
  return requestJson(`/api/v1/groups/${encodeURIComponent(groupId)}/state`, {
    method: 'POST',
    headers: authHeaders(deviceToken),
    body: JSON.stringify(payload),
  })
}

export async function getGroupChanges(
  groupId: string,
  deviceToken: string,
  fromVersion: number = 0,
): Promise<GroupChangeLogPage> {
  return requestJson(`/api/v1/groups/${encodeURIComponent(groupId)}/changes?from_version=${fromVersion}`, {
    headers: authHeaders(deviceToken),
  })
}

export async function addGroupMembers(
  groupId: string,
  userIds: string[],
  deviceToken: string,
): Promise<GroupMember[]> {
  return requestJson(`/api/v1/groups/${encodeURIComponent(groupId)}/members`, {
    method: 'POST',
    headers: authHeaders(deviceToken),
    body: JSON.stringify({ user_ids: userIds }),
  })
}

export async function removeGroupMember(
  groupId: string,
  userId: string,
  deviceToken: string,
): Promise<void> {
  await requestJson(`/api/v1/groups/${encodeURIComponent(groupId)}/members/${encodeURIComponent(userId)}`, {
    method: 'DELETE',
    headers: authHeaders(deviceToken),
  })
}

export async function joinGroup(
  groupId: string,
  inviteLinkPassword: string,
  deviceToken: string,
): Promise<GroupJoinInfoResponse> {
  return requestJson(`/api/v1/groups/${encodeURIComponent(groupId)}/join`, {
    method: 'POST',
    headers: authHeaders(deviceToken),
    body: JSON.stringify({ invite_link_password: inviteLinkPassword }),
  })
}
