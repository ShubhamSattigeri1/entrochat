import { useEffect, useState, type FormEvent } from 'react'
import {
  createConversation,
  joinConversation,
  listConversations,
  getConversation,
} from '../api'
import type { Conversation, Participant } from '../types'
import { Brand } from './Brand'

interface ConversationHubProps {
  participant: Participant
  deviceToken: string
  onOpen: (conversation: Conversation) => void
  onSwitchIdentity: () => void
}

export function ConversationHub({
  participant,
  deviceToken,
  onOpen,
  onSwitchIdentity,
}: ConversationHubProps) {
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [conversationId, setConversationId] = useState('')
  const [joinToken, setJoinToken] = useState('')
  const [loadingList, setLoadingList] = useState(true)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function loadConversations() {
    try {
      setConversations(await listConversations(deviceToken))
      setError(null)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not load conversations.')
    } finally {
      setLoadingList(false)
    }
  }

  async function refreshConversations() {
    setLoadingList(true)
    await loadConversations()
  }

  useEffect(() => {
    let active = true
    listConversations(deviceToken)
      .then((items) => {
        if (active) {
          setConversations(items)
          setError(null)
        }
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(
            reason instanceof Error ? reason.message : 'Could not load conversations.',
          )
        }
      })
      .finally(() => {
        if (active) setLoadingList(false)
      })
    return () => {
      active = false
    }
  }, [])

  async function handleCreate() {
    setWorking(true)
    setError(null)
    try {
      onOpen(await createConversation(participant.id, deviceToken))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not create conversation.')
    } finally {
      setWorking(false)
    }
  }

  async function handleJoin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const cleanId = conversationId.trim()
    if (!cleanId || !joinToken.trim()) return
    setWorking(true)
    setError(null)
    try {
      onOpen(await joinConversation(cleanId, participant.id, joinToken.trim(), deviceToken))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not join conversation.')
    } finally {
      setWorking(false)
    }
  }

  async function handleJoinAvailable(id: string) {
    setWorking(true)
    setError(null)
    try {
      onOpen(await getConversation(id, deviceToken))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not join conversation.')
    } finally {
      setWorking(false)
    }
  }

  return (
    <main className="app-shell">
      <header className="app-topbar">
        <Brand compact />
        <div className="identity-chip">
          <span className="avatar avatar--small">{participant.display_name[0]?.toUpperCase()}</span>
          <span>{participant.display_name}</span>
          <button className="text-button" onClick={onSwitchIdentity} type="button">
            Switch
          </button>
        </div>
      </header>

      <section className="hub-layout">
        <div className="hub-heading">
          <p className="eyebrow">YOUR MESSAGES</p>
          <h1>Good to see you, {participant.display_name}.</h1>
          <p className="muted">Start a new room or pick up a conversation.</p>
        </div>

        {error && <p className="form-error hub-error" role="alert">{error}</p>}

        <div className="hub-actions">
          <section className="action-card action-card--accent">
            <div className="action-icon" aria-hidden="true">✦</div>
            <h2>Start a conversation</h2>
            <p>Create a room and share its identifier with another participant.</p>
            <button
              className="button button--primary"
              disabled={working}
              onClick={() => void handleCreate()}
              type="button"
            >
              {working ? 'Please wait…' : 'Create conversation'}
              <span aria-hidden="true">→</span>
            </button>
          </section>

          <form className="action-card" onSubmit={(event) => void handleJoin(event)}>
            <div className="action-icon action-icon--muted" aria-hidden="true">↗</div>
            <h2>Join with an ID</h2>
            <p>Paste the conversation identifier and invitation token shared with you.</p>
            <label className="visually-hidden" htmlFor="conversation-id">
              Conversation identifier
            </label>
            <input
              id="conversation-id"
              autoComplete="off"
              placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
              value={conversationId}
              onChange={(event) => setConversationId(event.target.value)}
            />
            <label className="visually-hidden" htmlFor="join-token">
              Invitation token
            </label>
            <input
              id="join-token"
              autoComplete="off"
              placeholder="Invitation token"
              value={joinToken}
              onChange={(event) => setJoinToken(event.target.value)}
            />
            <button
              className="button button--secondary"
              disabled={working || !conversationId.trim() || !joinToken.trim()}
              type="submit"
            >
              Join conversation
            </button>
          </form>
        </div>

        <section className="conversation-list-section">
          <div className="section-heading">
            <div>
              <h2>Available conversations</h2>
              <p className="muted">Rooms where you are a member</p>
            </div>
            <button
              className="text-button"
              onClick={() => void refreshConversations()}
              type="button"
            >
              Refresh
            </button>
          </div>
          {loadingList ? (
            <div className="empty-state"><span className="spinner" /> Loading conversations…</div>
          ) : conversations.length === 0 ? (
            <div className="empty-state">
              <span className="empty-icon" aria-hidden="true">⌁</span>
              <strong>No conversations yet</strong>
              <span>Create a room and invite someone with its ID.</span>
            </div>
          ) : (
            <ul className="conversation-list">
              {conversations.map((conversation) => (
                <li className="conversation-row" key={conversation.id}>
                  <div className="conversation-row__icon" aria-hidden="true">↗</div>
                  <div className="conversation-row__details">
                    <strong>
                      {conversation.participants.map((member) => member.display_name).join(', ')}
                    </strong>
                    <span className="conversation-id">{conversation.id}</span>
                  </div>
                  <span className="member-count">
                    {conversation.participants.length} participant
                    {conversation.participants.length === 1 ? '' : 's'}
                  </span>
                  <button
                    className="button button--small button--secondary"
                    disabled={working}
                    onClick={() => void handleJoinAvailable(conversation.id)}
                    type="button"
                  >
                    Open
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </section>
      <footer className="app-footer">
        <span>EntroChat is a research prototype.</span>
        <span>One-to-one messages use the E2EE research transport.</span>
      </footer>
    </main>
  )
}
