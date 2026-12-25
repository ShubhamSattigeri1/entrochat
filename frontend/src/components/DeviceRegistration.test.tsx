import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi, beforeEach } from 'vitest'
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

const participant: Participant = {
  id: 'alice-id',
  display_name: 'Alice',
  created_at: '2026-12-19T00:00:00Z',
  enrollment_token: 'valid-enrollment-token',
}

const participantWithoutEnrollment: Participant = {
  id: 'alice-id',
  display_name: 'Alice',
  created_at: '2026-12-19T00:00:00Z',
}

function renderRegistration(part: Participant = participant) {
  const onComplete = vi.fn()
  const onBack = vi.fn()
  render(
    <DeviceRegistration participant={part} onComplete={onComplete} onBack={onBack} />,
  )
  return { onComplete, onBack }
}

async function clickContinue() {
  fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
}

describe('DeviceRegistration error handling', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    vi.mocked(createDeviceToken).mockResolvedValue({
      device_token: 'new-device-token',
      expires_in_seconds: 900,
    })
    vi.mocked(registerDevice).mockResolvedValue({ device_id: 1, registered: true })
  })

  it('shows a friendly message when enrollment credential is missing', async () => {
    vi.mocked(createDeviceToken).mockRejectedValue(
      Object.assign(new Error('A valid participant enrollment credential is required'), {
        status: 401,
      }),
    )
    renderRegistration(participantWithoutEnrollment)
    clickContinue()
    await waitFor(() =>
      expect(screen.getByText(/Missing or invalid enrollment credential/)).toBeInTheDocument(),
    )
  })

  it('shows a friendly message when enrollment credential is invalid', async () => {
    vi.mocked(createDeviceToken).mockRejectedValue(
      Object.assign(new Error('A valid participant enrollment credential is required'), {
        status: 401,
      }),
    )
    renderRegistration(participant)
    clickContinue()
    await waitFor(() =>
      expect(screen.getByText(/Missing or invalid enrollment credential/)).toBeInTheDocument(),
    )
  })

  it('shows a friendly message for an unknown participant', async () => {
    vi.mocked(createDeviceToken).mockRejectedValue(
      Object.assign(new Error('Participant not found'), { status: 404 }),
    )
    renderRegistration(participant)
    clickContinue()
    await waitFor(() =>
      expect(screen.getByText(/Unknown participant/)).toBeInTheDocument(),
    )
  })

  it('shows a friendly message for an expired device token', async () => {
    vi.mocked(createDeviceToken).mockRejectedValue(
      Object.assign(new Error('Token expired'), { status: 401 }),
    )
    renderRegistration(participant)
    clickContinue()
    await waitFor(() =>
      expect(screen.getByText(/device session has expired/)).toBeInTheDocument(),
    )
  })

  it('shows a friendly message for a revoked device token', async () => {
    vi.mocked(createDeviceToken).mockRejectedValue(
      Object.assign(new Error('Token revoked'), { status: 401 }),
    )
    renderRegistration(participant)
    clickContinue()
    await waitFor(() =>
      expect(screen.getByText(/device session was revoked/)).toBeInTheDocument(),
    )
  })

  it('shows a friendly message for a device ID mismatch', async () => {
    vi.mocked(createDeviceToken).mockRejectedValue(
      Object.assign(
        new Error('Device token does not belong to this device'),
        { status: 401 },
      ),
    )
    renderRegistration(participant)
    clickContinue()
    await waitFor(() =>
      expect(screen.getByText(/Device ID mismatch/)).toBeInTheDocument(),
    )
  })

  it('shows a friendly message for a backend/network failure', async () => {
    vi.mocked(createDeviceToken).mockRejectedValue(
      Object.assign(new Error('Failed to fetch'), { status: 0 }),
    )
    renderRegistration(participant)
    clickContinue()
    await waitFor(() =>
      expect(screen.getByText(/Could not reach the server/)).toBeInTheDocument(),
    )
  })

  it('advances through registration on success', async () => {
    renderRegistration(participant)
    clickContinue()
    await waitFor(() =>
      expect(screen.getByText(/Registering device/)).toBeInTheDocument(),
    )
    clickContinue()
    await waitFor(() =>
      expect(screen.getByText(/Generating your cryptographic identity/)).toBeInTheDocument(),
    )
    clickContinue()
    await waitFor(() => expect(screen.queryByText(/Continue/)).not.toBeInTheDocument())
    expect(vi.mocked(createDeviceToken)).toHaveBeenCalledWith(
      'alice-id',
      1,
      { enrollment_token: 'valid-enrollment-token' },
    )
  })
})
