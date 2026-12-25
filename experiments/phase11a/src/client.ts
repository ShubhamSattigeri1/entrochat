/**
 * Phase 11A POC - Alice and Bob client initialization
 * Uses IndexedDbSignalProtocolStore for storage and in-memory relay
 */

import { 
  createSignalProtocolClient, 
  ProtocolAddress,
  SafetyNumber,
  EncryptionError,
  UntrustedIdentityError,
  PostQuantumPolicy,
  BraidPolicy,
  ContentRecoveryPolicy,
} from '@open-e2ee/signal-protocol-sdk';
import { IndexedDbSignalProtocolStore } from '@open-e2ee/signal-protocol-sdk/local/store/web';
import { inMemoryRelay } from './relay';

// Global clients
let aliceClient: any = null;
let bobClient: any = null;

/**
 * Each POC identity gets its own IndexedDB database.
 *
 * `indexedDbStore()` from the SDK hard-codes the database name
 * `signal-protocol-storage`, so two clients opened through it share one
 * database. That is a single-account store: the identity key, the prekey
 * inventory, the SESAME device records and the pinned contact identities all
 * live under the same keys, so a second client overwrites the first client's
 * identity key and device records. The PoC therefore opens the adapter
 * directly and gives each client its own database.
 *
 * `dbName` and `storeIdentity` are declared `private readonly` in the SDK's
 * type definitions, but they are ordinary instance fields at runtime and the
 * adapter reads them when `initialize()` opens the database. The cast is the
 * only way to configure the database name; the SDK exposes no factory that
 * accepts one.
 */
async function createIsolatedStore(databaseName: string): Promise<IndexedDbSignalProtocolStore> {
  const store = new IndexedDbSignalProtocolStore();
  const configurable = store as unknown as { dbName: string; storeIdentity: string };
  configurable.dbName = databaseName;
  configurable.storeIdentity = databaseName;
  await store.initialize();
  return store;
}

// Helper to log to specific panel
function logTo(user: 'alice' | 'bob' | 'relay', message: string, type: 'info' | 'success' | 'error' | 'system' = 'info') {
  const timestamp = new Date().toISOString().split('T')[1].split('.')[0];
  const prefix = `[${timestamp}]`;
  const entry = document.createElement('div');
  entry.textContent = `${prefix} ${message}`;
  entry.className = type;
  const targetEl = document.getElementById(`${user}-log`);
  if (targetEl) {
    targetEl.appendChild(entry);
    targetEl.scrollTop = targetEl.scrollHeight;
  }
  console.log(`[${new Date().toISOString()}] [${user.toUpperCase()}] ${message}`);
}

function setStatus(user: 'alice' | 'bob', status: 'connected' | 'connecting' | 'disconnected') {
  const el = document.getElementById(`${user}-status`) as HTMLSpanElement;
  if (el) {
    el.textContent = status;
    el.className = `status ${status}`;
  }
}

function setButtonsEnabled(user: 'alice' | 'bob', enabled: boolean) {
  const sendBtn = document.getElementById(`${user}-send`) as HTMLButtonElement;
  const msgInput = document.getElementById(`${user}-message`) as HTMLInputElement;
  const connectBtn = document.getElementById(`${user}-connect`) as HTMLButtonElement;
  const disconnectBtn = document.getElementById(`${user}-disconnect`) as HTMLButtonElement;
  const verifyBtn = document.getElementById(`${user}-verify`) as HTMLButtonElement;
  
  if (sendBtn) sendBtn.disabled = !enabled;
  if (msgInput) msgInput.disabled = !enabled;
  if (connectBtn) connectBtn.disabled = enabled;
  if (disconnectBtn) disconnectBtn.disabled = !enabled;
  if (verifyBtn) verifyBtn.disabled = !enabled;
}

function logMessage(user: 'alice' | 'bob', message: string, type: 'sent' | 'received' | 'system' = 'system') {
  const logEl = document.getElementById(`${user}-log`);
  if (!logEl) return;
  
  const entry = document.createElement('div');
  const timestamp = new Date().toISOString().split('T')[1].split('.')[0];
  const prefix = type === 'sent' ? '→' : type === 'received' ? '←' : '•';
  entry.textContent = `[${timestamp}] ${prefix} ${message}`;
  entry.className = type;
  logEl.appendChild(entry);
  logEl.scrollTop = logEl.scrollHeight;
}

function setSafetyNumber(user: 'alice' | 'bob', safetyNum: SafetyNumber | null) {
  const el = document.getElementById(`${user}-safety`);
  if (el) {
    if (safetyNum) {
      el.textContent = `Numeric: ${safetyNum.numeric}\nFingerprint: ${Array.from(safetyNum.fingerprint).map(b => b.toString(16).padStart(2, '0')).join(':')}`;
    } else {
      el.textContent = 'Not generated';
    }
  }
}

/**
 * The decrypted content the SDK hands to `onMessageDecrypted` is the
 * serialized Content envelope. A plain string send becomes a JSON document, so
 * the readable body is extracted for the log. The raw value is kept when the
 * content is not JSON.
 */
function contentBody(content: unknown): string {
  if (typeof content !== 'string') return String(content);
  try {
    const parsed = JSON.parse(content);
    if (parsed && typeof parsed === 'object') {
      const record = parsed as Record<string, unknown>;
      for (const key of ['body', 'text', 'message', 'content']) {
        if (typeof record[key] === 'string') return record[key] as string;
      }
    }
  } catch {
    // Not JSON: the content is already the readable value.
  }
  return content;
}

// Initialize Alice
async function initAlice() {
  try {
    logTo('alice', 'Initializing Alice...', 'system');
    const initBtn = document.getElementById('alice-init') as HTMLButtonElement;
    if (initBtn) {
      initBtn.disabled = true;
      initBtn.textContent = 'Initializing...';
    }

    // Create storage for Alice
    const storage = await createIsolatedStore('entrochat-alice-poc');

    // Create client
    aliceClient = await createSignalProtocolClient({
      identity: { userId: 'alice', deviceId: 1 },
      adapters: { 
        storage, 
        relay: inMemoryRelay as any,
      },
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
        logTo('alice', `${stage}: ${percent}% - ${message}`, 'system');
      },
    });

    // Register hooks
    aliceClient.registerHook('onMessageDecrypted', (envelope: any) => {
      logMessage('alice', `Decrypted from ${envelope.senderId}:${envelope.senderDeviceId}: "${contentBody(envelope.content)}"`, 'received');
    });

    aliceClient.registerHook('onSendOutcome', (event: any) => {
      logTo('alice', `Send outcome: ${event.outcome} for ${event.clientMessageId}${event.error ? ` (${event.error})` : ''}`, event.outcome === 'completed' ? 'success' : 'error');
    });

    aliceClient.registerHook('onIdentityChanged', (event: any) => {
      logTo('alice', `Identity changed for ${event.userId}: ${event.trustState}`, 'error');
    });

    aliceClient.registerHook('onKeyTransparencyFailure', (event: any) => {
      logTo('alice', `Key transparency failure: ${event.error}`, 'error');
    });

    aliceClient.registerHook('onDeliveryError', (event: any) => {
      logTo('alice', `Delivery error for ${event.envelopeId}: ${event.error}`, 'error');
    });

    logTo('alice', 'Alice initialized successfully', 'success');
    (window as any).aliceClient = aliceClient;
    setStatus('alice', 'disconnected');
    setButtonsEnabled('alice', false);
    const connectBtn = document.getElementById('alice-connect') as HTMLButtonElement;
    if (connectBtn) connectBtn.disabled = false;
    if (initBtn) initBtn.textContent = 'Initialized';
  } catch (error) {
    logTo('alice', `Initialization failed: ${error}`, 'error');
    const initBtn = document.getElementById('alice-init') as HTMLButtonElement;
    if (initBtn) {
      initBtn.disabled = false;
      initBtn.textContent = 'Initialize Alice';
    }
  }
}

async function connectAlice() {
  if (!aliceClient) return;
  
  try {
    setStatus('alice', 'connecting');
    logTo('alice', 'Connecting to relay...', 'system');
    
    // This will register device and upload prekeys
    await aliceClient.syncToServer();
    
    // Start relay subscription
    aliceClient.startRelaySubscription();
    
    logTo('alice', `Connected to relay!`, 'success');
    setStatus('alice', 'connected');
    setButtonsEnabled('alice', true);
    const connectBtn = document.getElementById('alice-connect') as HTMLButtonElement;
    if (connectBtn) connectBtn.disabled = true;
  } catch (error) {
    logTo('alice', `Connection failed: ${error}`, 'error');
    setStatus('alice', 'disconnected');
    const connectBtn = document.getElementById('alice-connect') as HTMLButtonElement;
    if (connectBtn) connectBtn.disabled = false;
  }
}

async function disconnectAlice() {
  if (!aliceClient) return;
  
  try {
    aliceClient.stopRelaySubscription();
    await aliceClient.stop();
    logTo('alice', 'Disconnected', 'system');
  } catch (error) {
    logTo('alice', `Disconnect error: ${error}`, 'error');
  }
  setStatus('alice', 'disconnected');
  setButtonsEnabled('alice', false);
  const connectBtn = document.getElementById('alice-connect') as HTMLButtonElement;
  if (connectBtn) connectBtn.disabled = false;
}

async function aliceSend() {
  if (!aliceClient) return;
  
  const input = document.getElementById('alice-message') as HTMLInputElement;
  const message = input.value.trim();
  if (!message) return;
  
  try {
    input.value = '';
    input.disabled = true;
    const sendBtn = document.getElementById('alice-send') as HTMLButtonElement;
    if (sendBtn) sendBtn.disabled = true;
    
    logTo('alice', `Sending: "${message}"`, 'system');
    
    const result = await aliceClient.send('bob', message, {
      contentHint: 'Resendable',
    });
    
    logMessage('alice', `Sent: "${message}" (id: ${result.messageId})`, 'sent');
    logTo('alice', `Message sent to Bob (id: ${result.messageId}, devices: ${result.recipientDeviceCount})`, 'success');
  } catch (error) {
    if (error instanceof UntrustedIdentityError) {
      logTo('alice', `Untrusted identity: ${error.untrustedAddress}`, 'error');
    } else if (error instanceof EncryptionError) {
      logTo('alice', `Encryption error: ${error.code} - ${error.message}`, 'error');
    } else {
      logTo('alice', `Send failed: ${error}`, 'error');
    }
  } finally {
    input.disabled = false;
    const sendBtn = document.getElementById('alice-send') as HTMLButtonElement;
    if (sendBtn) sendBtn.disabled = false;
    input.focus();
  }
}

async function verifyAlice() {
  if (!aliceClient) return;
  
  try {
    logTo('alice', 'Fetching Bob\'s prekey bundle...', 'system');
    // Fetch Bob's prekey bundle from relay
    const relay = (window as any).inMemoryRelay;
    const bundle = await relay.fetchPreKeyBundle('bob', 1, 'alice', 'aci');
    
    if (!bundle) {
      throw new Error('Failed to fetch Bob\'s prekey bundle');
    }
    
    logTo('alice', 'Establishing session with Bob...', 'system');
    // Establish session to pin Bob's identity
    await aliceClient.establishSession({ userId: 'bob', deviceId: 1 }, bundle);
    
    logTo('alice', 'Generating safety number with Bob...', 'system');
    const safetyNum = await aliceClient.verify('bob');
    setSafetyNumber('alice', safetyNum);
    
    logTo('alice', 'Confirming safety number...', 'system');
    // Use the confirmation object from the safety number
    await aliceClient.confirmSafetyNumber(safetyNum.confirmation);
    logTo('alice', 'Safety number confirmed! Identity verified.', 'success');
  } catch (error) {
    logTo('alice', `Verification failed: ${error}`, 'error');
  }
}

// Bob functions
async function initBob() {
  try {
    logTo('bob', 'Initializing Bob...', 'system');
    const initBtn = document.getElementById('bob-init') as HTMLButtonElement;
    if (initBtn) {
      initBtn.disabled = true;
      initBtn.textContent = 'Initializing...';
    }

    const storage = await createIsolatedStore('entrochat-bob-poc');

    bobClient = await createSignalProtocolClient({
      identity: { userId: 'bob', deviceId: 1 },
      adapters: { 
        storage, 
        relay: inMemoryRelay as any,
      },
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
        logTo('bob', `${stage}: ${percent}% - ${message}`, 'system');
      },
    });

    bobClient.registerHook('onMessageDecrypted', (envelope: any) => {
      logMessage('bob', `Decrypted from ${envelope.senderId}:${envelope.senderDeviceId}: "${contentBody(envelope.content)}"`, 'received');
    });

    bobClient.registerHook('onSendOutcome', (event: any) => {
      logTo('bob', `Send outcome: ${event.outcome} for ${event.clientMessageId}${event.error ? ` (${event.error})` : ''}`, event.outcome === 'completed' ? 'success' : 'error');
    });

    bobClient.registerHook('onIdentityChanged', (event: any) => {
      logTo('bob', `Identity changed for ${event.userId}: ${event.trustState}`, 'error');
    });

    bobClient.registerHook('onKeyTransparencyFailure', (event: any) => {
      logTo('bob', `Key transparency failure: ${event.error}`, 'error');
    });

    bobClient.registerHook('onDeliveryError', (event: any) => {
      logTo('bob', `Delivery error for ${event.envelopeId}: ${event.error}`, 'error');
    });

    logTo('bob', 'Bob initialized successfully', 'success');
    (window as any).bobClient = bobClient;
    setStatus('bob', 'disconnected');
    setButtonsEnabled('bob', false);
    const connectBtn = document.getElementById('bob-connect') as HTMLButtonElement;
    if (connectBtn) connectBtn.disabled = false;
    if (initBtn) initBtn.textContent = 'Initialized';
  } catch (error) {
    logTo('bob', `Initialization failed: ${error}`, 'error');
    const initBtn = document.getElementById('bob-init') as HTMLButtonElement;
    if (initBtn) {
      initBtn.disabled = false;
      initBtn.textContent = 'Initialize Bob';
    }
  }
}

async function connectBob() {
  if (!bobClient) return;
  
  try {
    setStatus('bob', 'connecting');
    logTo('bob', 'Connecting to relay...', 'system');
    
    await bobClient.syncToServer();
    bobClient.startRelaySubscription();
    
    logTo('bob', `Connected to relay!`, 'success');
    setStatus('bob', 'connected');
    setButtonsEnabled('bob', true);
    const connectBtn = document.getElementById('bob-connect') as HTMLButtonElement;
    if (connectBtn) connectBtn.disabled = true;
  } catch (error) {
    logTo('bob', `Connection failed: ${error}`, 'error');
    setStatus('bob', 'disconnected');
    const connectBtn = document.getElementById('bob-connect') as HTMLButtonElement;
    if (connectBtn) connectBtn.disabled = false;
  }
}

async function disconnectBob() {
  if (!bobClient) return;
  
  try {
    bobClient.stopRelaySubscription();
    await bobClient.stop();
    logTo('bob', 'Disconnected', 'system');
  } catch (error) {
    logTo('bob', `Disconnect error: ${error}`, 'error');
  }
  setStatus('bob', 'disconnected');
  setButtonsEnabled('bob', false);
  const connectBtn = document.getElementById('bob-connect') as HTMLButtonElement;
  if (connectBtn) connectBtn.disabled = false;
}

async function bobSend() {
  if (!bobClient) return;
  
  const input = document.getElementById('bob-message') as HTMLInputElement;
  const message = input.value.trim();
  if (!message) return;
  
  try {
    input.value = '';
    input.disabled = true;
    const sendBtn = document.getElementById('bob-send') as HTMLButtonElement;
    if (sendBtn) sendBtn.disabled = true;
    
    logTo('bob', `Sending: "${message}"`, 'system');
    
    const result = await bobClient.send('alice', message, {
      contentHint: 'Resendable',
    });
    
    logMessage('bob', `Sent: "${message}" (id: ${result.messageId})`, 'sent');
    logTo('bob', `Message sent to Alice (id: ${result.messageId}, devices: ${result.recipientDeviceCount})`, 'success');
  } catch (error) {
    if (error instanceof UntrustedIdentityError) {
      logTo('bob', `Untrusted identity: ${error.untrustedAddress}`, 'error');
    } else if (error instanceof EncryptionError) {
      logTo('bob', `Encryption error: ${error.code} - ${error.message}`, 'error');
    } else {
      logTo('bob', `Send failed: ${error}`, 'error');
    }
  } finally {
    input.disabled = false;
    const sendBtn = document.getElementById('bob-send') as HTMLButtonElement;
    if (sendBtn) sendBtn.disabled = false;
    input.focus();
  }
}

async function verifyBob() {
  if (!bobClient) return;
  
  try {
    logTo('bob', 'Fetching Alice\'s prekey bundle...', 'system');
    // Fetch Alice's prekey bundle from relay
    const relay = (window as any).inMemoryRelay;
    const bundle = await relay.fetchPreKeyBundle('alice', 1, 'bob', 'aci');
    
    if (!bundle) {
      throw new Error('Failed to fetch Alice\'s prekey bundle');
    }
    
    logTo('bob', 'Establishing session with Alice...', 'system');
    // Establish session to pin Alice's identity
    await bobClient.establishSession({ userId: 'alice', deviceId: 1 }, bundle);
    
    logTo('bob', 'Generating safety number with Alice...', 'system');
    const safetyNum = await bobClient.verify('alice');
    setSafetyNumber('bob', safetyNum);
    
    logTo('bob', 'Confirming safety number...', 'system');
    // Use the confirmation object from the safety number
    await bobClient.confirmSafetyNumber(safetyNum.confirmation);
    logTo('bob', 'Safety number confirmed! Identity verified.', 'success');
  } catch (error) {
    logTo('bob', `Verification failed: ${error}`, 'error');
  }
}

// Export for global access
(window as any).initAlice = initAlice;
(window as any).connectAlice = connectAlice;
(window as any).disconnectAlice = disconnectAlice;
(window as any).aliceSend = aliceSend;
(window as any).verifyAlice = verifyAlice;
(window as any).initBob = initBob;
(window as any).connectBob = connectBob;
(window as any).disconnectBob = disconnectBob;
(window as any).bobSend = bobSend;
(window as any).verifyBob = verifyBob;
// The harness opens a store on a named database to inspect the raw records.
(window as any).openIsolatedStore = createIsolatedStore;