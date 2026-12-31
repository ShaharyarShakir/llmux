import { useState, type FormEvent } from 'react'
import { errorMessage, useLoad, type Api, type KeyInfo } from './api'
import { Copy } from './Copy'

const day = (seconds: number) =>
  new Date(seconds * 1000).toLocaleDateString(undefined, { dateStyle: 'medium' })

const BASE_URL = `${location.origin}/v1`

export type Created = { id: number; name: string; key: string }

type Props = {
  api: Api
  /** The key to show once. It lives in App, so that changing pages does not lose it. */
  created: Created | null
  setCreated: (created: Created | null) => void
}

export function Keys({ api, created, setCreated }: Props) {
  const { data: keys, error: loadError, reload } = useLoad<KeyInfo[]>(api, '/keys')
  const [name, setName] = useState('')
  const [revoking, setRevoking] = useState<number | null>(null)
  const [kept, setKept] = useState<number | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const inUse = keys?.filter((key) => key.revoked_at === null) ?? []
  const revoked = keys?.filter((key) => key.revoked_at !== null) ?? []

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      await action()
      reload()
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  function create(event: FormEvent) {
    event.preventDefault()
    void run(async () => {
      setCreated(await api<Created>('POST', '/keys', { name }))
      setName('')
    })
  }

  function revoke({ id, name }: KeyInfo) {
    void run(async () => {
      await api('DELETE', `/keys/${id}`)
      setRevoking(null)
      if (created?.id === id) setCreated(null)
      setNotice(`Revoked ${name}. Apps using that key can no longer connect.`)
    })
  }

  function keep(id: number) {
    setRevoking(null)
    setKept(id) // puts the focus back where it was
  }

  return (
    <div className="page columns">
      <section>
        <h1>Keys</h1>
        <p className="muted">Give each app its own key, so you can cut one off and leave the rest.</p>

        <form onSubmit={create}>
          <label htmlFor="name">Which app is the new key for?</label>
          <div className="field">
            <input
              id="name"
              required
              maxLength={100}
              autoComplete="off"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
            <button type="submit" className="primary" disabled={busy}>
              Create key
            </button>
          </div>
        </form>

        {(error ?? loadError) && <p role="alert">{error ?? loadError}</p>}

        {created && (
          <div className="secret" role="status">
            <p>
              <strong>Copy the key for {created.name} now.</strong> The gateway keeps only a hash, so
              nobody can show it to you again.
            </p>
            <code>{created.key}</code>
            <div className="actions">
              <Copy key={created.key} text={created.key} what="the new key" autoFocus />
              <Copy
                text={`OPENAI_BASE_URL=${BASE_URL}\nOPENAI_API_KEY=${created.key}\n`}
                label="Copy as .env"
              />
              <button type="button" onClick={() => setCreated(null)}>
                I have saved it
              </button>
            </div>
          </div>
        )}

        {notice && (
          <p role="status" className="notice">
            {notice}
          </p>
        )}

        {keys && inUse.length === 0 && !created && (
          <p className="empty">No app can call the gateway yet. Create its first key above.</p>
        )}
        {inUse.length > 0 && <h2>In use</h2>}
        {inUse.length > 0 && (
          <ul className="keys">
            {inUse.map((key) => (
              <li key={key.id}>
                <strong>{key.name}</strong>
                {revoking === key.id ? (
                  <div className="ask" onKeyDown={(e) => e.key === 'Escape' && keep(key.id)}>
                    <p>Revoke it? Apps using this key stop working at once.</p>
                    <button
                      type="button"
                      className="danger"
                      disabled={busy}
                      onClick={() => revoke(key)}
                    >
                      Revoke key
                    </button>
                    <button type="button" autoFocus onClick={() => keep(key.id)}>
                      Keep it
                    </button>
                  </div>
                ) : (
                  <>
                    <span className="muted">
                      Ends in <code>{key.last_four}</code>, created {day(key.created_at)}
                    </span>
                    <button
                      type="button"
                      className="quiet"
                      aria-label={`Revoke ${key.name}`}
                      autoFocus={kept === key.id}
                      onClick={() => setRevoking(key.id)}
                    >
                      Revoke
                    </button>
                  </>
                )}
              </li>
            ))}
          </ul>
        )}

        {revoked.length > 0 && (
          <details>
            <summary>
              {revoked.length} revoked {revoked.length === 1 ? 'key' : 'keys'}
            </summary>
            <ul className="keys">
              {revoked.map((key) => (
                <li key={key.id}>
                  <strong>{key.name}</strong>
                  <span className="muted">
                    Ended in <code>{key.last_four}</code>, revoked {day(key.revoked_at!)}
                  </span>
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>

      <Connect />
    </div>
  )
}

/** The three values every OpenAI client asks for, besides the key. */
function Connect() {
  const values = [
    { label: 'Base URL', value: BASE_URL },
    { label: 'Chat model', value: 'llmux-chat' },
    { label: 'Embedding model', value: 'llmux-embed' },
  ]
  return (
    <aside>
      <h2>Connect an app</h2>
      <p>Any OpenAI client works. Set these and one of your keys.</p>
      <dl>
        {values.map(({ label, value }) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>
              <code>{value}</code>
              <Copy text={value} what={label} />
            </dd>
          </div>
        ))}
      </dl>
    </aside>
  )
}
