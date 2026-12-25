import { useEffect, useRef, useState } from 'react'

interface VerificationDialogProps {
  isOpen: boolean
  onClose: () => void
  onVerify: () => Promise<void>
  onConfirm: () => Promise<void>
  verificationStatus: 'unverified' | 'pending' | 'verified'
  safetyNumber: string | null
  error: string | null
  loading: boolean
}

export function VerificationDialog({
  isOpen,
  onClose,
  onVerify,
  onConfirm,
  verificationStatus,
  safetyNumber,
  error,
  loading,
}: VerificationDialogProps) {
  const [copied, setCopied] = useState(false)
  const closeButtonRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!isOpen) return
    const previousFocus = document.activeElement as HTMLElement | null
    closeButtonRef.current?.focus()
    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', handleEscape)
    return () => {
      document.removeEventListener('keydown', handleEscape)
      previousFocus?.focus()
    }
  }, [isOpen, onClose])

  if (!isOpen) return null

  const handleCopy = () => {
    if (safetyNumber) {
      navigator.clipboard.writeText(safetyNumber)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    }
  }

  const handleKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === 'Escape') onClose()
  }

  return (
    <div className="modal-overlay" onClick={onClose} onKeyDown={handleKeyDown}>
      <div className="modal verification-modal" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-labelledby="verification-title">
        <header className="modal-header">
          <h2 id="verification-title">Verify Identity</h2>
          <button ref={closeButtonRef} className="modal-close" onClick={onClose} type="button" aria-label="Close">
            ×
          </button>
        </header>

        <div className="modal-content">
          <div className="verification-status-banner">
            <span className={`status-badge ${verificationStatus}`}>
              {verificationStatus === 'verified' ? '✓ Verified' : verificationStatus === 'pending' ? '⏳ Pending' : '⚠️ Unverified'}
            </span>
          </div>

          <p className="verification-intro">
            To ensure your conversation is truly private, compare the safety number below with your contact.
            You can do this by meeting in person, or by sharing it through a trusted channel (e.g., a voice call).
            <strong>The numbers must match exactly.</strong>
          </p>

          {safetyNumber && (
            <div className="safety-number-container">
              <div className="safety-number-label">Safety Number</div>
              <div className="safety-number-display">
                <code>{formatSafetyNumber(safetyNumber)}</code>
              </div>
              <button
                className="button button--secondary copy-button"
                onClick={handleCopy}
                disabled={loading}
                type="button"
              >
                {copied ? '✓ Copied!' : '📋 Copy'}
              </button>
            </div>
          )}

          <div className="verification-instructions">
            <h3>How to verify:</h3>
            <ol>
              <li>Open this screen on both devices</li>
              <li>Compare each 5-digit group carefully</li>
              <li>If all 12 groups match, tap "Confirm Verification"</li>
              <li>If any group differs, <strong>do not communicate sensitive information</strong></li>
            </ol>
          </div>

          {error && <p className="form-error" role="alert">{error}</p>}

          <div className="verification-actions">
            {verificationStatus !== 'verified' && (
              <button
                className="button button--primary"
                onClick={onVerify}
                disabled={loading}
                type="button"
              >
                {loading ? 'Generating…' : 'Generate Safety Number'}
              </button>
            )}
            {verificationStatus === 'pending' && (
              <button
                className="button button--primary"
                onClick={onConfirm}
                disabled={loading}
                type="button"
              >
                {loading ? 'Confirming…' : 'Confirm Verification'}
              </button>
            )}
            {verificationStatus === 'verified' && (
              <button
                className="button button--ghost"
                onClick={onClose}
                type="button"
              >
                Done
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

function formatSafetyNumber(safetyNumber: string): string {
  // Format as 12 groups of 5 digits separated by spaces
  const digits = safetyNumber.replace(/\s/g, '')
  const groups = []
  for (let i = 0; i < digits.length; i += 5) {
    groups.push(digits.slice(i, i + 5))
  }
  return groups.join(' ')
}