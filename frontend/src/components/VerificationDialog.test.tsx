import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { VerificationDialog } from './VerificationDialog'

const props = {
  isOpen: true,
  onClose: vi.fn(),
  onVerify: vi.fn(),
  onConfirm: vi.fn(),
  verificationStatus: 'unverified' as const,
  safetyNumber: null,
  error: null,
  loading: false,
}

describe('VerificationDialog', () => {
  it('focuses the dialog and closes on Escape', () => {
    const onClose = vi.fn()
    render(<VerificationDialog {...props} onClose={onClose} />)
    expect(screen.getByRole('button', { name: 'Close' })).toHaveFocus()
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(onClose).toHaveBeenCalledOnce()
  })
})
