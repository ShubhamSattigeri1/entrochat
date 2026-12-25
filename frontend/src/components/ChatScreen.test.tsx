import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getConversationHistory } from '../api'
import { useCryptoSocket } from '../hooks/useCryptoSocket'
import type { ChatMessage, Conversation, Participant, DeviceInfo } from '../types'
import { ChatScreen } from './ChatScreen'

vi.mock('../api', () => ({
  getConversationHistory: vi.fn(),
  leaveConversation: vi.fn(),
}))

vi.mock('../hooks/useCryptoSocket', () => ({
  useCryptoSocket: vi.fn(),
}))

const participant: Participant = {
  id: 'alice-id',
  display_name: 'Alice',
  created_at: '2026-11-29T00:00:00Z',
}

const device: DeviceInfo = {
  deviceId: 1,
  deviceToken: 'test-token',
}

const conversation: Conversation = {
  id: 'room-id',
  created_at: '2026-11-29T00:00:00Z',
  participants: [
    { id: 'alice-id', display_name: 'Alice' },
    { id: 'bob-id', display_name: 'Bob' },
  ],
}

const messages: ChatMessage[] = [
  {
    id: 'message-bob',
    conversation_id: 'room-id',
    sender_id: 'bob-id',
    sender_display_name: 'Bob',
    client_message_id: 'client-bob',
    content: 'Hello, Alice.',
    created_at: '2026-11-29T00:01:00Z',
  },
  {
    id: 'message-alice',
    conversation_id: 'room-id',
    sender_id: 'alice-id',
    sender_display_name: 'Alice',
    client_message_id: 'client-alice',
    content: 'Hi, Bob.',
    created_at: '2026-11-29T00:02:00Z',
  },
]

const socketState = {
  messages,
  status: 'connected' as const,
  error: null as string | null,
  isE2EE: true,
  verificationStatus: 'unverified' as const,
  safetyNumber: null,
  verificationLoading: false,
  appendMessages: vi.fn(),
  setError: vi.fn(),
  sendMessage: vi.fn(() => true),
  verifyIdentity: vi.fn(),
  confirmVerification: vi.fn(),
  establishSession: vi.fn(),
}

describe('ChatScreen', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(getConversationHistory).mockResolvedValue([])
    vi.mocked(useCryptoSocket).mockReturnValue(socketState)
  })

  it('renders sender and receiver messages with connection status', () => {
    render(
      <ChatScreen
        conversation={conversation}
        onLeft={vi.fn()}
        participant={participant}
        device={device}
      />,
    )

    expect(screen.getByText('Connected')).toBeInTheDocument()
    expect(screen.getByText('Hello, Alice.')).toBeInTheDocument()
    expect(screen.getByText('Hi, Bob.')).toBeInTheDocument()
    expect(screen.getAllByText('Bob')).toHaveLength(2)
  })

  it('submits a message through the WebSocket sender', async () => {
    render(
      <ChatScreen
        conversation={conversation}
        onLeft={vi.fn()}
        participant={participant}
        device={device}
      />,
    )
    const input = screen.getByRole('textbox', { name: 'Write a message' })
    fireEvent.change(input, { target: { value: '  A new note  ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

    expect(socketState.sendMessage).toHaveBeenCalledWith('  A new note  ')
    await waitFor(() => expect(input).toHaveValue(''))
  })

  it('surfaces connection errors accessibly', () => {
    vi.mocked(useCryptoSocket).mockReturnValue({
      ...socketState,
      status: 'reconnecting',
      error: 'Connection lost. Reconnecting…',
      establishSession: vi.fn(),
    })
    render(
      <ChatScreen
        conversation={conversation}
        onLeft={vi.fn()}
        participant={participant}
        device={device}
      />,
    )

    expect(screen.getByText('Reconnecting')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Connection lost. Reconnecting…',
    )
  })
})
