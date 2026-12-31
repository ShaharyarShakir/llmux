import { useState, type FormEvent } from 'react'
import { errorMessage, useLoad, type Api, type KeyInfo } from './api'

const date = (seconds: number) => new Date(seconds * 1000).toLocaleString()

export function Keys({ api }: { api: Api }) {
  const { data: keys, error: loadError, reload } = useLoad<KeyInfo[]>(api, '/keys')
  const [name, setName] = useState('')
  const [created, setCreated] = useState<{ name: string; key: string } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError(null)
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
      setCreated(await api<{ name: string; key: string }>('POST', '/keys', { name }))
      setName('')
    })
  }

  function revoke(key: KeyInfo) {
    if (!confirm(`Revoke "${key.name}"? Apps using it stop working at once.`)) return
    void run(() => api('DELETE', `/keys/${key.id}`))
  }

  return (
    <>
      <h1>API keys</h1>
      <form onSubmit={create}>
        <label htmlFor="name">New key name</label>
        <input
          id="name"
          required
          maxLength={100}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <button type="submit" className="primary" disabled={busy}>
          Create key
        </button>
      </form>
      {created && (
        <NewKey
          key={created.key}
          name={created.name}
          secret={created.key}
          onDone={() => setCreated(null)}
        />
      )}
      {(error ?? loadError) && <p role="alert">{error ?? loadError}</p>}
      {keys?.length === 0 && <p>No keys yet. Create one to call the gateway.</p>}
      {keys && keys.length > 0 && (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Key</th>
                <th>Created</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {keys.map((key) => (
                <tr key={key.id}>
                  <td>{key.name}</td>
                  <td>
                    <code>…{key.last_four}</code>
                  </td>
                  <td>{date(key.created_at)}</td>
                  <td>
                    {key.revoked_at ? (
                      `Revoked ${date(key.revoked_at)}`
                    ) : (
                      <button
                        type="button"
                        aria-label={`Revoke ${key.name}`}
                        disabled={busy}
                        onClick={() => revoke(key)}
                      >
                        Revoke
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}

function NewKey(props: { name: string; secret: string; onDone: () => void }) {
  const [copied, setCopied] = useState(false)

  async function copy() {
    await navigator.clipboard.writeText(props.secret)
    setCopied(true)
  }

  return (
    <section className="new-key" aria-label="New key">
      <p>
        Copy the key for <strong>{props.name}</strong> now. It is not shown again.
      </p>
      <code>{props.secret}</code>
      <div className="actions">
        {/* Browsers offer the clipboard only on HTTPS and localhost. */}
        {navigator.clipboard && (
          <button type="button" onClick={copy}>
            {copied ? 'Copied' : 'Copy'}
          </button>
        )}
        <button type="button" onClick={props.onDone}>
          Done
        </button>
      </div>
    </section>
  )
}
