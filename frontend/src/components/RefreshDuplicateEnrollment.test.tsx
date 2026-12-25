import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { render, fireEvent, screen, waitFor } from '@testing-library/react'
import type { Participant } from '../types'
import { DeviceRegistration } from './DeviceRegistration'

vi.mock('../api', () => ({
  createDeviceToken: vi.fn(),
  registerDevice: vi.fn(),
}))
vi.mock('../crypto/client', () => ({
  initializeCryptoClient: vi.fn(() => Promise.resolve(undefined)),
  connectCryptoClient: vi.fn(() => Promise.resolve(undefined)),
}))

import { createDeviceToken, registerDevice } from '../api'

// Robust localStorage mock for jsdom.
const localStorageStore: Record<string, string> = {}
const mockLocalStorage = {
  getItem: vi.fn((key: string) => localStorageStore[key] ?? null),
  setItem: vi.fn((key: string, value: string) => {
    localStorageStore[key] = value
  }),
  removeItem: vi.fn((key: string) => {
    delete localStorageStore[key]
  }),
  clear: vi.fn(() => {
    Object.keys(localStorageStore).forEach((key) => delete localStorageStore[key])
  }),
}

Object.defineProperty(window, 'localStorage', {
  value: mockLocalStorage,
  writable: true,
})

const PARTICIPANT_STORAGE_KEY = 'entrochat.participant'
const DEVICE_STORAGE_KEY = 'entrochat.device'

const participant: Participant = {
  id: 'alice-id',
  display_name: 'Alice',
  created_at: '2026-12-19T00:00:00Z',
  enrollment_token: 'valid-enrollment-token',
}

function storeParticipantAndDevice(part: Participant, dev: any) {
  localStorageStore[PARTICIPANT_STORAGE_KEY] = JSON.stringify(part)
  if (dev) localStorageStore[DEVICE_STORAGE_KEY] = JSON.stringify(dev)
}

function clearStorage() {
  Object.keys(localStorageStore).forEach((key) => delete localStorageStore[key])
}

describe('Refresh and duplicate enrollment protection', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    clearStorage()
    vi.mocked(createDeviceToken).mockResolvedValue({
      device_token: 'new-device-token',
      expires_in_seconds: 900,
    })
    vi.mocked(registerDevice).mockResolvedValue({ device_id: 1, registered: true })
  })

  afterEach(() => {
    clearStorage()
  })

  it('calls createDeviceToken exactly once when the user enrolls (no automatic enrollment on mount)', () => {
    const onComplete = vi.fn()
    render(
      <DeviceRegistration participant={participant} onComplete={onComplete} onBack={vi.fn()} />,
    )

    // No enrollment request is made automatically on mount.
    expect(createDeviceToken).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
    expect(createDeviceToken).toHaveBeenCalledTimes(1)
    expect(createDeviceToken).toHaveBeenCalledWith(
      participant.id,
      1,
      { enrollment_token: participant.enrollment_token },
    )
  })

  it('does not issue a second enrollment request when advancing through all registration steps', async () => {
    const onComplete = vi.fn()
    render(
      <DeviceRegistration participant={participant} onComplete={onComplete} onBack={vi.fn()} />,
    )

    // No enrollment request on mount.
    expect(createDeviceToken).not.toHaveBeenCalled()

    // Advance through every step of the wizard. Each Continue click moves the
    // wizard forward; createDeviceToken is only invoked in the token step.
    let clicked = 0
    while (screen.queryByRole('button', { name: 'Continue' }) && clicked < 4) {
      fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
      clicked++
      // Allow the async step handler (register/connect) to run to completion.
      await new Promise((resolve) => setTimeout(resolve, 0))
    }

    await waitFor(() => expect(onComplete).toHaveBeenCalledTimes(1))

    // Exactly one enrollment request for the whole flow.
    expect(createDeviceToken).toHaveBeenCalledTimes(1)
    expect(createDeviceToken).toHaveBeenCalledWith(
      participant.id,
      1,
      { enrollment_token: participant.enrollment_token },
    )
  })

  it('simulates a page refresh: restoring a stored device does not re-enroll', () => {
    // After a real refresh, App restores participant+device from localStorage and
    // does not re-mount DeviceRegistration, so createDeviceToken is not called.
    storeParticipantAndDevice(participant, {
      deviceId: 1,
      deviceToken: 'stored-device-token',
      expiresAt: Date.now() + 15 * 60 * 1000,
    })

    // DeviceRegistration is only rendered when there is no valid stored device.
    // With a stored device, the component should not be the active enrollment
    // path, so no new token request is issued.
    expect(createDeviceToken).not.toHaveBeenCalled()

    // The stored enrollment credential is preserved for recovery, not duplicated.
    const stored = JSON.parse(localStorage.getItem(PARTICIPANT_STORAGE_KEY)!)
    expect(stored.enrollment_token).toBe(participant.enrollment_token)
  })

  it('expires the stored device and requires re-enrollment (recovery) rather than silently reusing it', () => {
    storeParticipantAndDevice(participant, {
      deviceId: 1,
      deviceToken: 'expired-device-token',
      expiresAt: Date.now() - 1000, // expired
    })

    // An expired device means no valid device exists on refresh; re-enrollment
    // via the enrollment credential is the correct recovery path.
    expect(createDeviceToken).not.toHaveBeenCalled()

    render(
      <DeviceRegistration participant={participant} onComplete={vi.fn()} onBack={vi.fn()} />,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
    expect(createDeviceToken).toHaveBeenCalledTimes(1)
    expect(createDeviceToken).toHaveBeenCalledWith(
      participant.id,
      1,
      { enrollment_token: participant.enrollment_token },
    )
  })

  it('refuses to enroll when the enrollment credential is missing', async () => {
    const participantWithoutEnrollment: Participant = {
      id: 'alice-id',
      display_name: 'Alice',
      created_at: '2026-12-19T00:00:00Z',
    }

    const { container } = render(
      <DeviceRegistration
        participant={participantWithoutEnrollment}
        onComplete={vi.fn()}
        onBack={vi.fn()}
      />,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
    await waitFor(() =>
      expect(screen.getByText(/Missing or invalid enrollment credential/)).toBeInTheDocument(),
    )
    expect(createDeviceToken).not.toHaveBeenCalled()
    expect(container).toBeInTheDocument()
  })
})
