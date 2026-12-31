import { useState, type FormEvent } from 'react'
import { createApi, errorMessage } from './api'
import { Mark } from './Mark'
import { ThemeSwitch } from './ThemeSwitch'

type Props = { expired: boolean; onSignIn: (token: string) => void }

export function SignIn({ expired, onSignIn }: Props) {
  const [token, setToken] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [shown, setShown] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await createApi(token.trim())('GET', '/keys') // any admin request checks the token
      onSignIn(token.trim())
    } catch (failure) {
      setError(errorMessage(failure))
      setBusy(false)
    }
  }

  const message =
    error ?? (expired ? 'The gateway stopped accepting your token. Sign in again.' : null)

  return (
    <main className="sign-in">
      <div className="cover">
        <Mark />
      </div>
      <ThemeSwitch />
      <div className="entry">
        <h1>Sign in to llmux</h1>
        <form onSubmit={submit}>
          <label htmlFor="token">Admin token</label>
          <div className="field">
            <input
              id="token"
              type={shown ? 'text' : 'password'}
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              autoFocus
              required
              aria-describedby="token-help"
              value={token}
              onChange={(event) => setToken(event.target.value)}
            />
            <button type="button" aria-pressed={shown} onClick={() => setShown(!shown)}>
              {shown ? 'Hide' : 'Show'}
            </button>
          </div>
          {message && <p role="alert">{message}</p>}
          <button type="submit" className="primary" disabled={busy}>
            {busy ? 'Checking' : 'Sign in'}
          </button>
        </form>
        <p id="token-help" className="muted">
          It is the value of <code>LLMUX_ADMIN_TOKEN</code> on the gateway. This page never saves it,
          so you sign in again after a reload.
        </p>
      </div>
    </main>
  )
}
