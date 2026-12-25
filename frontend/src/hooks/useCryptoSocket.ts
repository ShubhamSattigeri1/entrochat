import { useCallback, useEffect, useRef, useState } from 'react';
import { conversationSocketUrl, getWSTicket, pullEnvelopes } from '../api';
import type { ChatMessage, ConnectionStatus, Conversation, Participant } from '../types';
import {
  initializeCryptoClient,
  connectCryptoClient,
  disconnectCryptoClient,
  sendEncryptedMessage,
  verifyContact,
  confirmSafetyNumber,
  getCryptoClient,
  processIncomingEnvelopes,
  establishSessionForRecipient,
} from '../crypto/client';
import { ContentHint } from '@open-e2ee/signal-protocol-sdk';

interface PendingEnvelope {
  clientMessageId: string;
  content: string;
}

interface CryptoSocket {
  messages: ChatMessage[];
  status: ConnectionStatus;
  error: string | null;
  isE2EE: boolean;
  verificationStatus: 'unverified' | 'pending' | 'verified';
  safetyNumber: string | null;
  verificationLoading: boolean;
  appendMessages: (messages: ChatMessage[]) => void;
  setError: (message: string | null) => void;
  sendMessage: (content: string) => boolean;
  verifyIdentity: () => Promise<void>;
  confirmVerification: () => Promise<void>;
  establishSession: () => Promise<void>;
}

function mergeMessages(current: ChatMessage[], incoming: ChatMessage[]): ChatMessage[] {
  const byId = new Map(current.map((message) => [message.id, message]));
  for (const message of incoming) byId.set(message.id, message);
  return [...byId.values()].sort(
    (left, right) => new Date(left.created_at).getTime() - new Date(right.created_at).getTime(),
  );
}

function transcriptStorageKey(userId: string, conversationId: string): string {
  return `entrochat.transcript.${userId}.${conversationId}`;
}

function loadTranscript(userId: string, conversationId: string): ChatMessage[] {
  try {
    const raw = localStorage.getItem(transcriptStorageKey(userId, conversationId));
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed as ChatMessage[] : [];
  } catch {
    return [];
  }
}

export function useCryptoSocket(
  conversation: Conversation,
  participant: Participant,
  deviceToken: string,
  deviceId: number,
): CryptoSocket {
  const [messages, setMessages] = useState<ChatMessage[]>(
    () => loadTranscript(participant.id, conversation.id),
  );
  const [status, setStatus] = useState<ConnectionStatus>('connecting');
  const [error, setError] = useState<string | null>(null);
  const [isE2EE, setIsE2EE] = useState(false);
  const [verificationStatus, setVerificationStatus] = useState<'unverified' | 'pending' | 'verified'>('unverified');
  const [safetyNumber, setSafetyNumber] = useState<string | null>(null);
  const [verificationLoading, setVerificationLoading] = useState(false);
  const socketRef = useRef<WebSocket | null>(null);
  const pendingRef = useRef(new Map<string, PendingEnvelope>());
  const recipientUserIdRef = useRef<string>('');
  const conversationRef = useRef(conversation);
  const stoppedRef = useRef(false);
  const reconnectTimerRef = useRef<number | null>(null);
  const reconnectDelayRef = useRef(500);
  const syncingRef = useRef(false);
  const sessionPromiseRef = useRef<Promise<void> | null>(null);
  const safetyNumberRef = useRef<any>(null);

  conversationRef.current = conversation;

  useEffect(() => {
    localStorage.setItem(
      transcriptStorageKey(participant.id, conversation.id),
      JSON.stringify(messages.slice(-200)),
    );
  }, [messages, participant.id, conversation.id]);

  useEffect(() => {
    const other = conversation.participants.find((member) => member.id !== participant.id);
    recipientUserIdRef.current = other?.id ?? '';
    if (!other) sessionPromiseRef.current = null;
  }, [conversation, participant.id]);

  const appendMessages = useCallback((incoming: ChatMessage[]) => {
    setMessages((current) => mergeMessages(current, incoming));
  }, []);

  const establishSession = useCallback(async () => {
    const recipientUserId = recipientUserIdRef.current;
    if (!recipientUserId) throw new Error('No recipient found');
    if (sessionPromiseRef.current) return sessionPromiseRef.current;

    const operation = (async () => {
      // Only a genuinely absent bundle is transient. Authz/authn and server
      // failures are surfaced immediately rather than retried indiscriminately.
      for (let attempt = 1; attempt <= 5; attempt++) {
        try {
          await establishSessionForRecipient(recipientUserId, deviceId);
          return;
        } catch (reason) {
          const missingBundle = (reason as { status?: number })?.status === 404;
          if (!missingBundle || attempt === 5) throw reason;
          await new Promise((resolve) => window.setTimeout(resolve, 250));
        }
      }
    })();
    sessionPromiseRef.current = operation;
    try {
      await operation;
    } catch (reason) {
      sessionPromiseRef.current = null;
      throw reason;
    }
  }, [deviceId]);

  useEffect(() => {
    stoppedRef.current = false;
    sessionPromiseRef.current = null;

    async function synchronizePending() {
      if (syncingRef.current || stoppedRef.current) return;
      syncingRef.current = true;
      try {
        const pending = await pullEnvelopes(participant.id, deviceId, 0, deviceToken);
        if (pending.envelopes.length > 0) await processIncomingEnvelopes(pending.envelopes);
      } catch (reason) {
        if (!stoppedRef.current) {
          setError(reason instanceof Error ? reason.message : 'Could not synchronize messages.');
        }
      } finally {
        syncingRef.current = false;
      }
    }

    async function openWebSocket() {
      if (stoppedRef.current || socketRef.current) return;
      let ticket: string;
      try {
        const response = await getWSTicket({ conversation_id: conversation.id, device_token: deviceToken });
        ticket = response.ws_ticket;
      } catch (reason) {
        if (stoppedRef.current) return;
        setError(reason instanceof Error ? reason.message : 'Failed to get WebSocket ticket');
        setStatus('disconnected');
        return; // Ticket auth/membership errors are never blindly retried.
      }

      const baseUrl = conversationSocketUrl(conversation.id, participant.id).replace(
        '/api/ws/conversations/',
        '/api/v1/ws/conversations/',
      );
      const socket = new WebSocket(`${baseUrl}&ticket=${encodeURIComponent(ticket)}`);
      socketRef.current = socket;

      socket.onopen = () => {
        if (stoppedRef.current || socketRef.current !== socket) return;
        reconnectDelayRef.current = 500;
        setStatus('connected');
        setError(null);
        void synchronizePending();
      };

      socket.onmessage = (event: MessageEvent<string>) => {
        void (async () => {
          try {
            const payload = JSON.parse(event.data);
            if (payload.type === 'new_envelope') {
              if (payload.envelope?.conversation_id !== conversation.id) {
                throw new Error('Received an envelope for a different conversation');
              }
              await processIncomingEnvelopes([payload.envelope]);
            } else if (payload.type === 'envelope_ack') {
              pendingRef.current.delete(payload.client_message_id);
            } else if (payload.type === 'error') {
              setError(payload.detail || 'Unknown error');
            }
          } catch (reason) {
            if (!stoppedRef.current) {
              setError(reason instanceof Error ? reason.message : 'Could not process an incoming envelope.');
            }
          }
        })();
      };

      socket.onerror = () => {
        if (!stoppedRef.current) setStatus((current) => current === 'connected' ? 'reconnecting' : 'connecting');
      };

      socket.onclose = (event: CloseEvent) => {
        if (socketRef.current === socket) socketRef.current = null;
        if (stoppedRef.current) return;
        if (event.code === 1008) {
          setStatus('disconnected');
          setError(event.reason || 'Conversation access was revoked.');
          return;
        }
        setStatus('reconnecting');
        setError('Connection lost. Reconnecting…');
        const delay = reconnectDelayRef.current;
        reconnectDelayRef.current = Math.min(delay * 2, 10_000);
        reconnectTimerRef.current = window.setTimeout(() => void openWebSocket(), delay);
      };
    }

    async function init() {
      try {
        setStatus('connecting');
        setError(null);
        await initializeCryptoClient({
          userId: participant.id,
          deviceId,
          deviceToken,
          conversationId: conversation.id,
          onMessageDecrypted: (envelope) => {
            const sender = conversationRef.current.participants.find(
              (member) => member.id === envelope.senderId,
            );
            appendMessages([{
              id: envelope.messageId,
              conversation_id: conversation.id,
              sender_id: envelope.senderId,
              sender_display_name: sender?.display_name ?? 'Unknown',
              client_message_id: envelope.messageId,
              content: typeof envelope.content === 'string' ? envelope.content : JSON.stringify(envelope.content),
              created_at: new Date(envelope.timestamp || envelope.receivedAt || Date.now()).toISOString(),
            }]);
          },
          onSendOutcome: (event) => {
            if (event.outcome === 'completed') pendingRef.current.delete(event.clientMessageId);
            else setError(`Send failed: ${event.error || event.outcome}`);
          },
          onIdentityChanged: (event) => {
            if (event.userId === recipientUserIdRef.current) {
              sessionPromiseRef.current = null;
              setVerificationStatus('pending');
              setError('The contact identity changed. Verification is required.');
            }
          },
          onKeyTransparencyFailure: (event) => setError(`Key transparency failure: ${event.error}`),
          onDeliveryError: (event) => setError(`Delivery error: ${event.error}`),
          onProgress: () => {},
        });
        await connectCryptoClient();
        setIsE2EE(true);
        await openWebSocket();
      } catch (reason) {
        if (!stoppedRef.current) {
          setError(reason instanceof Error ? reason.message : 'Failed to initialize E2EE');
          setStatus('disconnected');
        }
      }
    }

    const handleOffline = () => {
      const socket = socketRef.current;
      if (socket && socket.readyState === WebSocket.OPEN) socket.close(4000, 'browser_offline');
    };
    const handleOnline = () => {
      if (!stoppedRef.current && !socketRef.current) void openWebSocket();
    };
    window.addEventListener('offline', handleOffline);
    window.addEventListener('online', handleOnline);

    void init();
    return () => {
      stoppedRef.current = true;
      window.removeEventListener('offline', handleOffline);
      window.removeEventListener('online', handleOnline);
      if (reconnectTimerRef.current !== null) window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
      const socket = socketRef.current;
      if (socket) {
        socket.onclose = null;
        socket.close(1000, 'client_navigation');
        socketRef.current = null;
      }
      void disconnectCryptoClient();
    };
  }, [participant.id, deviceId, deviceToken, conversation.id, appendMessages]);

  const sendMessage = useCallback((content: string): boolean => {
    const client = getCryptoClient();
    const trimmed = content.trim();
    if (!trimmed || !client || status !== 'connected') return false;
    const recipientUserId = recipientUserIdRef.current;
    if (!recipientUserId) {
      setError('No recipient found');
      return false;
    }

    const pending: PendingEnvelope = { clientMessageId: crypto.randomUUID(), content: trimmed };
    pendingRef.current.set(pending.clientMessageId, pending);
    void establishSession()
      .then(() => sendEncryptedMessage(recipientUserId, trimmed, {
        contentHint: ContentHint.Resendable,
        clientMessageId: pending.clientMessageId,
      }))
      .then((result) => {
        pendingRef.current.delete(pending.clientMessageId);
        appendMessages([{
          id: result.messageId,
          conversation_id: conversation.id,
          sender_id: participant.id,
          sender_display_name: participant.display_name,
          client_message_id: pending.clientMessageId,
          content: trimmed,
          created_at: new Date(result.clientTimestamp || Date.now()).toISOString(),
        }]);
        setError(null);
      })
      .catch((reason) => {
        pendingRef.current.delete(pending.clientMessageId);
        if (reason instanceof Error && reason.name === 'UntrustedIdentityError') {
          setVerificationStatus('pending');
          setError(`Untrusted identity: ${reason.message}`);
        } else {
          setError(`Send failed: ${reason instanceof Error ? reason.message : 'Unknown error'}`);
        }
      });
    return true;
  }, [status, establishSession, appendMessages, conversation.id, participant]);

  const verifyIdentity = useCallback(async () => {
    if (!getCryptoClient()) return;
    const recipientUserId = recipientUserIdRef.current;
    if (!recipientUserId) {
      setError('No recipient found');
      return;
    }
    try {
      setError(null);
      setVerificationLoading(true);
      await establishSession();
      const generated = await verifyContact(recipientUserId);
      safetyNumberRef.current = generated;
      setSafetyNumber(generated.numeric || '');
      setVerificationStatus('pending');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Verification failed');
    } finally {
      setVerificationLoading(false);
    }
  }, [establishSession]);

  const confirmVerification = useCallback(async () => {
    const pending = safetyNumberRef.current;
    if (!pending) {
      setError('No pending verification');
      return;
    }
    try {
      setError(null);
      setVerificationLoading(true);
      await confirmSafetyNumber(pending.confirmation);
      setVerificationStatus('verified');
      safetyNumberRef.current = null;
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Verification confirmation failed');
    } finally {
      setVerificationLoading(false);
    }
  }, []);

  return {
    messages,
    status,
    error,
    isE2EE,
    verificationStatus,
    safetyNumber,
    verificationLoading,
    appendMessages,
    setError,
    sendMessage,
    verifyIdentity,
    confirmVerification,
    establishSession,
  };
}
