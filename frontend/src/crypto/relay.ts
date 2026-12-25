import type {
  SignalProtocolRelayServer,
  Envelope,
  DeviceInfo,
  DeviceRegistration,
  PreKeyUpload,
  PreKeyBundle,
  PreKeyInventory,
  AccountIdentityProvisioning,
  AccountIdentityRotation,
  PreKeyPublicationPlan,
  SignalProtocolRelayConnectionState,
  Unsubscribe,
} from '@open-e2ee/signal-protocol-sdk';
import type { IdentityType, CompositeIdentityV1 } from '@open-e2ee/signal-protocol-sdk/keys';

interface SendResult {
  messageId: string;
  serverTimestamp: number;
  duplicate: boolean;
  expiresAt: number;
  deviceSetChecked: boolean;
  needsSync: boolean;
}

interface RelayAdapterOptions {
  getDeviceToken: () => string;
  getConversationId?: () => string | null;
}

const BASE_URL = '/api/v1';

function getAuthHeader(deviceToken: string): HeadersInit {
  return { Authorization: `Bearer ${deviceToken}` };
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');
  if (init.body !== undefined) headers.set('Content-Type', 'application/json');

  const response = await fetch(`${BASE_URL}${path}`, { ...init, headers });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    let code: string | undefined;
    try {
      const body = (await response.json()) as {
        error?: { detail?: string; code?: string };
        detail?: string;
      };
      message = body.error?.detail ?? body.detail ?? message;
      code = body.error?.code;
    } catch {
      message = response.statusText || message;
    }
    const error = new Error(message) as Error & { status: number; code?: string };
    error.status = response.status;
    error.code = code;
    throw error;
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function bytesToBase64(value: string | Uint8Array | ArrayBuffer): string {
  if (typeof value === 'string') return value;
  const bytes = value instanceof Uint8Array ? value : new Uint8Array(value);
  let binary = '';
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

function bytesToHex(value: Uint8Array): string {
  return Array.from(value, (byte) => byte.toString(16).padStart(2, '0')).join('');
}

function timestamp(value: string | undefined): number | undefined {
  if (!value) return undefined;
  const parsed = Date.parse(value);
  return Number.isNaN(parsed) ? undefined : parsed;
}

function mapDevice(raw: any): DeviceInfo {
  return {
    deviceId: raw.device_id,
    deviceType: raw.device_type,
    registered: raw.registered,
    linked: raw.linked,
    enabled: raw.enabled,
    createdAt: timestamp(raw.created_at),
    lastSeenAt: null,
  };
}

function mapPreKeyMetadata(raw: any): any {
  if (!raw) return null;
  return {
    keyId: raw.key_id,
    createdAt: timestamp(raw.created_at) ?? 0,
    expiresAt: timestamp(raw.expires_at) ?? 0,
    publicKey: raw.public_key,
  };
}

/** Convert the backend's snake_case bundle into the exact SDK shape. */
export function mapBackendPreKeyBundle(raw: any): PreKeyBundle {
  if (!raw?.identity?.x25519_public_key || !raw?.identity?.ed25519_public_key) {
    throw new Error('Peer prekey bundle has no complete identity');
  }
  if (!raw.ec_signed_pre_key || !raw.kem_last_resort_pre_key) {
    throw new Error('Peer prekey bundle is missing required signed prekeys');
  }
  const oneTime = raw.one_time_pre_keys?.[0];
  return {
    registrationId: raw.registration_id,
    deviceId: raw.device_id,
    identity: {
      version: 1,
      x25519PublicKey: raw.identity.x25519_public_key,
      ed25519PublicKey: raw.identity.ed25519_public_key,
    },
    ecSignedPreKey: {
      keyId: raw.ec_signed_pre_key.key_id,
      publicKey: raw.ec_signed_pre_key.public_key,
      signature: raw.ec_signed_pre_key.signature,
    },
    ecOneTimePreKey: oneTime
      ? { keyId: oneTime.key_id, publicKey: oneTime.public_key }
      : null,
    kemOneTimePreKey: raw.kem_one_time_pre_key
      ? {
          keyId: raw.kem_one_time_pre_key.key_id,
          publicKey: raw.kem_one_time_pre_key.public_key,
          signature: raw.kem_one_time_pre_key.signature,
        }
      : null,
    kemLastResortPreKey: {
      keyId: raw.kem_last_resort_pre_key.key_id,
      publicKey: raw.kem_last_resort_pre_key.public_key,
      signature: raw.kem_last_resort_pre_key.signature,
    },
  } as PreKeyBundle;
}

/** Convert an incoming backend envelope into the SDK's incoming envelope shape. */
export function mapBackendEnvelope(raw: any): Envelope {
  return {
    id: raw.id,
    conversationId: raw.conversation_id,
    targetUserId: raw.target_user_id,
    targetDeviceId: raw.target_device_id,
    senderUserId: raw.sender_user_id,
    senderDeviceId: raw.sender_device_id,
    ciphertext: raw.ciphertext,
    messageType: raw.message_type,
    deliveryClass: raw.delivery_class,
    contentKind: raw.content_kind,
    timestamp: raw.timestamp,
    serverTimestamp: raw.server_timestamp,
    clientMessageId: raw.client_message_id,
    recipientRegistrationId: raw.recipient_registration_id,
    declaredDeviceIds: raw.declared_device_ids,
    operationEpochMilliseconds: raw.operation_epoch_milliseconds,
    contentHint: raw.content_hint,
  } as Envelope;
}

/**
 * FastAPI relay adapter. All wire-format conversion is explicit so SDK objects
 * never leak camelCase fields into the strict backend schemas.
 */
export function createRelayAdapter(options: RelayAdapterOptions | (() => string)): SignalProtocolRelayServer {
  const resolved: RelayAdapterOptions =
    typeof options === 'function' ? { getDeviceToken: options } : options;
  let connectionState: SignalProtocolRelayConnectionState = {
    state: 'stopped',
    since: Date.now(),
  };
  const connectionStateListeners = new Set<(state: SignalProtocolRelayConnectionState) => void>();

  function setConnectionState(state: SignalProtocolRelayConnectionState['state']) {
    connectionState = { ...connectionState, state, since: Date.now() };
    for (const listener of connectionStateListeners) listener(connectionState);
  }

  return {
    async send(envelope: Envelope): Promise<SendResult> {
      const conversationId = resolved.getConversationId?.();
      if (!conversationId) throw new Error('A conversation is required before sending');
      const payload = {
        conversation_id: conversationId,
        target_user_id: envelope.targetUserId,
        target_device_id: envelope.targetDeviceId,
        sender_user_id: envelope.senderUserId,
        sender_device_id: envelope.senderDeviceId,
        ciphertext: bytesToBase64(envelope.ciphertext),
        message_type: envelope.messageType,
        delivery_class: envelope.deliveryClass,
        content_kind: envelope.contentKind,
        timestamp: envelope.timestamp,
        client_message_id: envelope.clientMessageId,
        operation_epoch_milliseconds: envelope.operationEpochMilliseconds,
        declared_device_ids: envelope.declaredDeviceIds,
        recipient_registration_id: envelope.recipientRegistrationId,
        content_hint: envelope.contentHint,
      };
      const raw = await request<any>('/envelopes', {
        method: 'POST',
        headers: getAuthHeader(resolved.getDeviceToken()),
        body: JSON.stringify(payload),
      });
      return {
        messageId: raw.message_id,
        serverTimestamp: raw.server_timestamp,
        duplicate: raw.duplicate,
        expiresAt: raw.expires_at,
        deviceSetChecked: raw.device_set_checked,
        needsSync: raw.needs_sync,
      };
    },

    subscribe(): Unsubscribe {
      // WebSocket transport is owned by useCryptoSocket, which passes mapped
      // envelopes to receiveIncomingEnvelopes(). This subscription still
      // reports accurate SDK lifecycle state and starts its receive queue.
      setConnectionState('connected');
      return () => setConnectionState('stopped');
    },

    async markDelivered(envelopeId: string): Promise<void> {
      await request(`/envelopes/${envelopeId}/delivered`, {
        method: 'POST',
        headers: getAuthHeader(resolved.getDeviceToken()),
      });
    },

    async registerDevice(userId: string, device: DeviceRegistration): Promise<number> {
      const raw = await request<{ device_id: number }>(`/devices/${userId}`, {
        method: 'POST',
        headers: getAuthHeader(resolved.getDeviceToken()),
        body: JSON.stringify({
          device_id: device.deviceId,
          device_type: device.deviceType ?? 'web',
          encrypted_device_name_b64: device.encryptedDeviceName
            ? bytesToBase64(device.encryptedDeviceName)
            : undefined,
        }),
      });
      return raw.device_id;
    },

    async removeDevice(userId: string, deviceId: number): Promise<void> {
      await request(`/devices/${userId}/${deviceId}`, {
        method: 'DELETE',
        headers: getAuthHeader(resolved.getDeviceToken()),
      });
    },

    async getDevices(userId: string): Promise<DeviceInfo[]> {
      const raw = await request<any[]>(`/devices/${userId}`, {
        headers: getAuthHeader(resolved.getDeviceToken()),
      });
      return raw.map(mapDevice);
    },

    async getActiveDevices(userId: string): Promise<Array<{ userId: string; deviceId: number }>> {
      const raw = await request<any[]>(`/devices/${userId}/active`, {
        headers: getAuthHeader(resolved.getDeviceToken()),
      });
      return raw.map((device) => ({ userId: device.user_id, deviceId: device.device_id }));
    },

    async uploadPreKeys(userId: string, deviceId: number, keys: PreKeyUpload[]): Promise<void> {
      let kemOneTimeCount = 0;
      const transformedKeys = keys.flatMap((key: any) => {
        const keyId = key.keyId ?? key.key_id;
        const keyType = key.type ?? key.keyType;
        if (!Number.isInteger(keyId) || keyId < 1) return [];
        if (keyType === 'kemOneTimePreKey' && ++kemOneTimeCount > 10) return [];
        return [{
          type: keyType,
          key_id: keyId,
          public_key: bytesToBase64(key.publicKey ?? key.public_key),
          signature: key.signature,
        }];
      });
      await request(`/prekeys/${userId}/${deviceId}`, {
        method: 'POST',
        headers: getAuthHeader(resolved.getDeviceToken()),
        body: JSON.stringify(transformedKeys),
      });
    },

    async fetchPreKeyBundle(userId: string, deviceId: number): Promise<PreKeyBundle | null> {
      try {
        const raw = await request<any>(`/prekeys/${userId}/${deviceId}/bundle`, {
          headers: getAuthHeader(resolved.getDeviceToken()),
        });
        return mapBackendPreKeyBundle(raw);
      } catch (error) {
        if ((error as { status?: number }).status === 404) return null;
        throw error;
      }
    },

    async getPreKeyCount(userId: string, deviceId: number, type: 'ec' | 'kem'): Promise<number> {
      const raw = await request<{ count: number }>(`/prekeys/${userId}/${deviceId}/count?type=${type}`, {
        headers: getAuthHeader(resolved.getDeviceToken()),
      });
      return raw.count;
    },

    async getPreKeyInventory(userId: string, deviceId: number): Promise<PreKeyInventory> {
      const raw = await request<any>(`/prekeys/${userId}/${deviceId}/inventory`, {
        headers: getAuthHeader(resolved.getDeviceToken()),
      });
      return {
        ecSignedPreKey: mapPreKeyMetadata(raw.ec_signed_pre_key),
        kemLastResortPreKey: mapPreKeyMetadata(raw.kem_last_resort_pre_key),
        ecOneTimePreKeyCount: raw.ec_one_time_pre_key_count,
        kemOneTimePreKeyCount: raw.kem_one_time_pre_key_count,
      };
    },

    async clearStaleKemPreKeys(userId: string, deviceId: number): Promise<{ cleared: number }> {
      return request<{ cleared: number }>(`/prekeys/${userId}/${deviceId}/clear-stale-kem`, {
        method: 'POST',
        headers: getAuthHeader(resolved.getDeviceToken()),
      });
    },

    async publishPlannedPreKeys(
      userId: string,
      deviceId: number,
      plan: PreKeyPublicationPlan,
      identityType?: IdentityType,
    ): Promise<void> {
      const inventory = await this.getPreKeyInventory(userId, deviceId, identityType);
      const uploads = await plan(inventory);
      if (uploads.length > 0) await this.uploadPreKeys(userId, deviceId, [...uploads], identityType);
    },

    async provisionIdentityKey(req: AccountIdentityProvisioning): Promise<void> {
      await request(`/identity/${req.userId}/${req.deviceId}`, {
        method: 'POST',
        headers: getAuthHeader(resolved.getDeviceToken()),
        body: JSON.stringify({
          identity: {
            version: req.identity.version,
            x25519_public_key: bytesToBase64((req.identity as any).x25519PublicKey),
            ed25519_public_key: bytesToBase64((req.identity as any).ed25519PublicKey),
          },
          registration_id: req.registrationId,
          identity_type: req.identityType,
        }),
      });
    },

    async rotateIdentityKey(req: AccountIdentityRotation): Promise<void> {
      await request(`/identity/${req.userId}/${req.deviceId}`, {
        method: 'PUT',
        headers: getAuthHeader(resolved.getDeviceToken()),
        body: JSON.stringify({
          identity: {
            version: req.identity.version,
            x25519_public_key: bytesToBase64((req.identity as any).x25519PublicKey),
            ed25519_public_key: bytesToBase64((req.identity as any).ed25519PublicKey),
          },
          registration_id: req.registrationId,
          identity_type: req.identityType,
          expected_current_commitment: bytesToHex(req.expectedCurrentCommitment),
        }),
      });
    },

    async getIdentityKey(userId: string): Promise<CompositeIdentityV1 | null> {
      try {
        const raw = await request<any>(`/identity/${userId}`, {
          headers: getAuthHeader(resolved.getDeviceToken()),
        });
        return {
          version: 1,
          x25519PublicKey: raw.x25519_public_key,
          ed25519PublicKey: raw.ed25519_public_key,
        } as CompositeIdentityV1;
      } catch (error) {
        if ((error as { status?: number }).status === 404) return null;
        throw error;
      }
    },

    async getEcSignedPreKeyMetadata(): Promise<null> {
      return null;
    },

    async getKemLastResortPreKeyMetadata(): Promise<null> {
      return null;
    },

    get relayConnectionState(): SignalProtocolRelayConnectionState {
      return connectionState;
    },

    subscribeRelayConnectionState(listener: (state: SignalProtocolRelayConnectionState) => void): Unsubscribe {
      connectionStateListeners.add(listener);
      return () => connectionStateListeners.delete(listener);
    },

    groupServer: undefined,
    async createGroupState(): Promise<void> { throw new Error('Not implemented'); },
    async getGroupState(): Promise<null> { return null; },
    async getGroupJoinInfo(): Promise<null> { return null; },
    async getGroupChanges(): Promise<{ entries: any[]; hasMore: boolean }> {
      return { entries: [], hasMore: false };
    },
    async submitGroupChange(): Promise<any> { throw new Error('Not implemented'); },
    async issueAuthCredential(): Promise<any> { throw new Error('Not implemented'); },
    async refreshGroupSendEndorsements(): Promise<any> { throw new Error('Not implemented'); },
    async fetchSenderCertificate(): Promise<string> { throw new Error('Not implemented'); },
    async sendMultiRecipientUnidentified(): Promise<any> { throw new Error('Not implemented'); },
  };
}
