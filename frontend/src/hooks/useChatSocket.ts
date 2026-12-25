import { useCallback, useEffect, useRef, useState } from 'react'
import { conversationSocketUrl } from '../api'
import type { ChatMessage, ConnectionStatus } from '../types'

interface PendingMessage {
  client_message_id: string
  content: string
}

function isMessage(value: unknown): value is ChatMessage {
  if (typeof value !== 'object' || value === null) return false
  const message = value as Record<string, unknown>
  return (
    typeof message.id === 'string' &&
    typeof message.conversation_id === 'string' &&
    typeof message.sender_id === 'string' &&
    typeof message.sender_display_name === 'string' &&
    typeof message.client_message_id === 'string' &&
    typeof message.content === 'string' &&
    typeof message.created_at === 'string'
  )
}

function mergeMessages(
  current: ChatMessage[],
  incoming: ChatMessage[],
): ChatMessage[] {
  const byId = new Map(current.map((message) => [message.id, message]))
  for (const message of incoming) byId.set(message.id, message)
  return [...byId.values()].sort(
    (left, right) =>
      new Date(left.created_at).getTime() - new Date(right.created_at).getTime(),
  )
}

export interface ChatSocket {
  messages: ChatMessage[]
  status: ConnectionStatus
  error: string | null
  appendMessages: (messages: ChatMessage[]) => void
  setError: (message: string | null) => void
  sendMessage: (content: string) => boolean
}

export function useChatSocket(
  conversationId: string,
  participantId: string,
): ChatSocket {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [status, setStatus] = useState<ConnectionStatus>('connecting')
  const [error, setError] = useState<string | null>(null)
  const socketRef = useRef<WebSocket | null>(null)
  const pendingRef = useRef(new Map<string, PendingMessage>())

  const appendMessages = useCallback((incoming: ChatMessage[]) => {
    setMessages((current) => mergeMessages(current, incoming))
  }, [])

  useEffect(() => {
    let stopped = false
    let timer: number | undefined
    let retryDelay = 500
    let hasConnected = false

    let connect: () => void
    const scheduleReconnect = () => {
      if (stopped) return
      setStatus(hasConnected ? 'reconnecting' : 'connecting')
      timer = window.setTimeout(connect, retryDelay)
      retryDelay = Math.min(retryDelay * 2, 10_000)
    }

    connect = () => {
      if (stopped) return
      setStatus(hasConnected ? 'reconnecting' : 'connecting')
      let socket: WebSocket
      try {
        socket = new WebSocket(
          conversationSocketUrl(conversationId, participantId),
        )
      } catch {
        setError('Could not connect to the messaging server. Retrying…')
        scheduleReconnect()
        return
      }
      socketRef.current = socket

      socket.onopen = () => {
        hasConnected = true
        retryDelay = 500
        setStatus('connected')
        setError(null)
        for (const message of pendingRef.current.values()) {
          try {
            socket.send(JSON.stringify({ type: 'send_message', ...message }))
          } catch {
            setError('Message is queued until the connection returns.')
            socket.close()
            break
          }
        }
      }

      socket.onmessage = (event: MessageEvent<string>) => {
        try {
          const payload = JSON.parse(event.data) as unknown
          if (typeof payload !== 'object' || payload === null) {
            setError('Received an invalid server response.')
            return
          }
          const eventData = payload as Record<string, unknown>
          if (
            (eventData.type === 'new_message' ||
              eventData.type === 'message_ack') &&
            isMessage(eventData.message)
          ) {
            if (
              eventData.type === 'message_ack' &&
              typeof eventData.client_message_id === 'string'
            ) {
              pendingRef.current.delete(eventData.client_message_id)
            }
            appendMessages([eventData.message])
          } else if (
            eventData.type === 'error' &&
            typeof eventData.detail === 'string'
          ) {
            const detail = eventData.detail
            setError((current) => current ?? detail)
          }
        } catch {
          setError('Received an invalid server response.')
        }
      }

      socket.onerror = () => {
        if (!stopped) setStatus(hasConnected ? 'reconnecting' : 'connecting')
      }

      socket.onclose = (event: CloseEvent) => {
        if (socketRef.current === socket) socketRef.current = null
        if (stopped) return
        if (event.code === 1008) {
          setStatus('disconnected')
          setError(event.reason || 'Conversation access was revoked.')
          return
        }
        setError('Connection lost. Reconnecting…')
        scheduleReconnect()
      }
    }

    connect()
    return () => {
      stopped = true
      if (timer !== undefined) window.clearTimeout(timer)
      const socket = socketRef.current
      socketRef.current = null
      if (socket) {
        socket.onclose = null
        socket.close(1000, 'client_navigation')
      }
    }
  }, [appendMessages, conversationId, participantId])

  const sendMessage = useCallback((content: string): boolean => {
    const socket = socketRef.current
    if (
      !content.trim() ||
      !socket ||
      socket.readyState !== WebSocket.OPEN
    ) {
      return false
    }
    const pending: PendingMessage = {
      client_message_id: crypto.randomUUID(),
      content: content.trim(),
    }
    pendingRef.current.set(pending.client_message_id, pending)
    try {
      socket.send(JSON.stringify({ type: 'send_message', ...pending }))
      return true
    } catch {
      pendingRef.current.delete(pending.client_message_id)
      setError('Message could not be sent. Please try again.')
      return false
    }
  }, [])

  return { messages, status, error, appendMessages, setError, sendMessage }
}
