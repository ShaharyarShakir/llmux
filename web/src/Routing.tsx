import { useLoad, type Api, type Backend } from './api'

const REFRESH_MS = 10_000
const HOUR = 3600
const HEARTBEAT_LIMIT = 90 // the gateway's DOWN_AFTER_SECONDS

const age = (backend: Backend) => Math.max(0, Math.round(Date.now() / 1000 - backend.last_seen_at))

function duration(seconds: number): string {
  if (seconds < 60) return `${seconds} s`
  if (seconds < HOUR) return `${Math.floor(seconds / 60)} min`
  if (seconds < 24 * HOUR) return `${Math.floor(seconds / HOUR)} h`
  const days = Math.floor(seconds / (24 * HOUR))
  return days === 1 ? '1 day' : `${days} days`
}

/** Says why a backend is out, because the two causes need different fixes. */
function condition(backend: Backend): string {
  if (backend.healthy) return `Healthy, seen ${duration(age(backend))} ago`
  if (age(backend) < HEARTBEAT_LIMIT) return 'Failed a request, back at its next heartbeat'
  return `No heartbeat for ${duration(age(backend))}`
}

export function Routing({ api }: { api: Api }) {
  const { data, loadedAt, error } = useLoad<Backend[]>(api, '/backends', REFRESH_MS)

  if (!data) {
    return (
      <section className="route">
        <h1>{error ? 'Routing is unknown' : 'Checking the route'}</h1>
        {error && <p role="alert">{error}. Trying again every 10 seconds.</p>}
      </section>
    )
  }

  // The gateway sends chat to the first healthy backend in this order.
  const [active, next] = data.filter((backend) => backend.healthy)
  // Sorted by name, so that lines do not swap places with every heartbeat.
  const backends = data.toSorted((a, b) => a.name.localeCompare(b.name))

  return (
    <>
      <section className="route">
        <h1>
          Chat goes to <span className="target">{active?.name ?? 'the local model'}</span>
        </h1>
        <p>
          {active
            ? `If it stops answering, ${next?.name ?? 'the local Ollama'} takes over.`
            : data.length > 0
              ? 'No GPU backend is healthy, so requests go to the local Ollama.'
              : 'No GPU backend has connected yet, so requests go to the local Ollama.'}
        </p>
        {error && loadedAt && (
          <p role="alert">
            {error}. This is the state at {loadedAt.toLocaleTimeString()}.
          </p>
        )}
        <Diagram
          backends={backends.filter((backend) => backend.healthy || age(backend) < HOUR)}
          active={active}
        />
      </section>

      <section className="page">
        <h2>GPU backends</h2>
        {backends.length === 0 ? (
          <p className="muted">
            To connect one, open <code>notebooks/llmux_backend.ipynb</code> in Colab, add the
            secrets it lists, and run every cell. It shows up here when the last cell starts.
          </p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Condition</th>
                <th>Chat model</th>
                <th>Embedding model</th>
                <th className="number">Context</th>
              </tr>
            </thead>
            <tbody>
              {backends.map((backend) => (
                <tr key={backend.name}>
                  <th scope="row">{backend.name}</th>
                  <td className={backend.healthy ? 'up' : 'down'}>{condition(backend)}</td>
                  <td data-label="Chat model">
                    <code>{backend.chat_model}</code>
                  </td>
                  <td data-label="Embedding model">
                    <code>{backend.embed_model}</code>
                  </td>
                  <td data-label="Context" className="number">
                    {backend.context_length.toLocaleString()} tokens
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
  )
}

const ROW = 76 // px, the height of one line in the diagram; .lines in index.css matches it

/** One wire per place a request can go. The page's text says the same, so it is hidden. */
function Diagram({ backends, active }: { backends: Backend[]; active?: Backend }) {
  const targets = [
    ...backends.map((backend) => ({
      name: backend.name,
      note: backend.healthy ? backend.chat_model : 'Down',
      state: backend === active ? 'active' : backend.healthy ? 'ready' : 'cut',
    })),
    { name: 'Local Ollama', note: 'Fallback', state: active ? 'ready' : 'active' },
  ]
  const height = targets.length * ROW
  const middle = height / 2

  return (
    <div className="diagram" aria-hidden="true">
      <span className="apps">Your apps</span>
      <span className="feed" />
      <svg className="mux" viewBox="0 0 64 120">
        <path d="M0 28L64 0v120L0 92z" />
      </svg>
      <svg className="wires" viewBox={`0 0 100 ${height}`} height={height} preserveAspectRatio="none">
        {targets.map(({ name, state }, i) => {
          const y = (i + 0.5) * ROW
          const start = middle + (y - middle) * Math.min(1, 80 / height)
          return (
            <path key={name} className={state} d={`M0 ${start}C50 ${start} 50 ${y} 100 ${y}`} />
          )
        })}
      </svg>
      <ul className="lines">
        {targets.map(({ name, note, state }) => (
          <li key={name} className={state}>
            <strong>{name}</strong>
            <span>{note}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
