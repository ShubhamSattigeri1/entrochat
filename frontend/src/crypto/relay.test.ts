import { describe, expect, it } from 'vitest'
import { mapBackendEnvelope, mapBackendPreKeyBundle } from './relay'

describe('relay wire adapters', () => {
  it('maps a complete backend prekey bundle to the SDK contract', () => {
    const bundle = mapBackendPreKeyBundle({
      registration_id: 42,
      device_id: 1,
      identity: { version: 1, x25519_public_key: 'dh-key', ed25519_public_key: 'sig-key' },
      ec_signed_pre_key: { key_id: 7, public_key: 'signed', signature: 'signed-sig' },
      one_time_pre_keys: [{ key_id: 8, public_key: 'one-time' }],
      kem_one_time_pre_key: { key_id: 9, public_key: 'kem', signature: 'kem-sig' },
      kem_last_resort_pre_key: { key_id: 10, public_key: 'resort', signature: 'resort-sig' },
    })
    expect(bundle.registrationId).toBe(42)
    expect(bundle.identity).toMatchObject({ x25519PublicKey: 'dh-key', ed25519PublicKey: 'sig-key' })
    expect(bundle.ecSignedPreKey).toMatchObject({ keyId: 7, publicKey: 'signed' })
    expect(bundle.ecOneTimePreKey).toMatchObject({ keyId: 8, publicKey: 'one-time' })
    expect(bundle.kemOneTimePreKey).toMatchObject({ keyId: 9, publicKey: 'kem' })
    expect(bundle.kemLastResortPreKey).toMatchObject({ keyId: 10, publicKey: 'resort' })
  })

  it('rejects an incomplete bundle instead of weakening session setup', () => {
    expect(() => mapBackendPreKeyBundle({
      registration_id: 42,
      device_id: 1,
      identity: { x25519_public_key: '', ed25519_public_key: '' },
    })).toThrow('complete identity')
  })

  it('maps ciphertext metadata and numeric content hints without plaintext fields', () => {
    const envelope = mapBackendEnvelope({
      id: 'envelope-id',
      conversation_id: 'conversation-id',
      target_user_id: 'bob',
      target_device_id: 1,
      sender_user_id: 'alice',
      sender_device_id: 1,
      ciphertext: 'Y2lwaGVy',
      message_type: 'ciphertext',
      delivery_class: 'user-visible',
      timestamp: 123,
      server_timestamp: 456,
      client_message_id: 'client-id',
      content_hint: 1,
    })
    expect(envelope).toMatchObject({
      id: 'envelope-id',
      targetUserId: 'bob',
      senderUserId: 'alice',
      ciphertext: 'Y2lwaGVy',
      serverTimestamp: 456,
      clientMessageId: 'client-id',
      contentHint: 1,
    })
    expect(envelope).not.toHaveProperty('plaintext')
  })
})
