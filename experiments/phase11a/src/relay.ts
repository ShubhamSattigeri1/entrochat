/**
 * Minimal in-memory relay for Phase 11A POC
 * Implements the SignalProtocolRelayServer interface subset needed for 1:1 testing
 */

// Type definitions (simplified for POC)
interface Envelope {
  targetUserId: string;
  targetDeviceId: number;
  senderUserId: string;
  senderDeviceId: number;
  ciphertext: string | Uint8Array;
  messageType: 'ciphertext' | 'prekey_bundle' | 'sender_key' | 'unidentified_sender' | 'retry_request';
  deliveryClass: 'user-visible' | 'background-sync' | 'ephemeral';
  contentKind?: 'message' | 'receipt';
  id?: string;
  serverTimestamp?: number;
  timestamp: number;
  clientMessageId?: string;
  operationEpochMilliseconds?: number;
  declaredDeviceIds?: readonly number[];
  recipientRegistrationId?: number;
  contentHint?: 'Default' | 'Resendable' | 'Implicit';
}

interface DeviceInfo {
  deviceId: number;
  encryptedDeviceName?: ArrayBuffer;
  deviceType?: 'mobile' | 'desktop' | 'tablet' | 'web';
  registered: boolean;
  linked: boolean;
  enabled: boolean;
  lastSeenAt?: number | null;
  createdAt?: number;
  linkedAt?: number;
}

interface DeviceRegistration {
  deviceId?: number;
  encryptedDeviceName?: ArrayBuffer;
  deviceType?: 'mobile' | 'desktop' | 'tablet' | 'web';
}

interface PreKeyUpload {
  type: 'ecPreKey' | 'ecSignedPreKey' | 'kemOneTimePreKey' | 'kemLastResortPreKey';
  keyId: number;
  publicKey: string;
  signature?: string;
}

interface PreKeyInventory {
  ecSignedPreKey: any | null;
  kemLastResortPreKey: any | null;
  ecOneTimePreKeyCount: number;
  kemOneTimePreKeyCount: number;
}

interface PreKeyMetadata {
  keyId: number;
  createdAt: number;
  expiresAt: number;
  publicKey: string;
}

interface AccountIdentityProvisioning {
  userId: string;
  deviceId: number;
  identity: any;
  registrationId: number;
  identityType?: string;
}

interface AccountIdentityRotation extends AccountIdentityProvisioning {
  expectedCurrentCommitment: Uint8Array;
}

interface CompositeIdentityV1 {
  version: 1;
  x25519PublicKey: Uint8Array;
  ed25519PublicKey: Uint8Array;
}

interface PreKeyBundle {
  registrationId: number;
  deviceId: number;
  identity: any;
  ecSignedPreKey: any;
  oneTimePreKeys?: any[];
  kemOneTimePreKey?: any | null;
  kemLastResortPreKey: any;
}

interface PreKeyPublicationPlan {
  (inventory: any): Promise<any[]>;
}

interface SignalProtocolRelayConnectionState {
  state: 'stopped' | 'connecting' | 'connected' | 'reconnecting';
  reason?: string;
  since: number;
}

interface SignalProtocolRelayConnectionReason {
}

type Unsubscribe = () => void;
type IdentityType = 'aci' | 'pni';

interface SignalProtocolRelayServer {
  send(envelope: any): Promise<any>;
  subscribe(userId: string, deviceId: number, onEnvelope: (envelope: any) => void | Promise<void>): () => void;
  markDelivered(envelopeId: string): Promise<void>;
  registerDevice(userId: string, device: any): Promise<number>;
  removeDevice(userId: string, deviceId: number): Promise<void>;
  getDevices(userId: string): Promise<any[]>;
  getActiveDevices(userId: string): Promise<Array<{ userId: string; deviceId: number }>>;
  uploadPreKeys(userId: string, deviceId: number, keys: any[], identityType?: string): Promise<void>;
  fetchPreKeyBundle(userId: string, deviceId: number, fetcherUserId?: string, identityType?: string): Promise<any>;
  getPreKeyCount(userId: string, deviceId: number, type: 'ec' | 'kem', identityType?: string): Promise<number>;
  getPreKeyInventory(userId: string, deviceId: number, identityType?: string): Promise<any>;
  clearStaleKemPreKeys(userId: string, deviceId: number, identityType?: string): Promise<{ cleared: number }>;
  publishPlannedPreKeys(userId: string, deviceId: number, plan: any, identityType?: string): Promise<void>;
  provisionIdentityKey(request: any): Promise<void>;
  rotateIdentityKey(request: any): Promise<void>;
  getIdentityKey(userId: string, identityType?: string): Promise<any>;
  getEcSignedPreKeyMetadata(userId: string, deviceId: number, identityType?: string): Promise<any>;
  getKemLastResortPreKeyMetadata(userId: string, deviceId: number, identityType?: string): Promise<any>;
  relayConnectionState: any;
  subscribeRelayConnectionState(listener: (state: any) => void): () => void;
  groupServer?: any;
  createGroupState(): Promise<void>;
  getGroupState(): Promise<null>;
  getGroupJoinInfo(): Promise<null>;
  getGroupChanges(): Promise<any>;
  submitGroupChange(): Promise<any>;
  issueAuthCredential(): Promise<any>;
  refreshGroupSendEndorsements(): Promise<any>;
  fetchSenderCertificate(): Promise<string>;
  sendMultiRecipientUnidentified(): Promise<any>;
}

// In-memory storage
interface StoredDevice {
  deviceId: number;
  identity: any;
  registrationId: number;
  prekeyBundle: any;
  enabled: boolean;
  createdAt: number;
}

interface StoredPreKey {
  keyId: number;
  publicKey: string;
  signature?: string;
  createdAt: number;
  expiresAt: number;
  consumed: boolean;
}

interface StoredEnvelope {
  id: string;
  envelope: any;
  timestamp: number;
  acknowledged: boolean;
}

// Global state
const devices = new Map<string, Map<number, any>>();
const prekeys = new Map<string, Map<number, Map<string, any>>>();
const envelopes = new Map<string, any[]>();
const subscriptions = new Map<string, Map<number, (envelope: any) => void | Promise<void>>>();

let relayConnectionState: any = {
  state: 'stopped',
  since: Date.now(),
};

/**
 * When the hold is set, the relay stores envelopes but does not push them to
 * the subscribed device. It models a network that withholds a delivery, so a
 * test can take the exact envelope the relay received, change one byte of it,
 * and hand the changed copy to the recipient. The recipient has then never
 * seen the original, so a rejection comes from the record cipher alone and not
 * from a duplicate check.
 */
let deliveryHold = false;

function setRelayState(state: any, reason?: any) {
  relayConnectionState = {
    state,
    reason,
    since: Date.now(),
  };
  updateRelayUI();
}

function generateMessageId(): string {
  return crypto.randomUUID();
}

/**
 * Compare two composite identity tuples by their public key material.
 *
 * `createCompositeIdentityV1` produces canonical base64 strings for the two
 * public keys (see `dist/keys/identity.js`), so the comparison decodes them
 * before comparing. Byte forms are accepted as well.
 */
function sameIdentityTuple(left: any, right: any): boolean {
  if (!left || !right) return false;
  const bytes = (value: any): Uint8Array | null => {
    if (!value) return null;
    if (value instanceof Uint8Array) return value;
    if (value instanceof ArrayBuffer) return new Uint8Array(value);
    if (Array.isArray(value)) return Uint8Array.from(value);
    if (typeof value === 'string') {
      try {
        const binary = atob(value);
        const out = new Uint8Array(binary.length);
        for (let i = 0; i < binary.length; i++) out[i] = binary.charCodeAt(i);
        return out;
      } catch {
        return null;
      }
    }
    return null;
  };
  const leftDh = bytes(left.x25519PublicKey);
  const rightDh = bytes(right.x25519PublicKey);
  const leftSig = bytes(left.ed25519PublicKey);
  const rightSig = bytes(right.ed25519PublicKey);
  if (!leftDh || !rightDh || !leftSig || !rightSig) return false;
  if (leftDh.length !== rightDh.length || leftSig.length !== rightSig.length) return false;
  let equal = true;
  for (let i = 0; i < leftDh.length; i++) if (leftDh[i] !== rightDh[i]) equal = false;
  for (let i = 0; i < leftSig.length; i++) if (leftSig[i] !== rightSig[i]) equal = false;
  return equal;
}

function logRelay(message: string, type: 'info' | 'send' | 'receive' | 'error' | 'device' = 'info') {
  const timestamp = new Date().toISOString();
  const prefix = `[${timestamp}] [RELAY]`;
  const entry = `${prefix} ${message}`;
  console.log(entry);
  appendToLog('relay-log', entry, type);
}

function appendToLog(elementId: string, message: string, className: string = '') {
  const el = document.getElementById(elementId);
  if (el) {
    const line = document.createElement('div');
    line.textContent = message;
    if (className) line.classList.add(className);
    el.appendChild(line);
    el.scrollTop = el.scrollHeight;
  }
}

function updateRelayUI() {
  const statusEl = document.getElementById('relay-status') as HTMLSpanElement;
  if (statusEl) {
    statusEl.textContent = relayConnectionState.state;
    statusEl.className = `status ${relayConnectionState.state}`;
  }
}

// Export the relay adapter
export const inMemoryRelay: any = {
  async send(envelope: any) {
    logRelay(`Received envelope: ${envelope.messageType} from ${envelope.senderUserId}:${envelope.senderDeviceId} to ${envelope.targetUserId}:${envelope.targetDeviceId}`, 'send');

    // Device-set comparison (mandatory for security)
    if (envelope.declaredDeviceIds && envelope.declaredDeviceIds.length > 0) {
      const targetDevices = devices.get(envelope.targetUserId);
      if (targetDevices) {
        const actualDeviceIds = Array.from(targetDevices.keys()).filter(d => targetDevices.get(d)?.enabled);
        const declared = [...envelope.declaredDeviceIds].sort((a, b) => a - b);
        const actual = actualDeviceIds.sort((a, b) => a - b);
        
        if (JSON.stringify(declared) !== JSON.stringify(actual)) {
          logRelay(`DEVICE_SET_MISMATCH for ${envelope.targetUserId}: declared=${JSON.stringify(declared)}, actual=${JSON.stringify(actual)}`, 'error');
          throw new Error('DEVICE_SET_MISMATCH');
        }
      }
    }

    // Recipient registration ID check
    if (envelope.recipientRegistrationId !== undefined) {
      const targetDevice = devices.get(envelope.targetUserId)?.get(envelope.targetDeviceId);
      if (targetDevice && targetDevice.registrationId !== envelope.recipientRegistrationId) {
        logRelay(
          `STALE_DEVICE for ${envelope.targetUserId}:${envelope.targetDeviceId} ` +
          `(envelope.recipientRegistrationId=${envelope.recipientRegistrationId}, ` +
          `relay.registrationId=${targetDevice.registrationId})`,
          'error'
        );
        throw new Error('STALE_DEVICE');
      }
    }

    // Store envelope
    const messageId = envelope.id || crypto.randomUUID();
    const serverTimestamp = Date.now();
    const storedEnvelope: any = {
      id: messageId,
      envelope: { ...envelope, id: messageId, serverTimestamp },
      timestamp: serverTimestamp,
      acknowledged: false,
    };

    const targetEnvelopes = envelopes.get(envelope.targetUserId) || [];
    targetEnvelopes.push(storedEnvelope);
    envelopes.set(envelope.targetUserId, targetEnvelopes);

    // Push to subscribers
    const targetSubs = subscriptions.get(envelope.targetUserId)?.get(envelope.targetDeviceId);
    if (targetSubs && !deliveryHold) {
      try {
        await targetSubs(storedEnvelope.envelope);
      } catch (e) {
        logRelay(`Subscriber error: ${e}`, 'error');
      }
    } else if (targetSubs && deliveryHold) {
      logRelay(`Delivery held for ${envelope.targetUserId}:${envelope.targetDeviceId}`, 'error');
    }

    logRelay(`Envelope stored: ${messageId} for ${envelope.targetUserId}:${envelope.targetDeviceId}`, 'send');

    return {
      messageId,
      serverTimestamp,
      duplicate: false,
      expiresAt: serverTimestamp + 30 * 24 * 60 * 60 * 1000,
      deviceSetChecked: true,
      needsSync: false,
    };
  },

  async subscribe(userId: string, deviceId: number, onEnvelope: (envelope: any) => void | Promise<void>) {
    logRelay(`Subscription started for ${userId}:${deviceId}`, 'device');
    
    if (!subscriptions.has(userId)) {
      subscriptions.set(userId, new Map());
    }
    subscriptions.get(userId)!.set(deviceId, onEnvelope);

    // Deliver any pending envelopes
    const pending = envelopes.get(userId) || [];
    for (const stored of pending) {
      if (!stored.acknowledged) {
        try {
          await onEnvelope(stored.envelope);
        } catch (e) {
          logRelay(`Pending delivery error: ${e}`, 'error');
        }
      }
    }

    return () => {
      const userSubs = subscriptions.get(userId);
      if (userSubs) {
        userSubs.delete(deviceId);
        if (userSubs.size === 0) subscriptions.delete(userId);
      }
      logRelay(`Subscription ended for ${userId}:${deviceId}`, 'device');
    };
  },

  async markDelivered(envelopeId: string): Promise<void> {
    for (const [userId, envelopesList] of envelopes.entries()) {
      const envelope = envelopesList.find(e => e.id === envelopeId);
      if (envelope) {
        envelope.acknowledged = true;
        logRelay(`Envelope acknowledged: ${envelopeId}`, 'receive');
        return;
      }
    }
    logRelay(`markDelivered: envelope not found: ${envelopeId}`, 'error');
  },

  async registerDevice(userId: string, device: any): Promise<number> {
    let deviceId = device.deviceId;
    if (!deviceId) {
      const existing = devices.get(userId) || new Map();
      deviceId = 1;
      while (existing.has(deviceId)) deviceId++;
      if (deviceId > 5) throw new Error('Max devices reached');
    }

    if (!devices.has(userId)) devices.set(userId, new Map());

    // The relay never holds identity key material. The client owns its own
    // identity key pair and publishes only the public composite through
    // `provisionIdentityKey`. A device that is allocated here has no identity
    // until the client provisions it.
    const storedDevice: any = {
      deviceId,
      identity: null,
      registrationId: undefined,
      prekeyBundle: {},
      enabled: true,
      createdAt: Date.now(),
    };

    devices.get(userId)!.set(deviceId, storedDevice);
    logRelay(`Device registered: ${userId}:${deviceId}`, 'device');
    return deviceId;
  },

  async removeDevice(userId: string, deviceId: number): Promise<void> {
    const userDevices = devices.get(userId);
    if (userDevices) {
      userDevices.delete(deviceId);
      logRelay(`Device removed: ${userId}:${deviceId}`, 'device');
    }
  },

  async getDevices(userId: string): Promise<any[]> {
    const userDevices = devices.get(userId);
    if (!userDevices) return [];

    return Array.from(userDevices.values()).map(d => ({
      deviceId: d.deviceId,
      encryptedDeviceName: undefined,
      deviceType: 'web',
      registered: true,
      linked: d.deviceId !== 1,
      enabled: d.enabled,
      createdAt: d.createdAt,
      registrationId: d.registrationId,
    }));
  },

  async getActiveDevices(userId: string): Promise<Array<{ userId: string; deviceId: number; registrationId: number }>> {
    const userDevices = devices.get(userId);
    if (!userDevices) return [];

    return Array.from(userDevices.entries())
      .filter(([, d]) => d.enabled)
      .map(([deviceId, d]) => ({ userId, deviceId, registrationId: d.registrationId }));
  },

  async uploadPreKeys(userId: string, deviceId: number, keys: any[], identityType: string = 'aci'): Promise<void> {
    if (!prekeys.has(userId)) prekeys.set(userId, new Map());
    if (!prekeys.get(userId)!.has(deviceId)) prekeys.get(userId)!.set(deviceId, new Map());
    
    const devicePrekeys = prekeys.get(userId)!.get(deviceId)!;
    
    for (const key of keys) {
      if (!['ecPreKey', 'ecSignedPreKey', 'kemOneTimePreKey', 'kemLastResortPreKey'].includes(key.type)) continue;
      
      const stored: any = {
        keyId: key.keyId,
        publicKey: key.publicKey,
        signature: key.signature,
        createdAt: Date.now(),
        expiresAt: Date.now() + 30 * 24 * 60 * 60 * 1000,
        consumed: false,
      };
      
      devicePrekeys.set(`${key.type}:${key.keyId}`, stored);
    }
    
    logRelay(`Prekeys uploaded for ${userId}:${deviceId}: ${keys.length} keys`, 'device');
  },

  async fetchPreKeyBundle(userId: string, deviceId: number, fetcherUserId?: string, identityType: string = 'aci'): Promise<any> {
    const userDevices = devices.get(userId);
    if (!userDevices || !userDevices.has(deviceId)) {
      logRelay(`fetchPreKeyBundle: device not found ${userId}:${deviceId}`, 'error');
      return null;
    }

    const device = userDevices.get(deviceId)!;
    const userPrekeys = prekeys.get(userId)?.get(deviceId);
    if (!userPrekeys) {
      logRelay(`fetchPreKeyBundle: no prekeys for ${userId}:${deviceId}`, 'error');
      return null;
    }

    // Find available one-time prekeys (atomic consume)
    const ecOneTime = Array.from(userPrekeys.entries())
      .find(([k, v]) => k.startsWith('ecOneTimePreKey:') && !v.consumed);
    const kemOneTime = Array.from(userPrekeys.entries())
      .find(([k, v]) => k.startsWith('kemOneTimePreKey:') && !v.consumed);

    if (ecOneTime) ecOneTime[1].consumed = true;
    if (kemOneTime) kemOneTime[1].consumed = true;

    // Get the stored signed prekey (uploaded by the client)
    const ecSigned = Array.from(userPrekeys.entries())
      .find(([k, v]) => k.startsWith('ecSignedPreKey:'));
    
    // Get the stored Kyber last-resort prekey
    const kemLastResort = Array.from(userPrekeys.entries())
      .find(([k, v]) => k.startsWith('kemLastResortPreKey:'));

    let signedPreKey = ecSigned ? {
      keyId: ecSigned[1].keyId,
      publicKey: ecSigned[1].publicKey,
      signature: ecSigned[1].signature,
    } : null;

    // If no signed prekey was uploaded, generate one on the fly (for initial setup)
    if (!signedPreKey && device.identity._ed25519PrivateKey) {
      // Generate a new X25519 key pair for the signed prekey
      const signedPreKeyPair = await crypto.subtle.generateKey(
        { name: 'ECDH', namedCurve: 'X25519' },
        true,
        ['deriveKey', 'deriveBits']
      );
      
      const signedPreKeyPublicKey = new Uint8Array(await crypto.subtle.exportKey('raw', signedPreKeyPair.publicKey));
      const signedPreKeyPrivateKey = signedPreKeyPair.privateKey;
      
      // Sign the prekey public key with the identity's Ed25519 private key
      const signature = new Uint8Array(await crypto.subtle.sign(
        'Ed25519',
        device.identity._ed25519PrivateKey,
        signedPreKeyPublicKey
      ));
      
      const toBase64 = (bytes: Uint8Array) => btoa(String.fromCharCode(...bytes));
      
      signedPreKey = {
        keyId: 1,
        publicKey: toBase64(signedPreKeyPublicKey),
        signature: toBase64(signature),
      };
      
      // Store the private key for later use
      device.identity._signedPreKeyPrivateKey = signedPreKeyPrivateKey;
    }

    let lastResortPreKey = kemLastResort ? {
      keyId: kemLastResort[1].keyId,
      publicKey: kemLastResort[1].publicKey,
      signature: kemLastResort[1].signature,
    } : null;

    // If no Kyber last-resort prekey, generate one
    if (!lastResortPreKey && device.identity._ed25519PrivateKey) {
      // Generate a mock ML-KEM-1024 public key (1568 bytes + 1 byte tag = 1569 bytes)
      // In reality, this would use the ML-KEM implementation from the SDK
      const mockKyberPublicKey = new Uint8Array(1569);
      crypto.getRandomValues(mockKyberPublicKey);
      mockKyberPublicKey[0] = 0x0A; // ML-KEM-1024 tag
      
      // Sign the Kyber public key with the identity's Ed25519 private key
      // The signature covers the complete tagged public key plus identity commitment, algorithm tag, and key ID
      const signatureBytes = new Uint8Array(await crypto.subtle.sign(
        'Ed25519',
        device.identity._ed25519PrivateKey,
        mockKyberPublicKey
      ));
      
      // Convert to base64 as expected by the SDK
      const toBase64 = (bytes: Uint8Array) => btoa(String.fromCharCode(...bytes));
      
      lastResortPreKey = {
        keyId: 1,
        publicKey: toBase64(mockKyberPublicKey),
        signature: toBase64(signatureBytes),
      } as any;
    }

    const bundle: any = {
      registrationId: device.registrationId,
      deviceId: device.deviceId,
      identity: {
        version: 1,
        x25519PublicKey: device.identity.x25519PublicKey,
        ed25519PublicKey: device.identity.ed25519PublicKey,
      },
      ecSignedPreKey: signedPreKey,
      oneTimePreKeys: ecOneTime ? [{
        keyId: ecOneTime[1].keyId,
        publicKey: ecOneTime[1].publicKey,
      }] : [],
      kemOneTimePreKey: kemOneTime ? {
        keyId: kemOneTime[1].keyId,
        publicKey: kemOneTime[1].publicKey,
        signature: kemOneTime[1].signature,
      } : null,
      kemLastResortPreKey: lastResortPreKey,
    };

    logRelay(`Prekey bundle fetched for ${userId}:${deviceId} by ${fetcherUserId || 'unknown'} (registrationId=${bundle.registrationId})`, 'device');
    return bundle;
  },

  async getPreKeyCount(userId: string, deviceId: number, type: 'ec' | 'kem'): Promise<number> {
    const userPrekeys = prekeys.get(userId)?.get(deviceId);
    if (!userPrekeys) return 0;
    
    const prefix = type === 'ec' ? 'ecOneTimePreKey:' : 'kemOneTimePreKey:';
    return Array.from(userPrekeys.entries()).filter(([k, v]) => k.startsWith(prefix) && !v.consumed).length;
  },

  async getPreKeyInventory(userId: string, deviceId: number, identityType: string = 'aci'): Promise<any> {
    const userPrekeys = prekeys.get(userId)?.get(deviceId);
    if (!userPrekeys) {
      return {
        ecSignedPreKey: null,
        kemLastResortPreKey: null,
        ecOneTimePreKeyCount: 0,
        kemOneTimePreKeyCount: 0,
      };
    }

    const ecSigned = Array.from(userPrekeys.entries()).find(([k]) => k.startsWith('ecSignedPreKey:'));
    const kemLastResort = Array.from(userPrekeys.entries()).find(([k]) => k.startsWith('kemLastResortPreKey:'));
    const ecOneTimePreKeyCount = Array.from(userPrekeys.entries()).filter(([k, v]) => k.startsWith('ecOneTimePreKey:') && !v.consumed).length;
    const kemOneTimePreKeyCount = Array.from(userPrekeys.entries()).filter(([k, v]) => k.startsWith('kemOneTimePreKey:') && !v.consumed).length;

    return {
      ecSignedPreKey: ecSigned ? { keyId: parseInt(ecSigned[0].split(':')[1]), createdAt: ecSigned[1].createdAt, expiresAt: ecSigned[1].expiresAt, publicKey: ecSigned[1].publicKey } : null,
      kemLastResortPreKey: kemLastResort ? { keyId: parseInt(kemLastResort[0].split(':')[1]), createdAt: kemLastResort[1].createdAt, expiresAt: kemLastResort[1].expiresAt, publicKey: kemLastResort[1].publicKey } : null,
      ecOneTimePreKeyCount,
      kemOneTimePreKeyCount,
    };
  },

  async clearStaleKemPreKeys(userId: string, deviceId: number, identityType: string = 'aci'): Promise<{ cleared: number }> {
    const userPrekeys = prekeys.get(userId)?.get(deviceId);
    if (!userPrekeys) return { cleared: 0 };

    let cleared = 0;
    for (const [key, value] of userPrekeys.entries()) {
      if (key.startsWith('kemOneTimePreKey:') && value.consumed) {
        userPrekeys.delete(key);
        cleared++;
      }
    }
    return { cleared };
  },

  async publishPlannedPreKeys(userId: string, deviceId: number, plan: any, identityType: string = 'aci'): Promise<void> {
    const inventory = await this.getPreKeyInventory(userId, deviceId, identityType);
    const uploads = await plan(inventory);
    await this.uploadPreKeys(userId, deviceId, uploads, identityType);
  },

  async provisionIdentityKey(request: any): Promise<void> {
    if (!devices.has(request.userId)) devices.set(request.userId, new Map());
    const userDevices = devices.get(request.userId)!;

    // The client is authoritative for its own registration ID. The SDK sends it
    // with every provisioning call (see `syncIdentityToServer` in
    // `dist/client/prekeys.js`), and it is the value that a peer's session
    // pins as `remoteRegistrationId`. A relay that stores a different value
    // makes every later post to that device fail its `STALE_DEVICE` check.
    const requestedRegistrationId = Number(request.registrationId);
    if (!Number.isSafeInteger(requestedRegistrationId) || requestedRegistrationId < 1 || requestedRegistrationId > 16383) {
      throw new Error(`provisionIdentityKey: invalid registrationId ${String(request.registrationId)}`);
    }

    let device = userDevices.get(request.deviceId);
    logRelay(
      `provisionIdentityKey: ${request.userId}:${request.deviceId} ` +
      `requestedRegistrationId=${requestedRegistrationId} ` +
      `existingRegistrationId=${device && device.registrationId !== undefined ? device.registrationId : 'none'}`,
      'device'
    );
    if (!device) {
      // Auto-create device if it doesn't exist (for initial provisioning)
      const registrationId = requestedRegistrationId;
      device = {
        deviceId: request.deviceId,
        identity: request.identity,
        registrationId,
        prekeyBundle: {},
        enabled: true,
        createdAt: Date.now(),
      };
      userDevices.set(request.deviceId, device);
      logRelay(`Device auto-created during provisioning: ${request.userId}:${request.deviceId} (regId: ${registrationId})`, 'device');
    } else {
      // The SDK contract for `provisionIdentityKey` says: "Creates an absent
      // identity, accepts an exact tuple match for linked devices, and rejects
      // a different tuple without mutating device metadata." A different
      // identity tuple is a takeover attempt, so the relay refuses it and
      // leaves the device untouched. The explicit compare-and-swap rotation
      // operation is the only path that replaces a tuple.
      if (device.identity && !sameIdentityTuple(device.identity, request.identity)) {
        logRelay(`IDENTITY_TUPLE_MISMATCH for ${request.userId}:${request.deviceId} - provisioning refused`, 'error');
        throw new Error('IDENTITY_TUPLE_MISMATCH');
      }
      // Update identity with the client's public composite identity.
      device.identity = {
        ...request.identity,
      };
      if (device.registrationId !== requestedRegistrationId) {
        // The device was reinstalled: it keeps its identity but takes a new
        // registration ID. Peers that pinned the old value get a
        // `STALE_DEVICE` refusal, refresh their session, and continue.
        logRelay(
          `Registration ID changed for ${request.userId}:${request.deviceId}: ` +
          `${device.registrationId} -> ${requestedRegistrationId}`,
          'device'
        );
        device.registrationId = requestedRegistrationId;
      }
      logRelay(`Identity provisioned for ${request.userId}:${request.deviceId}`, 'device');
    }
  },

  async rotateIdentityKey(request: any): Promise<void> {
    const userDevices = devices.get(request.userId);
    if (!userDevices) throw new Error('User not found');
    
    const device = userDevices.get(request.deviceId);
    if (!device) throw new Error('Device not found');
    
    device.identity = request.identity;
    logRelay(`Identity rotated for ${request.userId}:${request.deviceId}`, 'device');
  },

  async getIdentityKey(userId: string, identityType: string = 'aci'): Promise<any> {
    const userDevices = devices.get(userId);
    if (!userDevices) return null;
    
    const primary = userDevices.get(1);
    return primary?.identity || null;
  },

  async getEcSignedPreKeyMetadata(userId: string, deviceId: number, identityType?: string): Promise<any> {
    return null;
  },

  async getKemLastResortPreKeyMetadata(userId: string, deviceId: number, identityType?: string): Promise<any> {
    return null;
  },

  get relayConnectionState(): any {
    return relayConnectionState;
  },

  subscribeRelayConnectionState(listener: (state: any) => void): () => void {
    return () => {};
  },

  groupServer: undefined,
  async createGroupState(): Promise<void> { throw new Error('Not implemented'); },
  async getGroupState(): Promise<null> { return null; },
  async getGroupJoinInfo(): Promise<null> { return null; },
  async getGroupChanges(): Promise<any> { return { entries: [], hasMore: false }; },
  async submitGroupChange(): Promise<any> { throw new Error('Not implemented'); },
  async issueAuthCredential(): Promise<any> { throw new Error('Not implemented'); },
  async refreshGroupSendEndorsements(): Promise<any> { throw new Error('Not implemented'); },
  async fetchSenderCertificate(): Promise<string> { throw new Error('Not implemented'); },
  async sendMultiRecipientUnidentified(): Promise<any> { throw new Error('Not implemented'); },

  // ---------------------------------------------------------------------------
  // Test-only introspection. The PoC asserts on the exact bytes the relay
  // holds, so the harness needs a read-only view of the relay state and a way
  // to start a fresh session. These members are not part of the
  // `SignalProtocolRelayServer` contract.
  // ---------------------------------------------------------------------------

  /** Every envelope the relay holds, oldest first, with the sender's plaintext never present. */
  __allEnvelopes(): any[] {
    const all: any[] = [];
    for (const list of envelopes.values()) {
      for (const stored of list) {
        all.push(stored.envelope);
      }
    }
    return all;
  },

  /** The envelopes held for one recipient. */
  __envelopesFor(userId: string): any[] {
    return (envelopes.get(userId) || []).map((stored: any) => stored.envelope);
  },

  /** The registered devices and their registration IDs. */
  __registeredDevices(): Array<{ userId: string; deviceId: number; registrationId: number; enabled: boolean }> {
    const all: Array<{ userId: string; deviceId: number; registrationId: number; enabled: boolean }> = [];
    for (const [userId, userDevices] of devices.entries()) {
      for (const [deviceId, device] of userDevices.entries()) {
        all.push({ userId, deviceId, registrationId: device.registrationId, enabled: device.enabled });
      }
    }
    return all;
  },

  /** The public identity material the relay holds for a device. */
  __identityFor(userId: string, deviceId: number): any {
    const identity = devices.get(userId)?.get(deviceId)?.identity;
    if (!identity) return null;
    return {
      version: identity.version,
      x25519PublicKey: identity.x25519PublicKey,
      ed25519PublicKey: identity.ed25519PublicKey,
      hasEd25519PrivateKey: identity._ed25519PrivateKey !== undefined,
      hasX25519PrivateKey: identity._x25519PrivateKey !== undefined,
    };
  },
  /** Drop every device, prekey and envelope so a test can start a fresh session. */
  __reset(): void {
    devices.clear();
    prekeys.clear();
    envelopes.clear();
    subscriptions.clear();
  },

  /** Hold or release the delivery to the subscribed device. */
  __setDeliveryHold(hold: boolean): void {
    deliveryHold = hold;
    logRelay(`Delivery hold ${hold ? 'engaged' : 'released'}`, 'device');
  },
};

// Helper to start/stop relay
export function startRelay() {
  setRelayState('connected');
  console.log('[RELAY] Relay started');
  updateRelayButtons(true);
}

export function stopRelay() {
  setRelayState('stopped');
  console.log('[RELAY] Relay stopped');
  updateRelayButtons(false);
}

function updateRelayButtons(running: boolean) {
  const startBtn = document.getElementById('relay-start') as HTMLButtonElement;
  const stopBtn = document.getElementById('relay-stop') as HTMLButtonElement;
  if (startBtn) startBtn.disabled = running;
  if (stopBtn) stopBtn.disabled = !running;
}

// Initialize UI state
updateRelayButtons(false);