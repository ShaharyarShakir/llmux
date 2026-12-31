import { useLoad, type Api, type Backend } from './api'

const REFRESH_MS = 10_000

function ago(seconds: number): string {
  const passed = Math.max(0, Math.round(Date.now() / 1000 - seconds))
  if (passed < 60) return `${passed} s ago`
  if (passed < 3600) return `${Math.floor(passed / 60)} min ago`
  return new Date(seconds * 1000).toLocaleString()
}

export function Backends({ api }: { api: Api }) {
  const { data: backends, error } = useLoad<Backend[]>(api, '/backends', REFRESH_MS)

  return (
    <>
      <h1>Backends</h1>
      <p className="hint">
        Requests go to a healthy GPU backend first, and to the local Ollama when there is none.
      </p>
      {error && <p role="alert">{error}</p>}
      {backends?.length === 0 && (
        <p>No GPU backend has registered. Run the Colab notebook to connect one.</p>
      )}
      {backends && backends.length > 0 && (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Status</th>
                <th>Last seen</th>
                <th>Chat model</th>
                <th>Embedding model</th>
                <th>Context</th>
              </tr>
            </thead>
            <tbody>
              {backends.map((backend) => (
                <tr key={backend.name}>
                  <td title={backend.url}>{backend.name}</td>
                  <td className={backend.healthy ? 'up' : 'down'}>
                    {backend.healthy ? 'Healthy' : 'Down'}
                  </td>
                  <td>{ago(backend.last_seen_at)}</td>
                  <td>{backend.chat_model}</td>
                  <td>{backend.embed_model}</td>
                  <td>{backend.context_length.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
