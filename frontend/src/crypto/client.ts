import {
  createSignalProtocolClient,
  DefaultSignalProtocolClient,
  PostQuantumPolicy,
  BraidPolicy,
  type SafetyNumber,
  type SafetyNumberConfirmation,
  type SendResult,
  type SendOptions,
  type ContentRecoveryPolicy,
  type ContentRecoveryMode,
  type SenderKeyDistributionMessage,
} from '@open-e2ee/signal-protocol-sdk';
import { createRelayAdapter, mapBackendEnvelope } from './relay';
import type { SignalProtocolRelayServer } from '@open-e2ee/signal-protocol-sdk';
import { createIsolatedStore, getUserDatabaseName } from './storage';

export interface CryptoClientConfig {
  userId: string;
  deviceId: number;
  deviceToken: string;
  conversationId?: string;
  onMessageDecrypted?: (envelope: any) => void;
  onSendOutcome?: (event: { outcome: string; clientMessageId: string; error?: string }) => void;
  onIdentityChanged?: (event: { userId: string; trustState: string }) => void;
  onKeyTransparencyFailure?: (event: { error: string }) => void;
  onDeliveryError?: (event: { envelopeId: string; error: string }) => void;
  onProgress?: (stage: { stage: string; percent: number; message: string }) => void;
}

let clientInstance: DefaultSignalProtocolClient | null = null;
let relayInstance: SignalProtocolRelayServer | null = null;
let currentConfig: CryptoClientConfig | null = null;

/**
 * Initializes the Signal Protocol client for the current user.
 * This should be called once per user session.
 */
export async function initializeCryptoClient(config: CryptoClientConfig): Promise<DefaultSignalProtocolClient> {
  if (clientInstance) {
    // Stop existing client if re-initializing
    await clientInstance.stop();
    clientInstance = null;
  }

  currentConfig = config;

  // Create isolated storage for this user
  const dbName = getUserDatabaseName(config.userId);
  const storage = await createIsolatedStore(dbName);

  // Create relay adapter with explicit backend/SDK wire conversion.
  const relay = createRelayAdapter({
    getDeviceToken: () => config.deviceToken,
    getConversationId: () => config.conversationId ?? null,
  });
  relayInstance = relay;

  // Create the client
  clientInstance = await createSignalProtocolClient({
    identity: { userId: config.userId, deviceId: config.deviceId },
    adapters: { storage, relay },
    protocol: {
      postQuantum: PostQuantumPolicy.Required,
      braid: BraidPolicy.Required,
      contentRecovery: {
        mode: 'allow-co-located-key' as ContentRecoveryMode,
        retentionMs: 14 * 24 * 60 * 60 * 1000,
        isCurrentMember: async () => true,
      } as ContentRecoveryPolicy,
    },
    onProgress: config.onProgress,
  });

  // Register hooks - the SDK expects specific event types
  if (config.onMessageDecrypted) {
    clientInstance.registerHook('onMessageDecrypted', config.onMessageDecrypted);
  }
  if (config.onSendOutcome) {
    clientInstance.registerHook('onSendOutcome', (event: any) => {
      config.onSendOutcome!({
        outcome: event.outcome,
        clientMessageId: event.clientMessageId,
        error: event.error?.message,
      });
    });
  }
  if (config.onIdentityChanged) {
    clientInstance.registerHook('onIdentityChanged', (event: any) => {
      config.onIdentityChanged!({
        userId: event.userId,
        trustState: event.trustState,
      });
    });
  }
  if (config.onKeyTransparencyFailure) {
    clientInstance.registerHook('onKeyTransparencyFailure', (event: any) => {
      config.onKeyTransparencyFailure!({
        error: event.error?.message || String(event.error),
      });
    });
  }
  if (config.onDeliveryError) {
    clientInstance.registerHook('onDeliveryError', (event: any) => {
      config.onDeliveryError!({
        envelopeId: event.envelopeId,
        error: event.error?.message || String(event.error),
      });
    });
  }

  return clientInstance;
}

/**
 * Gets the current client instance.
 */
export function getCryptoClient(): DefaultSignalProtocolClient | null {
  return clientInstance;
}

export function getRelayAdapter(): SignalProtocolRelayServer | null {
  return relayInstance;
}

/**
 * Connects to the relay and registers the device.
 */
export async function connectCryptoClient(): Promise<void> {
  if (!clientInstance) {
    throw new Error('Client not initialized');
  }
  await clientInstance.syncToServer();
  clientInstance.startRelaySubscription();
}

/**
 * Disconnects from the relay.
 */
export async function disconnectCryptoClient(): Promise<void> {
  if (!clientInstance) {
    return;
  }
  clientInstance.stopRelaySubscription();
  await clientInstance.stop();
  clientInstance = null;
  relayInstance = null;
  currentConfig = null;
}

/**
 * Sends an encrypted message.
 */
export async function sendEncryptedMessage(
  recipientUserId: string,
  content: string,
  options?: SendOptions
): Promise<SendResult> {
  if (!clientInstance) {
    throw new Error('Client not initialized');
  }
  return clientInstance.send(recipientUserId, content, options);
}

/**
 * Establishes a session with a recipient (for verification).
 */
export async function establishSessionWith(address: any, prekeyBundle: any): Promise<void> {
  if (!clientInstance) {
    throw new Error('Client not initialized');
  }
  await clientInstance.establishSession(address, prekeyBundle);
}

/**
 * Generates a safety number for verification.
 */
export async function verifyContact(userId: string): Promise<SafetyNumber> {
  if (!clientInstance) {
    throw new Error('Client not initialized');
  }
  return clientInstance.verify(userId);
}

/**
 * Confirms a safety number.
 */
export async function confirmSafetyNumber(confirmation: SafetyNumberConfirmation): Promise<void> {
  if (!clientInstance) {
    throw new Error('Client not initialized');
  }
  await clientInstance.confirmSafetyNumber(confirmation);
}

/**
 * Checks if a contact is verified.
 */
export function isContactVerified(_userId: string): boolean {
  // The SDK doesn't expose isVerified directly on the interface
  // In practice, you'd check the contact's trust state
  return false;
}

/**
 * Gets the current client configuration.
 */
export function getClientConfig(): CryptoClientConfig | null {
  return currentConfig;
}

/**
 * Process incoming envelopes from WebSocket.
 */
export async function processIncomingEnvelopes(envelopes: any[]): Promise<void> {
  if (!clientInstance) throw new Error('Client not initialized');
  const mapped = envelopes.map(mapBackendEnvelope) as any[];
  const result = await clientInstance.receiveIncomingEnvelopes(mapped);
  if (relayInstance) {
    await Promise.all(
      result.processedMessageIds.map((envelopeId) => relayInstance!.markDelivered(envelopeId)),
    );
  }
  await clientInstance.processPendingReceives();
}

export async function establishSessionForRecipient(recipientUserId: string, deviceId = 1): Promise<void> {
  if (!clientInstance || !relayInstance) throw new Error('Client not initialized');
  const bundle = await relayInstance.fetchPreKeyBundle(recipientUserId, deviceId);
  if (!bundle) {
    const error = new Error('Peer prekey bundle is not available') as Error & { status: number };
    error.status = 404;
    throw error;
  }
  await clientInstance.establishSession({ userId: recipientUserId, deviceId }, bundle);
}

// =============================================================================
// Group E2EE methods (Phase 6.1)
// =============================================================================

/**
 * Create a sender key for group messaging.
 * Call this when joining a group or when the group needs key rotation.
 * Distribute the returned message to all group members via pairwise sessions.
 */
/**
 * Create a sender key for group messaging.
 * Call this when joining a group or when the group needs key rotation.
 * Distribute the returned message to all group members via pairwise sessions.
 */
export async function createGroupSenderKey(groupId: string): Promise<{
  distributionMessage: SenderKeyDistributionMessage;
}> {
  if (!clientInstance) throw new Error('Client not initialized');
  return clientInstance.createGroupSenderKey(groupId);
}

/**
 * Rotate sender key for a group (forward secrecy on membership changes).
 * Call this after removing a member from a group.
 */
export async function rotateGroupSenderKey(groupId: string): Promise<{
  distributionMessage: SenderKeyDistributionMessage;
}> {
  if (!clientInstance) throw new Error('Client not initialized');
  return clientInstance.rotateGroupSenderKey(groupId);
}

/**
 * Distribute sender key to a single group member via pairwise session.
 * The distribution message is sent as an envelope to the recipient.
 */
export async function distributeSenderKeyToUser(
  groupId: string,
  recipientUserId: string,
): Promise<void> {
  if (!clientInstance) throw new Error('Client not initialized');
  await clientInstance.distributeSenderKeyToUser(groupId, recipientUserId);
}

/**
 * Distribute sender key to all group members.
 * Called after group creation or after key rotation.
 */
export async function distributeGroupSenderKey(
  groupId: string,
  memberUserIds: string[],
): Promise<void> {
  if (!clientInstance) throw new Error('Client not initialized');
  await clientInstance.distributeGroupSenderKey(groupId, memberUserIds);
}

/**
 * Get the current sender key distribution message for a group.
 * Returns null if no sender key exists yet.
 */
export async function getGroupSenderKeyDistribution(
  groupId: string,
): Promise<SenderKeyDistributionMessage | null> {
  if (!clientInstance) throw new Error('Client not initialized');
  return clientInstance.getGroupSenderKeyDistribution(groupId);
}

/**
 * Check if we have a sender key for a group.
 */
export async function hasGroupSenderKey(groupId: string): Promise<boolean> {
  if (!clientInstance) throw new Error('Client not initialized');
  return clientInstance.hasGroupSenderKey(groupId);
}

/**
 * Process a sender key distribution message from another group member.
 * Call this when receiving a sender key distribution message via pairwise session.
 */
export async function processGroupSenderKeyDistribution(
  groupId: string,
  senderId: string,
  senderDeviceId: number,
  message: SenderKeyDistributionMessage,
): Promise<void> {
  if (!clientInstance) throw new Error('Client not initialized');
  await clientInstance.processGroupSenderKeyDistribution(
    groupId,
    senderId,
    senderDeviceId,
    message,
  );
}

/**
 * Encrypt a message for a group using sender key (O(1) encryption).
 * All group members can decrypt the same ciphertext.
 * Returns base64-encoded ciphertext ready to send as envelope payload.
 */
export async function encryptGroupMessage(
  groupId: string,
  plaintext: string,
): Promise<string> {
  if (!clientInstance) throw new Error('Client not initialized');
  const ciphertext = await clientInstance.encryptGroupMessage(groupId, plaintext);
  // ciphertext is Uint8Array; base64-encode for transport
  let binary = '';
  for (let i = 0; i < ciphertext.length; i++) {
    binary += String.fromCharCode(ciphertext[i]);
  }
  return btoa(binary);
}

/**
 * Handle group membership change with appropriate sender key actions.
 * Call this after add/remove/metadata changes.
 */
export async function handleGroupMembershipChange(
  groupId: string,
  change: 'member_added' | 'member_removed' | 'metadata_changed',
): Promise<{
  rotated: boolean;
  distributionMessage?: SenderKeyDistributionMessage;
}> {
  if (!clientInstance) throw new Error('Client not initialized');
  return clientInstance.handleGroupMembershipChange(groupId, change);
}

/**
 * Delete sender key when leaving a group.
 */
export async function deleteGroupSenderKey(groupId: string): Promise<void> {
  if (!clientInstance) throw new Error('Client not initialized');
  await clientInstance.deleteGroupSenderKey(groupId);
}