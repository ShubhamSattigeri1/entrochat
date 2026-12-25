/**
 * Phase 11J - Independent Alice and Bob Browser Sessions
 * 
 * This frontend connects to the real EntroChat backend (FastAPI) and supports
 * independent browser sessions for Alice and Bob with proper authentication,
 * device registration, and E2EE messaging.
 */

import {
  createSignalProtocolClient,
  ProtocolAddress,
  SafetyNumber,
  EncryptionError,
  UntrustedIdentityError,
  ContentRecoveryPolicy,
  ContentHint,
  SignalProtocolClient,
  PostQuantumPolicy,
  BraidPolicy,
} from '@open-e2ee/signal-protocol-sdk';
import { IndexedDbSignalProtocolStore } from '@open-e2ee/signal-protocol-sdk/local/store/web';
import { 
  generateIdentityKeyPair, 
  generateEcSignedPreKey, 
  generateEcOneTimePreKeys, 
  generateEcSignedPreKeyId,
  generateKemOneTimePreKeys,
} from '@open-e2ee/signal-protocol-sdk/keys';

// ============================================================================
// Configuration
// ============================================================================

const API_BASE = 'http://localhost:8000/api';  // Backend API
const WS_BASE = 'ws://localhost:8000';  // Backend WebSocket endpoint

// Participant configurations
const PARTICIPANTS: Record<string, { userId: string; deviceId: number; displayName: string }> = {
  alice: { userId: 'alice', deviceId: 1, displayName: 'Alice' },
  bob: { userId: 'bob', deviceId: 1, displayName: 'Bob' },
};

// ============================================================================
// Global State
// ============================================================================

let currentParticipant: 'alice' | 'bob' | null = null;
let selfParticipantId: string | null = null;
let peerParticipantId: string | null = null;
let client: SignalProtocolClient | null = null;
let websocket: WebSocket | null = null;
let deviceToken: string | null = null;
let enrollmentToken: string | null = null;
let wsTicket: string | null = null;
let conversationId: string | null = null;
let isConnected = false;
let relaySubscriptionActive = false;
let reconnectAttempts = 0;
const MAX_RECONNECT_ATTEMPTS = 5;

// ============================================================================
// IndexedDB Store (isolated per participant)
// ============================================================================

async function createIsolatedStore(databaseName: string): Promise<IndexedDbSignalProtocolStore> {
  const store = new IndexedDbSignalProtocolStore();
  const configurable = store as unknown as { dbName: string; storeIdentity: string };
  configurable.dbName = databaseName;
  configurable.storeIdentity = databaseName;
  await store.initialize();
  return store;
}

// ============================================================================
// UI Helpers
// ============================================================================

type LogType = 'info' | 'success' | 'error' | 'warning' | 'system';

function logDebug(message: string, type: LogType = 'info') {
  const timestamp = new Date().toISOString().split('T')[1].split('.')[0];
  const entry = document.createElement('div');
  entry.textContent = `[${timestamp}] ${message}`;
  entry.className = type;
  const logEl = document.getElementById('debug-log');
  if (logEl) {
    logEl.appendChild(entry);
    logEl.scrollTop = logEl.scrollHeight;
  }
  console.log(`[${new Date().toISOString()}] [${type.toUpperCase()}] ${message}`);
}

function showError(message: string) {
  const existing = document.querySelector('.error-toast');
  if (existing) existing.remove();
  
  const toast = document.createElement('div');
  toast.className = 'error-toast';
  toast.textContent = message;
  document.body.appendChild(toast);
  setTimeout(() => toast.remove(), 5000);
}

function setLoading(show: boolean) {
  const overlay = document.getElementById('loading-overlay');
  if (overlay) overlay.classList.toggle('hidden', !show);
}

function setConnectionStatus(status: 'connected' | 'connecting' | 'disconnected' | 'error', text?: string) {
  const statusEl = document.getElementById('connection-status');
  const textEl = document.getElementById('status-text');
  if (statusEl && textEl) {
    statusEl.className = `connection-status ${status}`;
    textEl.textContent = text || status;
  }
}

function addMessage(content: string, type: 'sent' | 'received' | 'system', meta?: string) {
  const messagesArea = document.getElementById('messages-area');
  if (!messagesArea) return;
  
  const entry = document.createElement('div');
  entry.className = `message ${type}`;
  
  const timestamp = new Date().toISOString().split('T')[1].split('.')[0];
  const metaText = meta ? `<div class="meta">${meta}</div>` : '';
  
  const direction = type === 'sent' ? '→' : type === 'received' ? '←' : '•';
  entry.innerHTML = `
    <div>${direction} ${escapeHtml(content)}</div>
    ${metaText ? `<div class="meta">${timestamp} ${metaText}</div>` : ''}
  `;
  
  messagesArea.appendChild(entry);
  messagesArea.scrollTop = messagesArea.scrollHeight;

  if (conversationId) {
    const key = `entrochat.phase11j.transcript.${conversationId}`;
    const stored = JSON.parse(localStorage.getItem(key) || '[]');
    stored.push({ content, type, meta });
    localStorage.setItem(key, JSON.stringify(stored.slice(-200)));
  }
}

function restoreTranscript() {
  if (!conversationId) return;
  const key = `entrochat.phase11j.transcript.${conversationId}`;
  const stored = JSON.parse(localStorage.getItem(key) || '[]');
  const messagesArea = document.getElementById('messages-area');
  if (!messagesArea) return;
  for (const message of stored) {
    const entry = document.createElement('div');
    entry.className = `message ${message.type}`;
    const direction = message.type === 'sent' ? '→' : message.type === 'received' ? '←' : '•';
    entry.innerHTML = `<div>${direction} ${escapeHtml(message.content)}</div><div class="meta">${message.meta || ''}</div>`;
    messagesArea.appendChild(entry);
  }
}

function escapeHtml(text: string): string {
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}

function updateParticipantList(participants: Array<{ userId: string; deviceId: number; online: boolean }>) {
  const listEl = document.getElementById('participant-list');
  if (!listEl) return;
  
  listEl.innerHTML = participants.map(p => `
    <div class="participant-item">
      <span class="name">${p.userId}:${p.deviceId}</span>
      <span class="status ${p.online ? 'online' : 'offline'}">${p.online ? 'Online' : 'Offline'}</span>
    </div>
  `).join('');
}

// ============================================================================
// API Helpers
// ============================================================================

async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(deviceToken ? { Authorization: `Bearer ${deviceToken}` } : {}),
      ...(options.headers || {}),
    },
  });
  
  if (!response.ok) {
    const body = await response.json().catch(() => ({ error: { detail: 'Unknown error' } }));
    const error = new Error(body.error?.detail || `HTTP ${response.status}`) as Error & { status: number };
    error.status = response.status;
    throw error;
  }
  if (response.status === 204) return undefined as T;
  return response.json();
}

// ============================================================================
// Authentication Flow
// ============================================================================

async function createDeviceToken(userId: string, deviceId: number): Promise<string> {
  const response = await apiRequest<{ device_token: string; expires_in_seconds: number }>(
    '/v1/auth/device-token',
    {
      method: 'POST',
      body: JSON.stringify({
        user_id: userId,
        device_id: deviceId,
        credentials: { enrollment_token: enrollmentToken },
      }),
    }
  );
  return response.device_token;
}

async function createWsTicket(deviceToken: string, convId: string): Promise<string> {
  const response = await apiRequest<{ ws_ticket: string; expires_in_seconds: number }>(
    '/v1/ws/ticket',
    {
      method: 'POST',
      body: JSON.stringify({ device_token: deviceToken, conversation_id: convId }),
    }
  );
  return response.ws_ticket;
}

async function registerDevice(userId: string, deviceId: number, deviceType: string): Promise<void> {
  try {
    await apiRequest(
      `/v1/devices/${userId}`,
      {
        method: 'POST',
        body: JSON.stringify({ device_id: deviceId, device_type: deviceType }),
      }
    );
  } catch (error: any) {
    const message = String(error.message);
    if (!message.includes('409') && !message.includes('already registered')) throw error;
  }
}

async function provisionIdentityKey(userId: string, deviceId: number, identity: any, registrationId: number): Promise<void> {
  await apiRequest(
    `/v1/identity/${userId}/${deviceId}`,
    {
      method: 'POST',
      body: JSON.stringify({ identity, registration_id: registrationId }),
    }
  );
}

async function uploadPrekeys(userId: string, deviceId: number, keys: any[]): Promise<void> {
  await apiRequest(
    `/v1/prekeys/${userId}/${deviceId}`,
    {
      method: 'POST',
      body: JSON.stringify(keys),
    }
  );
}

async function fetchPrekeyBundle(userId: string, deviceId: number, fetcherUserId: string): Promise<any> {
  try {
    return await apiRequest(
      `/v1/prekeys/${userId}/${deviceId}/bundle?fetcher=${fetcherUserId}`,
      { method: 'GET' }
    );
  } catch (err: any) {
    // Return null for 404 (prekey bundle not ready yet) instead of throwing
    if (err.status === 404 || err.message?.toLowerCase().includes('not found')) {
      return null;
    }
    throw err;
  }
}

// Map backend snake_case PreKeyBundleResponse to SDK camelCase PreKeyBundle format
// Note: SDK branded types (PublicKey, Signature, etc.) are compile-time only - at runtime they're just base64 strings
function mapBundleToSdk(raw: any): any {
  if (!raw) return null;
  
  // Debug: log the raw bundle
  logDebug(`Raw bundle keys: ${Object.keys(raw).join(', ')}`, 'info');
  if (raw.identity) {
    logDebug(`Raw identity: x25519=${raw.identity.x25519_public_key?.slice(0,20)}..., ed25519=${raw.identity.ed25519_public_key?.slice(0,20)}...`, 'info');
  }
  if (raw.ec_signed_pre_key) {
    logDebug(`Raw ec_signed_pre_key: key_id=${raw.ec_signed_pre_key.key_id}, has_pub=${!!raw.ec_signed_pre_key.public_key}, has_sig=${!!raw.ec_signed_pre_key.signature}`, 'info');
  }
  if (raw.one_time_pre_keys) {
    logDebug(`Raw one_time_pre_keys count: ${raw.one_time_pre_keys.length}`, 'info');
  }
  if (raw.kem_one_time_pre_key) {
    logDebug(`Raw kem_one_time_pre_key: key_id=${raw.kem_one_time_pre_key.key_id}`, 'info');
  }
  if (raw.kem_last_resort_pre_key) {
    logDebug(`Raw kem_last_resort_pre_key: key_id=${raw.kem_last_resort_pre_key.key_id}`, 'info');
  }
  
  const mapped: any = {
    registrationId: raw.registration_id,
    deviceId: raw.device_id,
    identity: {
      version: 1,
      // SDK branded types are just base64 strings at runtime
      x25519PublicKey: raw.identity?.x25519_public_key as unknown as any,
      ed25519PublicKey: raw.identity?.ed25519_public_key as unknown as any,
    },
  };
  
  // EC signed prekey
  if (raw.ec_signed_pre_key) {
    mapped.ecSignedPreKey = {
      keyId: raw.ec_signed_pre_key.key_id,
      publicKey: raw.ec_signed_pre_key.public_key as unknown as any,
      signature: raw.ec_signed_pre_key.signature as unknown as any,
    };
  }
  
  // EC one-time prekey (SDK takes single optional key)
  if (raw.one_time_pre_keys && raw.one_time_pre_keys.length > 0) {
    const pk = raw.one_time_pre_keys[0];
    mapped.ecOneTimePreKey = {
      keyId: pk.key_id,
      publicKey: pk.public_key as unknown as any,
    };
  }
  
  // KEM one-time prekey
  if (raw.kem_one_time_pre_key) {
    mapped.kemOneTimePreKey = {
      keyId: raw.kem_one_time_pre_key.key_id,
      publicKey: raw.kem_one_time_pre_key.public_key as unknown as any,
      signature: raw.kem_one_time_pre_key.signature as unknown as any,
    };
  }
  
  // KEM last resort prekey
  if (raw.kem_last_resort_pre_key) {
    mapped.kemLastResortPreKey = {
      keyId: raw.kem_last_resort_pre_key.key_id,
      publicKey: raw.kem_last_resort_pre_key.public_key as unknown as any,
      signature: raw.kem_last_resort_pre_key.signature as unknown as any,
    };
  }
  
  return mapped;
}

interface ParticipantCredential {
  id: string;
  enrollmentToken: string;
}

async function createOrGetParticipant(displayName: string): Promise<ParticipantCredential> {
  // Try to create participant
  try {
    const response = await apiRequest<{ id: string; enrollment_token: string }>(
      '/participants',
      {
        method: 'POST',
        body: JSON.stringify({ display_name: displayName }),
      }
    );
    return { id: response.id, enrollmentToken: response.enrollment_token };
  } catch (err: any) {
    // If participant already exists (409 Conflict), look it up
    if (err.message?.includes('409') || err.message?.includes('already exists') || err.message?.includes('duplicate')) {
      logDebug(`Participant ${displayName} already exists, looking up...`, 'warning');
      const response = await apiRequest<{ id: string }[]>(
        `/participants?display_name=${encodeURIComponent(displayName)}`,
        { method: 'GET' }
      );
      if (response.length > 0) {
        throw new Error('An existing participant requires its original enrollment credential');
      }
    }
    throw err;
  }
}

async function createConversation(participantId: string): Promise<string> {
  const response = await apiRequest<{ id: string }>(
    '/conversations',
    {
      method: 'POST',
      body: JSON.stringify({ participant_id: participantId }),
    }
  );
  return response.id;
}

async function createConversationBetween(participantIdA: string, participantIdB: string): Promise<string> {
  const response = await apiRequest<{ id: string }>(
    '/conversations/between',
    {
      method: 'POST',
      body: JSON.stringify({ participant_ids: [participantIdA, participantIdB] }),
    }
  );
  return response.id;
}

async function joinConversation(conversationId: string, participantId: string): Promise<void> {
  await apiRequest(
    `/conversations/${conversationId}/join`,
    {
      method: 'POST',
      body: JSON.stringify({ participant_id: participantId }),
    }
  );
}

async function getConversationHistory(conversationId: string, participantId: string): Promise<any[]> {
  return apiRequest(
    `/conversations/${conversationId}/messages?participant_id=${participantId}&limit=50`,
    { method: 'GET' }
  );
}

// ============================================================================
// WebSocket Connection
// ============================================================================

function connectWebSocket(ticket: string, convId: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(`${WS_BASE}/api/v1/ws/conversations/${convId}?ticket=${ticket}`);
    websocket = ws;
    
    ws.onopen = () => {
      logDebug('WebSocket connected', 'success');
      isConnected = true;
      reconnectAttempts = 0;
      setConnectionStatus('connected', 'Connected');
      resolve();
    };
    
    ws.onclose = (event) => {
      logDebug(`WebSocket closed: ${event.code} ${event.reason}`, 'warning');
      isConnected = false;
      setConnectionStatus('disconnected', 'Disconnected');
      
      // Attempt reconnection only while this participant is still active.
      if (currentParticipant && deviceToken && reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
        reconnectAttempts++;
        setConnectionStatus('connecting', `Reconnecting... (${reconnectAttempts}/${MAX_RECONNECT_ATTEMPTS})`);
        setTimeout(() => {
          if (currentParticipant && deviceToken) {
            createWsTicket(deviceToken, conversationId!)
              .then(newTicket => connectWebSocket(newTicket, conversationId!))
              .catch(err => logDebug(`Reconnection failed: ${err}`, 'error'));
          }
        }, 2000 * reconnectAttempts);
      }
    };
    
    ws.onerror = (event) => {
      logDebug('WebSocket error', 'error');
      if (!isConnected) {
        reject(new Error('WebSocket connection failed'));
      }
    };
    
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        handleWebSocketMessage(data);
      } catch (err) {
        logDebug(`Failed to parse WebSocket message: ${err}`, 'error');
      }
    };
  });
}

function handleWebSocketMessage(data: any) {
  switch (data.type) {
    case 'connected':
      logDebug(`WebSocket authenticated as ${data.user_id}:${data.device_id}`, 'success');
      break;
    case 'new_envelope':
      if (!relaySubscriptionActive) handleIncomingEnvelope(data.envelope);
      break;
    case 'envelope_ack':
      logDebug(`Envelope acknowledged: ${data.message_id}`, 'success');
      break;
    case 'error':
      logDebug(`Server error: ${data.code} - ${data.detail}`, 'error');
      break;
  }
}

async function handleIncomingEnvelope(envelope: any) {
  if (!client) return;
  
  try {
    logDebug(`Received envelope from ${envelope.sender_user_id}:${envelope.sender_device_id}`, 'info');
    
    // Map backend snake_case envelope to SDK IncomingEnvelope format
    const mappedEnvelope = {
      id: envelope.id,
      senderUserId: envelope.sender_user_id,
      senderDeviceId: envelope.sender_device_id,
      ciphertext: envelope.ciphertext,
      timestamp: envelope.timestamp,
      serverTimestamp: envelope.server_timestamp,
      messageType: envelope.message_type,
      clientMessageId: envelope.client_message_id,
      contentHint: envelope.content_hint,
    };
    
    // The batch receive path handles both content and retry_request envelopes.
    const result = await (client as any).receiveIncomingEnvelopes([mappedEnvelope]);
    await Promise.all(result.processedMessageIds.map((id: string) =>
      apiRequest(`/v1/envelopes/${id}/delivered`, { method: 'POST' })
    ));
    await (client as any).processPendingReceives();
    
  } catch (err) {
    logDebug(`Failed to handle incoming envelope: ${err}`, 'error');
  }
}

function sendEnvelope(envelopeData: any) {
  if (!websocket || websocket.readyState !== WebSocket.OPEN) {
    throw new Error('WebSocket not connected');
  }
  
  websocket.send(JSON.stringify({
    type: 'send_envelope',
    envelope: envelopeData,
  }));
}

function markDelivered(envelopeId: string) {
  if (!websocket || websocket.readyState !== WebSocket.OPEN) return;
  
  websocket.send(JSON.stringify({
    type: 'mark_delivered',
    envelope_id: envelopeId,
  }));
}

// ============================================================================
// Relay Adapter (WebSocket + REST)
// ============================================================================

interface DeviceInfo {
  deviceId: number;
  registered: boolean;
  linked: boolean;
  enabled: boolean;
  deviceType?: string;
  encryptedDeviceName?: ArrayBuffer;
  lastSeenAt?: number | null;
  createdAt?: number;
  linkedAt?: number;
}

interface IncomingEnvelope {
  id: string;
  senderUserId: string;
  senderDeviceId: number;
  ciphertext: string;
  timestamp: number;
  serverTimestamp?: number;
  messageType?: string;
  clientMessageId?: string;
}

function createRelayAdapter(): any {
  let envelopeCallback: ((envelope: IncomingEnvelope) => void | Promise<void>) | null = null;
  let connectionState: 'connecting' | 'connected' | 'disconnected' | 'stopped' = 'stopped';
  const stateListeners = new Set<(state: typeof connectionState) => void>();

  function setConnectionState(newState: typeof connectionState) {
    connectionState = newState;
    stateListeners.forEach(listener => listener(newState));
  }

  return {
    // Get active devices for a user (for multi-device fanout)
    async getDevices(userId: string): Promise<DeviceInfo[]> {
      const response = await apiRequest<any[]>(
        `/v1/devices/${userId}/active`,
        { method: 'GET' }
      );
      return response.map(d => ({
        deviceId: d.device_id,
        registered: true,
        linked: d.device_id !== 1,
        enabled: true,
        deviceType: 'web',
        lastSeenAt: null,
        createdAt: Date.now(),
      }));
    },

    async getActiveDevices(userId: string): Promise<Array<{ userId: string; deviceId: number }>> {
      const response = await apiRequest<any[]>(`/v1/devices/${userId}/active`, { method: 'GET' });
      return response.map((device) => ({ userId: device.user_id, deviceId: device.device_id }));
    },

    // Send encrypted envelope
    async send(envelope: any): Promise<{
      messageId: string;
      serverTimestamp: number;
      duplicate?: boolean;
      expiresAt?: number;
      deviceSetChecked?: boolean;
      needsSync?: boolean;
    }> {
      // Map camelCase SDK Envelope -> backend snake_case EnvelopeSendRequest
      const payload = {
        conversation_id: conversationId,
        target_user_id: envelope.targetUserId,
        target_device_id: envelope.targetDeviceId,
        sender_user_id: envelope.senderUserId,
        sender_device_id: envelope.senderDeviceId,
        ciphertext: envelope.ciphertext,
        message_type: envelope.messageType || 'ciphertext',
        delivery_class: envelope.deliveryClass || 'user-visible',
        content_kind: envelope.contentKind,
        timestamp: envelope.timestamp,
        client_message_id: envelope.clientMessageId,
        recipient_registration_id: envelope.recipientRegistrationId,
        declared_device_ids: envelope.declaredDeviceIds,
        operation_epoch_milliseconds: envelope.operationEpochMilliseconds,
        content_hint: envelope.contentHint,
      };

      // Try WebSocket first, fall back to REST
      if (websocket && websocket.readyState === WebSocket.OPEN) {
        return new Promise((resolve, reject) => {
          const ws = websocket!;
          const clientMsgId = payload.client_message_id || crypto.randomUUID();
          payload.client_message_id = clientMsgId;

          const timeout = setTimeout(() => {
            ws.removeEventListener('message', handler);
            reject(new Error('Envelope ack timeout'));
          }, 10000);

          function handler(event: MessageEvent) {
            try {
              const data = JSON.parse(event.data);
              if (data.type === 'envelope_ack' && data.client_message_id === clientMsgId) {
                clearTimeout(timeout);
                ws.removeEventListener('message', handler);
                resolve({
                  messageId: data.message_id,
                  serverTimestamp: data.server_timestamp,
                  duplicate: data.duplicate,
                  deviceSetChecked: true,
                  needsSync: false,
                });
              } else if (data.type === 'error') {
                clearTimeout(timeout);
                ws.removeEventListener('message', handler);
                reject(new Error(`${data.code}: ${data.detail}`));
              }
            } catch {
              // Ignore parse errors
            }
          }

          ws.addEventListener('message', handler);
          ws.send(JSON.stringify({
            type: 'send_envelope',
            envelope: payload,
          }));
        });
      }

      // Fallback to REST API
      const response = await apiRequest<{
        message_id: string;
        server_timestamp: number;
        duplicate: boolean;
        expires_at: number;
        device_set_checked: boolean;
        needs_sync: boolean;
      }>('/v1/envelopes', {
        method: 'POST',
        body: JSON.stringify(payload),
      });

      return {
        messageId: response.message_id,
        serverTimestamp: response.server_timestamp,
        duplicate: response.duplicate,
        expiresAt: response.expires_at,
        deviceSetChecked: response.device_set_checked,
        needsSync: response.needs_sync,
      };
    },

    // Subscribe to incoming envelopes
    subscribe(
      userId: string,
      deviceId: number,
      onEnvelope: (envelope: IncomingEnvelope) => void | Promise<void>,
      options?: { onBatchStart?: () => void; onBatchEnd?: () => void }
    ): () => void {
      envelopeCallback = onEnvelope;
      relaySubscriptionActive = true;
      setConnectionState('connected');

      // Handle existing WebSocket messages
      const handleEnvelope = (data: any) => {
        if (data.type === 'new_envelope' && data.envelope) {
          const env = data.envelope;
          const mapped: IncomingEnvelope = {
            id: env.id,
            senderUserId: env.sender_user_id,
            senderDeviceId: env.sender_device_id,
            ciphertext: env.ciphertext,
            timestamp: env.timestamp,
            serverTimestamp: env.server_timestamp,
            messageType: env.message_type,
            clientMessageId: env.client_message_id,
          };
          envelopeCallback?.(mapped);
        }
      };

      if (websocket) {
        websocket.addEventListener('message', (event) => {
          try {
            const data = JSON.parse(event.data);
            handleEnvelope(data);
          } catch {}
        });
      }

      return () => {
        envelopeCallback = null;
        relaySubscriptionActive = false;
        setConnectionState('disconnected');
      };
    },

    async fetchPreKeyBundle(userId: string, deviceId: number, fetcherUserId?: string): Promise<any> {
      const bundle = await fetchPrekeyBundle(userId, deviceId, fetcherUserId ?? selfParticipantId!);
      return mapBundleToSdk(bundle);
    },

    async getIdentityKey(userId: string): Promise<any> {
      const identity = await apiRequest<any>(`/v1/identity/${userId}`, { method: 'GET' });
      return {
        version: 1,
        x25519PublicKey: identity.x25519_public_key,
        ed25519PublicKey: identity.ed25519_public_key,
      };
    },

    // Mark envelope as delivered
    async markDelivered(envelopeId: string): Promise<void> {
      if (websocket && websocket.readyState === WebSocket.OPEN) {
        websocket.send(JSON.stringify({
          type: 'mark_delivered',
          envelope_id: envelopeId,
        }));
      } else {
        await apiRequest(`/v1/envelopes/${envelopeId}/delivered`, { method: 'POST' });
      }
    },

    // Register device (not used for linked devices in this setup)
    async registerDevice(userId: string, device: any): Promise<number> {
      // Not needed - we pre-register via REST
      return device.deviceId || 1;
    },

    // Connection state
    get relayConnectionState() {
      return connectionState;
    },

    subscribeRelayConnectionState(listener: (state: typeof connectionState) => void): () => void {
      stateListeners.add(listener);
      // Immediately notify of current state
      listener(connectionState);
      return () => stateListeners.delete(listener);
    },
  };
}

// ============================================================================
// Signal Protocol Client Setup
// ============================================================================

async function initializeClient(userId: string, deviceId: number): Promise<SignalProtocolClient> {
  const dbName = `entrochat-${currentParticipant ?? userId}-phase11j`;
  const storage = await createIsolatedStore(dbName);
  const relay = createRelayAdapter();
  
  const signalClient = await createSignalProtocolClient({
    identity: { userId, deviceId },
    adapters: { storage, relay },
    protocol: {
      postQuantum: PostQuantumPolicy.Required,
      braid: BraidPolicy.Required,
      contentRecovery: {
        mode: 'allow-co-located-key' as const,
        retentionMs: 14 * 24 * 60 * 60 * 1000,
        isCurrentMember: async () => true,
      } as ContentRecoveryPolicy,
    },
    onProgress: ({ stage, percent, message }) => {
      logDebug(`${stage}: ${percent}% - ${message}`, 'system');
    },
  });
  
  // Register hooks
  signalClient.registerHook('onMessageDecrypted', (envelope: any) => {
    const sender = `${envelope.senderId}:${envelope.senderDeviceId}`;
    const content = typeof envelope.content === 'string' ? envelope.content : JSON.stringify(envelope.content);
    addMessage(content, 'received', `from ${sender}`);
    logDebug(`Decrypted message from ${sender}`, 'success');
  });
  
  signalClient.registerHook('onSendOutcome', (event: any) => {
    logDebug(`Send outcome: ${event.outcome} for ${event.clientMessageId}${event.error ? ` (${event.error})` : ''}`, 
      event.outcome === 'completed' ? 'success' : 'error');
  });
  
  signalClient.registerHook('onIdentityChanged', (event: any) => {
    logDebug(`Identity changed for ${event.userId}: ${event.trustState}`, 'warning');
  });
  
  signalClient.registerHook('onKeyTransparencyFailure', (event: any) => {
    logDebug(`Key transparency failure: ${event.error}`, 'error');
  });
  
  signalClient.registerHook('onDeliveryError', (event: any) => {
    logDebug(`Delivery error for ${event.envelopeId}: ${event.error}`, 'error');
  });
  
  return signalClient;
}

// Connect Signal Protocol client: register device, upload prekeys, start relay
async function connectClient(signalClient: SignalProtocolClient, userId: string, deviceId: number): Promise<void> {
  // Register device, provision identity, and upload prekeys via REST
  // The relay adapter handles envelope send/subscribe/delivery
  const storage = (signalClient as any)._storage;
  
  // 1. Register device
  await registerDevice(userId, deviceId, 'web');
  logDebug('Device registered', 'success');
  
  // 2. Provision identity key
  const identityKey = await storage.getIdentityKey('aci');
  const dhPublicKey = identityKey.dhKey.publicKey as unknown as Uint8Array | string;
  const signingPublicKey = identityKey.signingKey.publicKey as unknown as Uint8Array | string;
  const toBase64 = (value: Uint8Array | string) => {
    if (typeof value === 'string') return value;
    let binary = '';
    for (const byte of value) binary += String.fromCharCode(byte);
    return btoa(binary);
  };
  const identity = {
    version: 1,
    x25519_public_key: toBase64(dhPublicKey),
    ed25519_public_key: toBase64(signingPublicKey),
  };
  await provisionIdentityKey(userId, deviceId, identity, identityKey.registrationId as unknown as number);
  logDebug('Identity key provisioned', 'success');
  
  // 3. Manually generate EC prekeys using SDK's key generation functions
  logDebug('Generating EC prekeys manually...', 'info');
  
  // Reuse the existing signed prekey across refreshes so pending prekey
  // messages remain decryptable. Generate and store one only when absent.
  let ecSignedPreKey = await storage.getEcSignedPreKey(undefined, 'aci');
  if (!ecSignedPreKey) {
    const ecSignedPreKeyId = await generateEcSignedPreKeyId();
    ecSignedPreKey = await generateEcSignedPreKey(identityKey, ecSignedPreKeyId);
    await storage.storeEcSignedPreKey(ecSignedPreKey, 'aci');
    logDebug(`Generated and stored EC signed prekey: keyId=${ecSignedPreKey.keyId}`, 'success');
  } else {
    logDebug(`Reusing EC signed prekey: keyId=${ecSignedPreKey.keyId}`, 'success');
  }
  
  // Generate EC one-time prekeys (20 keys)
  const ecOneTimePreKeys = await generateEcOneTimePreKeys(20, 1);
  await storage.storeEcOneTimePreKeys(ecOneTimePreKeys, 'aci');
  logDebug(`Generated and stored ${ecOneTimePreKeys.length} EC one-time prekeys`, 'success');
  
  const prekeys: any[] = [];
  
  // EC signed prekey
  // publicKey and signature are already base64 strings in the SDK
  logDebug(`EC signed prekey: key_id=${ecSignedPreKey.keyId}, public_key len=${ecSignedPreKey.publicKey.length}, signature len=${ecSignedPreKey.signature?.length || 0}`, 'info');
  if (!ecSignedPreKey.publicKey || ecSignedPreKey.publicKey.length < 10) {
    logDebug('WARNING: EC signed prekey has invalid public key!', 'error');
  }
  if (!ecSignedPreKey.signature || ecSignedPreKey.signature.length < 10) {
    logDebug('WARNING: EC signed prekey has invalid signature!', 'error');
  }
  prekeys.push({
    type: 'ecSignedPreKey',
    key_id: ecSignedPreKey.keyId,
    public_key: ecSignedPreKey.publicKey,
    signature: ecSignedPreKey.signature,
  });
  
  // EC one-time prekeys
  // publicKey is already a base64 string in the SDK
  logDebug(`Generated ${ecOneTimePreKeys.length} EC one-time prekeys`, 'success');
  if (ecOneTimePreKeys.length === 0) {
    logDebug('WARNING: No EC one-time prekeys generated!', 'error');
  }
  for (const pk of ecOneTimePreKeys) {
    logDebug(`EC one-time prekey: key_id=${pk.keyId}, public_key len=${pk.publicKey.length}`, 'info');
    if (!pk.publicKey || pk.publicKey.length < 10) {
      logDebug(`WARNING: EC prekey ${pk.keyId} has invalid public key!`, 'error');
    }
    prekeys.push({
      type: 'ecPreKey',
      key_id: pk.keyId,
      public_key: pk.publicKey,
    });
  }
  
  // KEM one-time prekeys - generate them manually
  logDebug('Generating KEM one-time prekeys...', 'info');
  const kemOneTimePreKeys = await generateKemOneTimePreKeys(identityKey, 20);
  await storage.storeKemOneTimePreKeys(kemOneTimePreKeys, 'aci');
  logDebug(`Generated and stored ${kemOneTimePreKeys.length} KEM one-time prekeys`, 'success');
  if (kemOneTimePreKeys.length === 0) {
    logDebug('WARNING: No KEM one-time prekeys generated!', 'error');
  }
  for (const pk of kemOneTimePreKeys) {
    logDebug(`KEM prekey ${pk.keyId}: public_key len=${pk.publicKey.length}, signature len=${pk.signature?.length || 0}`, 'info');
    // Ensure signature exists - SDK may not always include it
    const signature = pk.signature || '';
    if (!signature) {
      logDebug(`WARNING: KEM prekey ${pk.keyId} has no signature!`, 'warning');
    }
    prekeys.push({
      type: 'kemOneTimePreKey',
      key_id: pk.keyId,
      // publicKey and signature are already base64 strings
      public_key: pk.publicKey,
      signature: signature,
    });
  }
  
  // KEM last resort prekey
  const kemLastResortPreKeyFinal = await storage.getKyberPreKey('aci');
  if (kemLastResortPreKeyFinal) {
    // publicKey and signature are already base64 strings in the SDK
    const signature = kemLastResortPreKeyFinal.signature || '';
    if (!signature) {
      logDebug('WARNING: KEM last resort prekey has no signature!', 'warning');
    }
    prekeys.push({
      type: 'kemLastResortPreKey',
      key_id: kemLastResortPreKeyFinal.keyId,
      public_key: kemLastResortPreKeyFinal.publicKey,
      signature: signature,
    });
  }
  
  const validPrekeys = prekeys.filter((key) =>
    Number.isInteger(key.key_id) && key.key_id >= 1 && key.public_key?.length >= 10 &&
    (key.type === 'ecPreKey' || key.signature?.length >= 10)
  );
  logDebug(`Total valid prekeys to upload: ${validPrekeys.length}`, 'info');
  if (validPrekeys.length > 0) {
    await uploadPrekeys(userId, deviceId, validPrekeys);
    logDebug(`Uploaded ${validPrekeys.length} prekeys`, 'success');
  } else {
    throw new Error('No valid prekeys were generated');
  }
  
  // 4. Start relay subscription for incoming messages (uses relay adapter's subscribe)
  signalClient.startRelaySubscription();

  // Pull durable pending envelopes after every connection, including offline
  // messages that arrived while this browser was closed.
  const pending = await apiRequest<{ envelopes: any[] }>(
    `/v1/envelopes/pull?since=0&device_id=${deviceId}&user_id=${encodeURIComponent(userId)}`
  );
  if (pending.envelopes.length > 0) {
    const mapped = pending.envelopes.map((envelope) => ({
      id: envelope.id,
      senderUserId: envelope.sender_user_id,
      senderDeviceId: envelope.sender_device_id,
      ciphertext: envelope.ciphertext,
      timestamp: envelope.timestamp,
      serverTimestamp: envelope.server_timestamp,
      messageType: envelope.message_type,
      clientMessageId: envelope.client_message_id,
      contentHint: envelope.content_hint,
    }));
    const result = await (signalClient as any).receiveIncomingEnvelopes(mapped);
    await Promise.all(result.processedMessageIds.map((id: string) =>
      apiRequest(`/v1/envelopes/${id}/delivered`, { method: 'POST' })
    ));
    await (signalClient as any).processPendingReceives();
  }
  logDebug('Client connected and subscribed to relay', 'success');
}

// Phase 1: Setup client, register device, upload identity and prekeys, connect WebSocket
async function initializeParticipantPhase1(participant: 'alice' | 'bob'): Promise<void> {
  const { userId, deviceId, displayName } = PARTICIPANTS[participant];
  
  logDebug(`Phase 1: Initializing ${displayName} (${userId}:${deviceId})...`, 'system');
  
  try {
    // 1. Resolve participant UUIDs and the original enrollment credential.
    logDebug('Step 1: Resolving participant UUIDs...', 'info');
    const selfDisplayName = displayName;
    const otherDisplayName = participant === 'alice' ? 'Bob' : 'Alice';
    const credentialKey = `entrochat.phase11j.credentials.${participant}`;
    const preResolved = (window as any).preResolvedParticipantIds;
    const saved = localStorage.getItem(credentialKey);
    if (preResolved) {
      logDebug('Using test-provided participant credentials', 'info');
      selfParticipantId = participant === 'alice' ? preResolved.aliceId : preResolved.bobId;
      peerParticipantId = participant === 'alice' ? preResolved.bobId : preResolved.aliceId;
      enrollmentToken = participant === 'alice'
        ? preResolved.aliceEnrollmentToken
        : preResolved.bobEnrollmentToken;
    } else if (saved) {
      logDebug('Restoring participant credentials from browser storage', 'info');
      const credentials = JSON.parse(saved);
      selfParticipantId = credentials.selfId;
      peerParticipantId = credentials.peerId;
      enrollmentToken = credentials.enrollmentToken;
    } else {
      logDebug('Creating new participant credentials', 'info');
      const selfCredential = await createOrGetParticipant(selfDisplayName);
      const peerCredential = await createOrGetParticipant(otherDisplayName);
      selfParticipantId = selfCredential.id;
      peerParticipantId = peerCredential.id;
      enrollmentToken = selfCredential.enrollmentToken;
    }
    if (!selfParticipantId || !peerParticipantId || !enrollmentToken) {
      throw new Error('Participant enrollment credential is unavailable');
    }
    localStorage.setItem(credentialKey, JSON.stringify({
      selfId: selfParticipantId,
      peerId: peerParticipantId,
      enrollmentToken,
    }));
    logDebug('Participant identity resolved with independent enrollment', 'success');
    
    // 2. Create Signal Protocol client with isolated storage (using UUID as address)
    logDebug('Step 2: Creating Signal Protocol client...', 'info');
    client = await initializeClient(selfParticipantId!, deviceId);
    logDebug('Step 2 complete', 'success');
    
    // 3. Create device token for authentication using participant UUID
    logDebug('Step 3: Creating device token...', 'info');
    deviceToken = await createDeviceToken(selfParticipantId!, deviceId);
    logDebug('Device token created', 'success');
    await registerDevice(selfParticipantId!, deviceId, 'web');
    logDebug('Device registered before WebSocket authentication', 'success');
    
    // 4. Create or find shared conversation with both participants
    logDebug('Step 4: Creating shared conversation...', 'info');
    conversationId = await createConversationBetween(selfParticipantId!, peerParticipantId!);
    logDebug(`Conversation created: ${conversationId}`, 'success');
    
    // 5. Join the conversation as the current participant
    logDebug('Step 5: Joining conversation...', 'info');
    await joinConversation(conversationId!, selfParticipantId!);
    logDebug(`Joined conversation as ${selfParticipantId}`, 'success');
    
    // 6. Create WebSocket ticket
    logDebug('Step 6: Creating WebSocket ticket...', 'info');
    wsTicket = await createWsTicket(deviceToken!, conversationId!);
    logDebug('WebSocket ticket created', 'success');
    
    // 7. Connect WebSocket
    logDebug('Step 7: Connecting WebSocket...', 'info');
    await connectWebSocket(wsTicket!, conversationId!);
    logDebug('WebSocket connected', 'success');
    
    // 8. Connect Signal Protocol client (register device, upload prekeys, start relay)
    logDebug('Step 8: Connecting Signal Protocol client...', 'info');
    await connectClient(client!, selfParticipantId!, deviceId);
    logDebug('Signal client connected', 'success');
    
    logDebug(`${displayName} Phase 1 complete - ready for session establishment`, 'success');
    
  } catch (err) {
    logDebug(`Phase 1 initialization failed: ${err}`, 'error');
    showError(`Failed to initialize Phase 1: ${err}`);
    throw err;
  }
}

// Phase 2: Establish session with peer (must be called after BOTH participants complete Phase 1)
async function initializeParticipantPhase2(participant: 'alice' | 'bob'): Promise<void> {
  const participantConfig = PARTICIPANTS[participant]!;
  const deviceId = participantConfig.deviceId;
  const displayName = participantConfig.displayName;
  
  // Use the UUIDs resolved in Phase 1
  const selfId = selfParticipantId!;
  const peerId = peerParticipantId!;
  
  if (!selfId || !peerId) {
    throw new Error('Participant UUIDs not resolved - Phase 1 must complete first');
  }
  
  logDebug(`Phase 2: Establishing session for ${displayName} (${selfId} -> ${peerId})...`, 'system');
  
  try {
    // Reuse an existing SDK session after refresh. Establish only when absent.
    const hasExistingSession = await client!.hasSession({ userId: peerId, deviceId: 1 });
    if (hasExistingSession) {
      logDebug(`Reusing existing session with ${peerId}`, 'success');
    } else {
      logDebug('Step 10: Fetching peer prekey bundle...', 'info');
      let bundle = null;
      for (let attempt = 1; attempt <= 15; attempt++) {
        bundle = await fetchPrekeyBundle(peerId, 1, selfId);
        if (bundle) {
          logDebug(`Fetched ${peerId}'s prekey bundle (attempt ${attempt})`, 'success');
          break;
        }
        logDebug(`Prekey bundle not ready, retrying... (attempt ${attempt}/15)`, 'warning');
        await new Promise(r => setTimeout(r, 3000));
      }
      if (!bundle) {
        // A participant may initialize before its peer joins. Lack of a peer
        // bundle must not discard the local identity or fail local startup.
        logDebug(`Peer prekey bundle is not available yet for ${peerId}`, 'warning');
      } else {
        const sdkBundle = mapBundleToSdk(bundle);
        logDebug(`Mapped bundle: registrationId=${sdkBundle.registrationId}, deviceId=${sdkBundle.deviceId}, hasIdentity=${!!sdkBundle.identity}`, 'info');
        logDebug(`  Has ecSigned=${!!sdkBundle.ecSignedPreKey}, ecOneTime=${!!sdkBundle.ecOneTimePreKey}, kemOneTime=${!!sdkBundle.kemOneTimePreKey}, kemLastResort=${!!sdkBundle.kemLastResortPreKey}`, 'info');
        try {
          await client!.establishSession({ userId: peerId, deviceId: 1 }, sdkBundle);
          logDebug(`Session established with ${peerId}`, 'success');
        } catch (err: any) {
          logDebug(`establishSession failed: ${err?.message || err}`, 'error');
          logDebug(`Bundle details: regId=${sdkBundle.registrationId}, deviceId=${sdkBundle.deviceId}, hasIdentity=${!!sdkBundle.identity}, hasEcSigned=${!!sdkBundle.ecSignedPreKey}, hasEcOneTime=${!!sdkBundle.ecOneTimePreKey}, hasKemOneTime=${!!sdkBundle.kemOneTimePreKey}, hasKemLastResort=${!!sdkBundle.kemLastResortPreKey}`, 'error');
          throw err;
        }
      }
    }
     
    // Restore the client-local transcript and any legacy plaintext history.
    restoreTranscript();
    const history = await getConversationHistory(conversationId!, selfId);
    for (const msg of history) {
      if (msg.content && !msg.is_e2ee) {
        const isOwn = msg.sender_id === selfId;
        addMessage(msg.content, isOwn ? 'sent' : 'received', 
          isOwn ? 'you' : msg.sender_display_name);
      }
    }
    
    // Update UI
    const titleEl = document.getElementById('chat-title');
    const deviceInfoEl = document.getElementById('device-info');
    const messageInput = document.getElementById('message-input') as HTMLInputElement;
    const sendBtn = document.getElementById('send-btn') as HTMLButtonElement;
    
    if (titleEl) titleEl.textContent = `EntroChat - ${displayName}`;
    if (deviceInfoEl) deviceInfoEl.innerHTML = `
      <span>User: ${selfId}</span>
      <span>Device: ${deviceId}</span>
      <span>Conv: ${conversationId?.slice(0, 8)}...</span>
    `;
    if (messageInput) messageInput.disabled = false;
    if (sendBtn) sendBtn.disabled = false;
    
    document.getElementById('login-screen')?.classList.add('hidden');
    document.getElementById('chat-screen')?.classList.remove('hidden');
    setConnectionStatus('connected', 'Connected');
    logDebug(`${displayName} fully initialized and ready`, 'success');
    
  } catch (err) {
    logDebug(`Phase 2 initialization failed: ${err}`, 'error');
    showError(`Failed to initialize Phase 2: ${err}`);
    throw err;
  }
}

// Backward compatibility: full initialization (both phases)
async function initializeParticipant(participant: 'alice' | 'bob'): Promise<void> {
  await initializeParticipantPhase1(participant);
  await initializeParticipantPhase2(participant);
}

// ============================================================================
// Messaging
// ============================================================================

async function sendMessage() {
  const input = document.getElementById('message-input') as HTMLInputElement;
  if (!input || !client) return;
  
  const message = input.value.trim();
  if (!message) return;
  
  // Use peer UUID from Phase 1
  const peerUserId = peerParticipantId;
  if (!peerUserId) {
    logDebug('Peer participant ID not available', 'error');
    return;
  }
  
  try {
    input.value = '';
    input.disabled = true;
    const sendBtn = document.getElementById('send-btn') as HTMLButtonElement;
    if (sendBtn) sendBtn.disabled = true;
    
    logDebug(`Sending message to ${peerUserId}`, 'system');
    
    const result = await client.send(peerUserId, message, {
      contentHint: ContentHint.Resendable,
    });
    
    addMessage(message, 'sent', `id: ${result.messageId.slice(0, 8)}...`);
    logDebug(`Message sent (id: ${result.messageId}, devices: ${result.recipientDeviceCount})`, 'success');
    
  } catch (err) {
    if (err instanceof UntrustedIdentityError) {
      logDebug(`Untrusted identity: ${err.untrustedAddress}`, 'error');
      showError('Untrusted identity - verify safety number');
    } else if (err instanceof EncryptionError) {
      logDebug(`Encryption error: ${err.code} - ${err.message}`, 'error');
      showError(`Encryption error: ${err.message}`);
    } else {
      logDebug(`Send failed: ${err}`, 'error');
      showError(`Send failed: ${err}`);
    }
  } finally {
    input.disabled = false;
    const sendBtn = document.getElementById('send-btn') as HTMLButtonElement;
    if (sendBtn) sendBtn.disabled = false;
    input.focus();
  }
}

async function disconnect() {
  if (client) {
    try {
      client.stopRelaySubscription();
      await client.stop();
      logDebug('Client stopped', 'system');
    } catch (err) {
      logDebug(`Disconnect error: ${err}`, 'error');
    }
  }
  
  if (websocket) {
    websocket.close();
    websocket = null;
  }
  
  isConnected = false;
  reconnectAttempts = MAX_RECONNECT_ATTEMPTS;
  client = null;
  deviceToken = null;
  wsTicket = null;
  conversationId = null;
  
  // Reset UI
  document.getElementById('chat-screen')?.classList.add('hidden');
  document.getElementById('login-screen')?.classList.remove('hidden');
  currentParticipant = null;
  
  // Clear message input
  const input = document.getElementById('message-input') as HTMLInputElement;
  if (input) input.value = '';
  
  // Clear messages
  const messagesArea = document.getElementById('messages-area');
  if (messagesArea) messagesArea.innerHTML = '';
  
  // Clear participant selection
  document.querySelectorAll('.participant-card').forEach(card => {
    card.classList.remove('selected');
  });
  
  const continueBtn = document.getElementById('continue-btn') as HTMLButtonElement;
  if (continueBtn) continueBtn.disabled = true;
  
  setConnectionStatus('disconnected', 'Disconnected');
  logDebug('Disconnected and returned to login', 'system');
}

// ============================================================================
// UI Event Handlers
// ============================================================================

function selectParticipant(participant: 'alice' | 'bob') {
  logDebug(`selectParticipant called with: ${participant}`, 'info');
  currentParticipant = participant;
  
  document.querySelectorAll('.participant-card').forEach(card => {
    const dataset = (card as HTMLElement).dataset;
    card.classList.toggle('selected', dataset.participant === participant);
  });
  
  const continueBtn = document.getElementById('continue-btn') as HTMLButtonElement;
  if (continueBtn) continueBtn.disabled = false;
}

async function continueToChat() {
  logDebug(`continueToChat called, currentParticipant: ${currentParticipant}`, 'info');
  if (!currentParticipant) return;
  
  const loginScreen = document.getElementById('login-screen');
  const chatScreen = document.getElementById('chat-screen');
  
  if (loginScreen) loginScreen.classList.add('hidden');
  if (chatScreen) chatScreen.classList.remove('hidden');
  
  setLoading(true);
  try {
    await initializeParticipant(currentParticipant);
  } catch (err) {
    // Error already logged
    if (loginScreen) loginScreen.classList.remove('hidden');
    if (chatScreen) chatScreen.classList.add('hidden');
  } finally {
    setLoading(false);
  }
}

// ============================================================================
// Keyboard Shortcuts
// ============================================================================

document.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    const input = document.getElementById('message-input');
    if (input === document.activeElement) {
      e.preventDefault();
      sendMessage();
    }
  }
});

// ============================================================================
// Expose for debugging
// ============================================================================

declare global {
  interface Window {
    sendMessage: () => Promise<void>;
    disconnect: () => Promise<void>;
    currentParticipant: 'alice' | 'bob' | null;
    getClient: () => SignalProtocolClient | null;
    initializePhase2: (participant: 'alice' | 'bob') => Promise<void>;
    initializeParticipantPhase1: (participant: 'alice' | 'bob') => Promise<void>;
    getParticipantIds: () => { selfId: string | null; peerId: string | null };
  }
}

window.sendMessage = sendMessage;
window.disconnect = disconnect;
Object.defineProperty(window, 'currentParticipant', {
  get: () => currentParticipant,
});
window.getClient = () => client;
window.initializePhase2 = initializeParticipantPhase2;
window.initializeParticipantPhase1 = initializeParticipantPhase1;
window.getParticipantIds = () => ({ selfId: selfParticipantId, peerId: peerParticipantId });

// ============================================================================
// UI Event Listeners (attached after DOM is ready)
// ============================================================================

function attachEventListeners() {
  logDebug('Attaching event listeners...', 'info');
  // Participant card clicks
  document.querySelectorAll('.participant-card').forEach(card => {
    const el = card as HTMLElement;
    el.addEventListener('click', () => {
      logDebug(`Participant card clicked: ${el.dataset.participant}`, 'info');
      const participant = el.dataset.participant as 'alice' | 'bob';
      if (participant) selectParticipant(participant);
    });
  });

  // Continue button
  const continueBtn = document.getElementById('continue-btn');
  if (continueBtn) {
    continueBtn.addEventListener('click', continueToChat);
  }

  // Send button
  const sendBtn = document.getElementById('send-btn');
  if (sendBtn) {
    sendBtn.addEventListener('click', sendMessage);
  }

  // Disconnect button
  const disconnectBtn = document.getElementById('disconnect-btn');
  if (disconnectBtn) {
    disconnectBtn.addEventListener('click', disconnect);
  }

  // Message input Enter key
  const messageInput = document.getElementById('message-input');
  if (messageInput) {
    messageInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
      }
    });
  }
}

// ============================================================================
// Initialize
// ============================================================================

// Attach event listeners after DOM is ready
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', attachEventListeners);
} else {
  attachEventListeners();
}

logDebug('Phase 11J frontend loaded. Select a participant to begin.', 'info');
console.log('EntroChat Phase 11J - Independent Sessions');
console.log('Available functions: sendMessage(), disconnect()');
console.log('Current participant:', () => currentParticipant);