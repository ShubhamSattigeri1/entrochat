import { useEffect, useRef, useState, type FormEvent } from 'react'
import { getConversation, getConversationHistory, leaveConversation } from '../api'
import { useCryptoSocket } from '../hooks/useCryptoSocket'
import type { Conversation, Participant, DeviceInfo } from '../types'
import { Brand } from './Brand'
import { VerificationDialog } from './VerificationDialog'

interface ChatScreenProps {
  conversation: Conversation
  participant: Participant
  onLeft: () => void
  device: DeviceInfo | null
}

function formatTime(timestamp: string): string {
  const date = new Date(timestamp)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat(undefined, {
    hour: 'numeric',
    minute: '2-digit',
  }).format(date)
}

export function ChatScreen({ conversation, participant, onLeft, device }: ChatScreenProps) {
  const [currentConversation, setCurrentConversation] = useState(conversation)
  const { messages, status, error, isE2EE, verificationStatus, safetyNumber, verificationLoading, appendMessages, setError, sendMessage, verifyIdentity, confirmVerification } = useCryptoSocket(
    currentConversation,
    participant,
    device?.deviceToken ?? '',
    device?.deviceId ?? 1,
  )
  const [showVerification, setShowVerification] = useState(false)
  const [draft, setDraft] = useState('')
  const [historyLoading, setHistoryLoading] = useState(true)
  const [leaving, setLeaving] = useState(false)
  const [leaveError, setLeaveError] = useState<string | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => setCurrentConversation(conversation), [conversation])

  // A creator opens the room before the invitee joins. Refresh only this
  // expected roster transition; authentication and server failures surface.
  useEffect(() => {
    if (!device || currentConversation.participants.length >= 2) return
    let active = true
    const refresh = async () => {
      try {
        const updated = await getConversation(currentConversation.id, device.deviceToken)
        if (active) setCurrentConversation(updated)
      } catch (reason) {
        if (active) setError(reason instanceof Error ? reason.message : 'Could not refresh participants.')
      }
    }
    const interval = window.setInterval(() => void refresh(), 1000)
    const timeout = window.setTimeout(() => window.clearInterval(interval), 60_000)
    return () => {
      active = false
      window.clearInterval(interval)
      window.clearTimeout(timeout)
    }
  }, [currentConversation.id, currentConversation.participants.length, device, setError])

  useEffect(() => {
    if (!device) return
    let active = true
    getConversationHistory(currentConversation.id, participant.id, device.deviceToken)
      .then((history) => {
        if (active) appendMessages(history)
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : 'Could not load message history.')
      })
      .finally(() => {
        if (active) setHistoryLoading(false)
      })
    return () => {
      active = false
    }
  }, [appendMessages, currentConversation.id, participant.id, device, setError])

  useEffect(() => {
    if (typeof bottomRef.current?.scrollIntoView === 'function') {
      bottomRef.current.scrollIntoView({ behavior: 'smooth', block: 'end' })
    }
  }, [messages.length])

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!draft.trim() || !sendMessage(draft)) return
    setDraft('')
  }

  async function handleLeave() {
    if (!device) return
    setLeaving(true)
    setLeaveError(null)
    try {
      await leaveConversation(currentConversation.id, participant.id, device.deviceToken)
      onLeft()
    } catch (reason) {
      setLeaveError(reason instanceof Error ? reason.message : 'Could not leave conversation.')
      setLeaving(false)
    }
  }

  const statusLabel = {
    connecting: 'Connecting',
    connected: 'Connected',
    reconnecting: 'Reconnecting',
    disconnected: 'Disconnected',
  }[status]
  const verificationLabel = {
    unverified: 'Unverified',
    pending: 'Pending Verification',
    verified: 'Verified',
  }[verificationStatus]
  const verificationColor = {
    unverified: 'verification-unverified',
    pending: 'verification-pending',
    verified: 'verification-verified',
  }[verificationStatus]

  return (
    <main className="chat-shell">
      <header className="app-topbar chat-topbar">
        <Brand compact />
        <button className="text-button back-button" onClick={onLeft} type="button">
          <span aria-hidden="true">←</span> Conversations
        </button>
      </header>

      <section className="chat-layout">
        <header className="chat-header">
          <div className="chat-header__identity">
            <div className="avatar avatar--conversation" aria-hidden="true">
              {currentConversation.participants.length > 1 ? '✦' : '↗'}
            </div>
            <div>
              <h1>Conversation</h1>
              <p className="conversation-id">{currentConversation.id}</p>
              {currentConversation.join_token && (
                <p className="conversation-invitation">
                  Invitation token: <code data-testid="join-token">{currentConversation.join_token}</code>
                </p>
              )}
            </div>
          </div>
          <div className="chat-header__actions">
            <div className="e2ee-status">
              <span className={`e2ee-badge ${isE2EE ? 'e2ee-enabled' : 'e2ee-disabled'}`}>
                {isE2EE ? '🔒 End-to-End Encrypted' : '⚠️ Not Encrypted'}
              </span>
              {isE2EE && (
                <span className={`verification-status ${verificationColor}`}>
                  <span className="status-dot" />
                  {verificationLabel}
                </span>
              )}
              {isE2EE && verificationStatus === 'unverified' && (
                <span className="session-establishing" title="Session is established on first send or verification">
                  ⏳ Secure session on demand
                </span>
              )}
            </div>
            <span className={`connection-status connection-status--${status}`}>
              <span className="status-dot" />
              {statusLabel}
            </span>
            {isE2EE && verificationStatus !== 'verified' && (
              <button
                className="button button--small button--ghost"
                onClick={() => { setShowVerification(true); void verifyIdentity() }}
                type="button"
                disabled={verificationLoading || currentConversation.participants.length < 2}
              >
                {verificationLoading ? 'Verifying…' : 'Verify Identity'}
              </button>
            )}
            <button
              className="button button--small button--ghost"
              disabled={leaving}
              onClick={() => void handleLeave()}
              type="button"
            >
              {leaving ? 'Leaving…' : 'Leave'}
            </button>
          </div>
        </header>

        <div className="participant-strip">
          <span className="participant-strip__label">IN THIS ROOM</span>
          {currentConversation.participants.map((member) => (
            <span className="participant-tag" key={member.id}>
              <span className="avatar avatar--tiny">{member.display_name[0]?.toUpperCase()}</span>
              {member.display_name}
              {member.id === participant.id && <span className="you-tag">YOU</span>}
            </span>
          ))}
        </div>

        <section className="message-area" aria-label="Message history">
          {historyLoading && messages.length === 0 ? (
            <div className="empty-state"><span className="spinner" /> Loading messages…</div>
          ) : messages.length === 0 ? (
            <div className="empty-state message-empty">
              <span className="empty-icon" aria-hidden="true">⌁</span>
              <strong>This is the beginning</strong>
              <span>Send a message to start the conversation.</span>
            </div>
          ) : (
            <ol className="message-list" aria-live="polite">
              {messages.map((message) => {
                const own = message.sender_id === participant.id
                return (
                  <li className={`message-row${own ? ' message-row--own' : ''}`} key={message.id}>
                    {!own && (
                      <span className="avatar avatar--tiny message-avatar">
                        {message.sender_display_name[0]?.toUpperCase()}
                      </span>
                    )}
                    <div className={`message-bubble${own ? ' message-bubble--own' : ''}`}>
                      {!own && <span className="message-sender">{message.sender_display_name}</span>}
                      <p>{message.content}</p>
                      <time dateTime={message.created_at}>{formatTime(message.created_at)}</time>
                    </div>
                  </li>
                )
              })}
              <li className="message-scroll-anchor" aria-hidden="true"><div ref={bottomRef} /></li>
            </ol>
          )}
        </section>

        {(error || leaveError) && <p className="form-error chat-error" role="alert">{leaveError ?? error}</p>}

        <form className="composer" onSubmit={handleSubmit}>
          <input
            aria-label="Write a message"
            autoComplete="off"
            maxLength={4000}
            placeholder={status === 'connected' ? 'Write a message…' : 'Waiting for connection…'}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
          />
          <span className="composer-hint">Enter to send</span>
          <button
            className="button button--primary send-button"
            disabled={status !== 'connected' || !draft.trim() || currentConversation.participants.length < 2}
            type="submit"
            aria-label="Send message"
          >
            <span>Send</span><span aria-hidden="true">↑</span>
          </button>
        </form>
        <p className="chat-disclaimer">
          {isE2EE ? 'Messages are end-to-end encrypted' : 'Prototype transport only · Messages are not end-to-end encrypted'}
        </p>
      </section>

      <VerificationDialog
        isOpen={showVerification}
        onClose={() => setShowVerification(false)}
        onVerify={verifyIdentity}
        onConfirm={confirmVerification}
        verificationStatus={verificationStatus}
        safetyNumber={safetyNumber}
        error={error}
        loading={verificationLoading}
      />
    </main>
  )
}
