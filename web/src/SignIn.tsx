import { useState, type FormEvent } from 'react'
import { createApi, errorMessage } from './api'

export function SignIn({ onSignIn }: { onSignIn: (token: string) => void }) {
  const [token, setToken] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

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

  return (
    <main className="sign-in">
      <h1>llmux admin</h1>
      <form onSubmit={submit}>
        <label htmlFor="token">Admin token</label>
        <input
          id="token"
          type="password"
          autoComplete="off"
          required
          value={token}
          onChange={(event) => setToken(event.target.value)}
        />
        <button type="submit" className="primary" disabled={busy}>
          Sign in
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
      <p className="hint">
        This is the gateway's <code>LLMUX_ADMIN_TOKEN</code>. It is not stored, so reloading the page
        signs you out.
      </p>
    </main>
  )
}
