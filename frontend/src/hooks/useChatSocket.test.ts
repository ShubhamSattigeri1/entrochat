import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useChatSocket } from './useChatSocket'

class MockWebSocket {
  static readonly OPEN = 1
  static instances: MockWebSocket[] = []

  readyState = 0
  onopen: ((event: Event) => void) | null = null
  onmessage: ((event: MessageEvent<string>) => void) | null = null
  onerror: ((event: Event) => void) | null = null
  onclose: ((event: CloseEvent) => void) | null = null
  sent: string[] = []
  readonly url: string

  constructor(url: string) {
    this.url = url
    MockWebSocket.instances.push(this)
  }

  send(payload: string) {
    this.sent.push(payload)
  }

  close(code = 1000, reason = '') {
    this.readyState = 3
    this.onclose?.(new CloseEvent('close', { code, reason }))
  }

  open() {
    this.readyState = MockWebSocket.OPEN
    this.onopen?.(new Event('open'))
  }
}

describe('useChatSocket', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    MockWebSocket.instances = []
    vi.stubGlobal('WebSocket', MockWebSocket)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('reconnects and resends an unacknowledged submission with the same id', () => {
    const { result, unmount } = renderHook(() =>
      useChatSocket('room-id', 'alice-id'),
    )
    const first = MockWebSocket.instances[0]
    act(() => first.open())
    expect(result.current.status).toBe('connected')

    act(() => {
      expect(result.current.sendMessage(' retry me ')).toBe(true)
    })
    const originalSubmission = JSON.parse(first.sent[0]) as {
      client_message_id: string
      content: string
    }
    expect(originalSubmission.content).toBe('retry me')

    act(() => first.close(1006, 'network loss'))
    expect(result.current.status).toBe('reconnecting')
    act(() => vi.advanceTimersByTime(500))
    expect(MockWebSocket.instances).toHaveLength(2)

    const second = MockWebSocket.instances[1]
    act(() => second.open())
    const retry = JSON.parse(second.sent[0]) as {
      client_message_id: string
      content: string
    }
    expect(retry).toEqual(originalSubmission)
    expect(result.current.status).toBe('connected')
    unmount()
  })

  it('does not reconnect after the server revokes conversation access', () => {
    const { result, unmount } = renderHook(() =>
      useChatSocket('room-id', 'alice-id'),
    )
    act(() => MockWebSocket.instances[0].close(1008, 'not_conversation_member'))
    expect(result.current.status).toBe('disconnected')
    act(() => vi.advanceTimersByTime(20_000))
    expect(MockWebSocket.instances).toHaveLength(1)
    unmount()
  })
})
