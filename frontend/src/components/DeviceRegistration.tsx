import { useState, useCallback } from 'react'
import {
  createDeviceToken,
  registerDevice,
} from '../api'
import { initializeCryptoClient, connectCryptoClient } from '../crypto/client'
import type { Participant } from '../types'

interface DeviceRegistrationProps {
  participant: Participant
  onComplete: (deviceId: number, deviceToken: string, expiresInSeconds: number) => void
  onBack: () => void
}

export function DeviceRegistration({ participant, onComplete, onBack }: DeviceRegistrationProps) {
  const [step, setStep] = useState<'token' | 'register' | 'connect' | 'done'>('token')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [deviceToken, setDeviceToken] = useState<string>('')
  const [deviceId] = useState<number>(1)
  const [registrationId, setRegistrationId] = useState<number>(0)

// Map backend auth error codes/detail into user-facing messages. Never echo raw
// secrets or token material back to the UI.
function friendlyAuthError(reason: unknown): string {
  const message = reason instanceof Error ? reason.message : String(reason)
  const lower = message.toLowerCase()

  if (lower.includes('enrollment credential') || lower.includes('enrollment_token')) {
    return 'Missing or invalid enrollment credential. Please create your identity again.'
  }
  if (lower.includes('participant not found') || lower.includes('participant_not_found')) {
    return 'Unknown participant. Please create your identity again.'
  }
  if (lower.includes('token expired') || lower.includes('token_expired')) {
    return 'Your device session has expired. Please re-enroll your device.'
  }
  if (lower.includes('token revoked') || lower.includes('token_revoked')) {
    return 'Your device session was revoked. Please re-enroll your device.'
  }
  if (lower.includes('device token invalid') || lower.includes('device_token_invalid')) {
    return 'Invalid device token. Please re-enroll your device.'
  }
  if (lower.includes('does not belong to this device') || lower.includes('device_id_mismatch')) {
    return 'Device ID mismatch. Please restart device registration.'
  }
  if (lower.includes('failed to fetch') || lower.includes('network') || lower.includes('connection')) {
    return 'Could not reach the server. Please check your connection and try again.'
  }
  return 'Registration failed. Please try again.'
}

  // Generate registration ID (1-16383)
  const generateRegistrationId = useCallback(() => {
    const bytes = new Uint8Array(2)
    crypto.getRandomValues(bytes)
    const regId = (((bytes[0] << 8) | bytes[1]) % 16383) + 1
    setRegistrationId(regId)
    return regId
  }, [])

  const handleNext = async () => {
    setError(null)
    setLoading(true)

    try {
      if (step === 'token') {
        // Step 1: Create device token. First-time enrollment and recovery both
        // require the one-time participant enrollment credential delivered when
        // the participant was created. Never synthesize or hardcode a credential.
        if (typeof participant.enrollment_token !== 'string' || !participant.enrollment_token) {
          throw new Error('Missing enrollment credential: your identity was created without an enrollment token. Please create your identity again.')
        }
        const tokenResponse = await createDeviceToken(participant.id, deviceId, {
          enrollment_token: participant.enrollment_token,
        })
        setDeviceToken(tokenResponse.device_token)
        setStep('register')
      } else if (step === 'register') {
        // Step 2: Register device
        generateRegistrationId()
        try {
          await registerDevice(participant.id, {
            device_id: deviceId,
            device_type: 'web',
          }, deviceToken)
        } catch (err) {
          // If device already exists (409), that's OK - just continue to next step
          const errorMessage = err instanceof Error ? err.message : String(err)
          if (!errorMessage.includes('409') && !errorMessage.includes('already registered') && !errorMessage.includes('DEVICE_ID_CONFLICT')) {
            throw err
          }
          console.log('Device already exists, continuing to next step')
        }
        // Always advance to next step, whether registration succeeded or device already existed
        setStep('connect')
      } else if (step === 'connect') {
        // Step 3: Initialize and connect crypto client
        // The SDK will automatically:
        // - Generate identity keys (X25519 + Ed25519) if not present
        // - Provision identity key via relay (provisionIdentityKey)
        // - Generate and upload prekeys (signed prekey, one-time prekeys, KEM prekeys)
        // - Establish relay connection
        await initializeCryptoClient({
          userId: participant.id,
          deviceId,
          deviceToken,
          onMessageDecrypted: () => {},
          onSendOutcome: () => {},
          onIdentityChanged: () => {},
          onKeyTransparencyFailure: () => {},
          onDeliveryError: () => {},
        })
        await connectCryptoClient()
        // Call completion callback before setting step to 'done' to ensure it runs before potential unmount
        onComplete(deviceId, deviceToken, 15 * 60)
        setStep('done')
      }
    } catch (err) {
      setError(friendlyAuthError(err))
    } finally {
      setLoading(false)
    }
  }

  if (step === 'done') {
    // Completion callback is handled by useEffect to avoid calling during render
    return null
  }

  const steps = [
    { id: 'token', label: 'Device Token', description: 'Create authentication token' },
    { id: 'register', label: 'Register Device', description: 'Register device with server' },
    { id: 'connect', label: 'Connect', description: 'Generate identity, upload prekeys, and establish secure connection' },
  ]

  return (
    <div className="device-registration">
      <header className="registration-header">
        <button className="text-button back-button" onClick={onBack} type="button">
          ← Back
        </button>
        <h1>Device Registration</h1>
      </header>

      <div className="registration-steps">
        {steps.map((s, i) => (
          <div key={s.id} className={`step ${step === s.id ? 'active' : i < steps.findIndex(st => st.id === step) ? 'completed' : ''}`}>
            <div className="step-number">{i + 1}</div>
            <div className="step-info">
              <div className="step-label">{s.label}</div>
              <div className="step-description">{s.description}</div>
            </div>
          </div>
        ))}
      </div>

      {error && <p className="form-error" role="alert">{error}</p>}

      <div className="registration-content">
        {step === 'token' && (
          <div>
            <p>Creating a secure device token for authentication...</p>
            <p className="hint">This token will be used to authenticate your device for 15 minutes.</p>
          </div>
        )}
        {step === 'register' && (
          <div>
            <p>Registering device <strong>#{deviceId}</strong> as a <strong>web</strong> device...</p>
            <p className="hint">Device ID must be between 1-5. Maximum 5 devices per account.</p>
            <p>Registration ID: <strong>{registrationId}</strong></p>
          </div>
        )}
        {step === 'connect' && (
          <div>
            <p>Generating your cryptographic identity (X25519 + Ed25519)...</p>
            <p>Uploading prekeys (signed prekey, one-time EC prekeys, KEM prekeys)...</p>
            <p>Establishing secure connection to relay...</p>
            <p className="hint">The Signal Protocol SDK handles all cryptographic operations automatically.</p>
          </div>
        )}
      </div>

      <div className="registration-actions">
        <button
          className="button button--primary"
          onClick={handleNext}
          disabled={loading}
          type="button"
        >
          {loading ? 'Processing…' : 'Continue'}
        </button>
      </div>
    </div>
  )
}