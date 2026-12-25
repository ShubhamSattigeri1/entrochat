/**
 * GroupChat component - encrypted group messaging.
 *
 * Provides a UI for group conversation using the Signal Protocol SDK v15
 * GroupManager for group state and the DefaultSignalProtocolClient for
 * sender-key-based message encryption/decryption.
 *
 * All group cryptographic state remains client-side. The backend only relays
 * opaque encrypted envelopes and never sees plaintext or group keys.
 */

import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  pullEnvelopes,
  addGroupMembers,
  removeGroupMember,
  type GroupConversation,
} from '../api'
import {
  createGroupSenderKey,
  rotateGroupSenderKey,
  distributeGroupSenderKey,
  distributeSenderKeyToUser,
  encryptGroupMessage,
  hasGroupSenderKey,
  getCryptoClient,
  processIncomingEnvelopes,
} from '../crypto/client'

interface ChatMessage {
  id: string
  senderId: string
  senderDisplayName: string
  content: string
  createdAt: string
}

interface GroupChatProps {
  group: GroupConversation
  userId: string
  deviceToken: string
  deviceId: number
  onMemberChange: () => void
}

export function GroupChat({ group, userId, deviceToken, deviceId, onMemberChange }: GroupChatProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [members, setMembers] = useState<{ user_id: string; status: string }[]>([])
  const draftRef = useRef<HTMLInputElement | null>(null)

  // Initialize group crypto and load members on mount
  useEffect(() => {
    let cancelled = false
    async function init() {
      try {
        setLoading(true)
        setError(null)

        // Load group members from backend
        const membersResp = await fetch(
          `/api/v1/groups/${encodeURIComponent(group.id)}/members`,
          {
            headers: {
              Accept: 'application/json',
              Authorization: `Bearer ${deviceToken}`,
            },
          },
        )
        if (membersResp.ok) {
          const memberData: { user_id: string; status: string }[] = await membersResp.json()
          if (!cancelled) setMembers(memberData)
        }

        // Initialize GroupManager for this user+group
        const manager = await import('../crypto/group-manager').then((m) =>
          m.getGroupManager(
            userId,
            group.id,
            deviceToken,
            new Uint8Array(16),
            new Uint8Array(32),
            async () => {
              const tokenResp = await fetch('/api/v1/auth/device-token', {
                method: 'POST',
                headers: {
                  Accept: 'application/json',
                  'Content-Type': 'application/json',
                  Authorization: `Bearer ${deviceToken}`,
                },
                body: JSON.stringify({
                  user_id: group.id,
                  device_id: deviceId,
                  credentials: {},
                }),
              })
              if (!tokenResp.ok) throw new Error('Failed to get device token')
              const tokenData = await tokenResp.json()
              const encoder = new TextEncoder()
              return encoder.encode(tokenData.device_token)
            },
            async (request: Uint8Array) => request,
          ),
        )

        // Ensure sender key exists for this group
        const hasKey = await hasGroupSenderKey(group.id)
        if (!hasKey) {
          await createGroupSenderKey(group.id)
          // Distribute to all group members via pairwise sessions
          const memberIds = members.map((m) => m.user_id)
          await distributeGroupSenderKey(group.id, memberIds)
        }

        // Sync group state from server
        const { syncGroupState } = await import('../crypto/group-manager')
        await syncGroupState(manager, group.id)

        // Register onMessageDecrypted hook to display decrypted messages
        const client = getCryptoClient()
        if (client) {
          client.registerHook('onMessageDecrypted', (envelope: any) => {
            if (!cancelled && envelope.conversationId === group.id) {
              setMessages((prev) => {
                if (prev.some((m) => m.id === envelope.messageId)) return prev
                return [...prev, {
                  id: envelope.messageId,
                  senderId: envelope.senderId,
                  senderDisplayName: envelope.senderDisplayName || 'Unknown',
                  content: typeof envelope.content === 'string' ? envelope.content : JSON.stringify(envelope.content),
                  createdAt: new Date(envelope.timestamp || Date.now()).toISOString(),
                }]
              })
            }
          })
        }

        if (!cancelled) setLoading(false)
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to initialize group')
          setLoading(false)
        }
      }
    }

    init()
    return () => {
      cancelled = true
    }
  }, [group.id, deviceToken, deviceId])

  // Pull and decrypt incoming envelopes
  useEffect(() => {
    let cancelled = false
    async function pullAndDecrypt() {
      if (cancelled) return
      try {
        const result = await pullEnvelopes(userId, deviceId, 0, deviceToken)
        if (result.envelopes.length > 0) {
          const mapped = result.envelopes.map((env: any) => ({
            id: env.id,
            senderUserId: env.sender_user_id,
            senderDeviceId: env.sender_device_id,
            ciphertext: env.ciphertext,
            messageType: env.message_type || 'ciphertext',
            timestamp: env.timestamp || Date.now(),
            serverTimestamp: env.server_timestamp,
            clientMessageId: env.client_message_id,
            conversationId: env.conversation_id,
            targetUserId: env.target_user_id,
            targetDeviceId: env.target_device_id,
          }))
          await processIncomingEnvelopes(mapped)
        }
      } catch (err) {
        console.error('Failed to pull group envelopes:', err)
      }
    }

    const interval = setInterval(pullAndDecrypt, 3000)
    pullAndDecrypt()

    return () => {
      cancelled = true
      clearInterval(interval)
    }
  }, [group.id, userId, deviceId, deviceToken])

  const handleSend = async (event: FormEvent) => {
    event.preventDefault()
    const input = draftRef.current
    if (!input?.value.trim()) return

    const plaintext = input.value.trim()
    input.value = ''

    try {
      setError(null)

      // Encrypt using sender key (O(1) - same ciphertext for all members)
      const ciphertextB64 = await encryptGroupMessage(group.id, plaintext)

      // Send envelope to each group member
      const memberIds = members.map((m) => m.user_id)

      const sendPromises = memberIds.map((targetUserId) =>
        fetch('/api/v1/envelopes', {
          method: 'POST',
          headers: {
            Accept: 'application/json',
            'Content-Type': 'application/json',
            Authorization: `Bearer ${deviceToken}`,
          },
          body: JSON.stringify({
            conversation_id: group.id,
            target_user_id: targetUserId,
            target_device_id: deviceId,
            sender_user_id: group.id,
            sender_device_id: deviceId,
            ciphertext: ciphertextB64,
            message_type: 'ciphertext',
            delivery_class: 'user-visible',
            timestamp: Date.now(),
            content_hint: 0,
          }),
        }),
      )

      const results = await Promise.all(sendPromises)
      const failed = results.filter((r) => !r.ok)
      if (failed.length > 0) {
        throw new Error(`Failed to send to ${failed.length} member(s)`)
      }

      // Optimistically add our own message
      const now = new Date().toISOString()
      setMessages((prev) => [
        ...prev,
        {
          id: `local-${Date.now()}`,
          senderId: 'me',
          senderDisplayName: 'Me',
          content: plaintext,
          createdAt: now,
        },
      ])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to send message')
    }
  }

  const handleAddMember = async (userIdToAdd: string) => {
    try {
      await addGroupMembers(group.id, [userIdToAdd], deviceToken)
      await distributeSenderKeyToUser(group.id, userIdToAdd)
      onMemberChange()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add member')
    }
  }

  const handleRemoveMember = async (userIdToRemove: string) => {
    try {
      await removeGroupMember(group.id, userIdToRemove, deviceToken)
      // Rotate sender key for forward secrecy
      await rotateGroupSenderKey(group.id)
      const remainingMembers = members.filter((m) => m.user_id !== userIdToRemove)
      await distributeGroupSenderKey(group.id, remainingMembers.map((m) => m.user_id))
      onMemberChange()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to remove member')
    }
  }

  if (loading) return <div className="org-loading">Loading group…</div>
  if (error) return <div className="org-error">{error}</div>

  return (
    <div className="org-group-chat">
      <div className="org-group-header">
        <h2>{group.name}</h2>
        <span className={`org-group-status org-group-status--${group.status}`}>{group.status}</span>
      </div>

      {error && <p className="org-error">{error}</p>}

      <div className="org-messages">
        <div className="org-message-area">
          {messages.length === 0 && (
            <p className="muted">No messages yet. Send the first encrypted message.</p>
          )}
          {messages.map((msg) => (
            <div
              key={msg.id}
              className={`org-message ${msg.senderId === 'me' ? 'org-message--own' : ''}`}
            >
              {msg.senderId !== 'me' && (
                <span className="org-message-sender">{msg.senderDisplayName}</span>
              )}
              <div className="org-message-bubble">
                <p>{msg.content}</p>
                <time dateTime={msg.createdAt}>
                  {new Date(msg.createdAt).toLocaleTimeString([], {
                    hour: '2-digit',
                    minute: '2-digit',
                  })}
                </time>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="org-composer">
        <input
          ref={draftRef}
          type="text"
          placeholder="Write a group message…"
          onKeyDown={(e) => e.key === 'Enter' && handleSend(e as unknown as FormEvent)}
        />
        <button className="button button--primary" onClick={handleSend}>
          Send
        </button>
      </div>

      <div className="org-group-members">
        <h3>Members ({members.length})</h3>
        <ul className="org-member-list">
          {members.map((m) => (
            <li key={m.user_id} className="org-member-item">
              <span className="org-member-avatar">{m.user_id[0]?.toUpperCase()}</span>
              <span className="org-member-id">{m.user_id}</span>
              <span className={`org-member-status org-member-status--${m.status}`}>{m.status}</span>
              {m.user_id !== group.id && (
                <button
                  className="org-btn org-btn--remove"
                  onClick={() => handleRemoveMember(m.user_id)}
                  title="Remove member"
                >
                  Remove
                </button>
              )}
            </li>
          ))}
        </ul>
        <div className="org-add-member">
          <input
            type="text"
            placeholder="Add member by user ID"
          />
          <button
            className="button button--secondary"
            onClick={() => {
              const input = document.querySelector(
                '.org-add-member input[type="text"]',
              ) as HTMLInputElement | null
              if (input?.value) {
                void handleAddMember(input.value.trim())
                input.value = ''
              }
            }}
          >
            Add
          </button>
        </div>
      </div>
    </div>
  )
}
