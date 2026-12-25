import { useState, type FormEvent } from 'react'
import { Brand } from './Brand'

interface WelcomeScreenProps {
  loading: boolean
  error: string | null
  onCreateIdentity: (displayName: string) => Promise<void>
}

export function WelcomeScreen({
  loading,
  error,
  onCreateIdentity,
}: WelcomeScreenProps) {
  const [displayName, setDisplayName] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const cleanName = displayName.trim()
    if (!cleanName) return
    await onCreateIdentity(cleanName)
  }

  return (
    <main className="welcome-shell">
      <div className="welcome-glow welcome-glow--one" />
      <div className="welcome-glow welcome-glow--two" />
      <header className="welcome-topbar">
        <Brand />
        <span className="prototype-pill">
          <span /> LOCAL PROTOTYPE
        </span>
      </header>

      <section className="welcome-content">
        <div className="welcome-copy">
          <p className="eyebrow">A quieter kind of conversation</p>
          <h1>Messages, made <span>thoughtful.</span></h1>
          <p className="welcome-description">
            A small research prototype for real-time conversations. Create a
            name, open a room, and invite someone in.
          </p>
          <ul className="welcome-points">
            <li><span>01</span> Conversations stay simple</li>
            <li><span>02</span> Messages persist locally</li>
            <li><span>03</span> No camera data in messaging</li>
          </ul>
        </div>

        <form className="identity-card" onSubmit={handleSubmit}>
          <span className="card-kicker">GET STARTED</span>
          <h2>Choose your name</h2>
          <p className="muted">
            This prototype uses a display name instead of a full account.
          </p>
          <label htmlFor="display-name">Your display name</label>
          <input
            id="display-name"
            autoComplete="nickname"
            maxLength={40}
            placeholder="e.g. Alex"
            value={displayName}
            onChange={(event) => setDisplayName(event.target.value)}
            required
          />
          {error && <p className="form-error" role="alert">{error}</p>}
          <button
            className="button button--primary button--wide"
            disabled={loading || !displayName.trim()}
            type="submit"
          >
            {loading ? 'Creating identity…' : 'Continue'}
            {!loading && <span aria-hidden="true">→</span>}
          </button>
          <p className="security-note">
            One-to-one messages use the <strong>end-to-end encryption research transport.</strong>
            This is not a production-ready secure messenger.
          </p>
        </form>
      </section>
      <footer className="welcome-footer">
        EntroChat <span>·</span> Experimental messaging foundation
      </footer>
    </main>
  )
}
