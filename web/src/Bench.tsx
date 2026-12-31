import { useState, type FormEvent } from 'react'
import { useLoad, type Api, type Backend } from './api'
import type { Level, Run, Target, useBench } from './useBench'

const REFRESH_MS = 10_000
const LEVELS = [1, 2, 4, 8, 16, 32]
const LIMITS = [4, 8, 16, 32]
const LOCAL: Target = { id: 'local', name: 'Local Ollama' }

const users = (n: number) => `${n} ${n === 1 ? 'user' : 'users'}`
const seconds = (n: number) => `${n.toFixed(1)} s`

type Props = { api: Api; bench: ReturnType<typeof useBench> }

export function Bench({ api, bench }: Props) {
  const { data, error } = useLoad<Backend[]>(api, '/backends', REFRESH_MS)
  const [chosen, setChosen] = useState<string | null>(null)
  const [limit, setLimit] = useState(8)

  const targets: Target[] = [
    ...(data ?? [])
      .filter((backend) => backend.healthy)
      .map(({ name, chat_model }) => ({ id: name, name, model: chat_model })),
    LOCAL,
  ]
  const target = targets.find(({ id }) => id === chosen) ?? targets[0]
  const running = bench.runs.find((run) => run.state === 'running')

  function submit(event: FormEvent) {
    event.preventDefault()
    void bench.start(
      target,
      LEVELS.filter((level) => level <= limit),
    )
  }

  return (
    <section className="page">
      <h1>Benchmark</h1>
      <p className="muted">
        Sends the same prompts to one backend, first for one user and then for more at once. Your
        apps share that backend, so they slow down while it runs.
      </p>

      <form className="bench" onSubmit={submit}>
        <div>
          <label htmlFor="backend">Backend</label>
          <select
            id="backend"
            value={target.id}
            disabled={!!running}
            onChange={(event) => setChosen(event.target.value)}
          >
            {targets.map(({ id, name, model }) => (
              <option key={id} value={id}>
                {model ? `${name} (${model})` : name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="limit">Go up to</label>
          <select
            id="limit"
            value={limit}
            disabled={!!running}
            onChange={(event) => setLimit(Number(event.target.value))}
          >
            {LIMITS.map((n) => (
              <option key={n} value={n}>
                {users(n)} at once
              </option>
            ))}
          </select>
        </div>
        {running ? (
          <button key="stop" type="button" onClick={bench.stop}>
            Stop
          </button>
        ) : (
          // Waits for the list, so that you never test another backend than you meant to.
          <button key="start" type="submit" className="primary" disabled={!data && !error}>
            Start benchmark
          </button>
        )}
      </form>

      {error && <p role="alert">{error}. The list of backends may be old.</p>}
      <p role="status" className="progress">
        {running &&
          `Testing ${users(running.levels[running.results.length] ?? running.levels.at(-1)!)} at once, step ${Math.min(running.results.length + 1, running.levels.length)} of ${running.levels.length}.`}
      </p>

      {bench.runs.map((run) => (
        <Result key={run.id} run={run} />
      ))}
      {bench.runs.length > 0 && (
        <p className="muted footnote">
          Up to 128 tokens per reply. The results stay here until you sign out.
        </p>
      )}
    </section>
  )
}

/** What the numbers say, once there are two levels to compare. */
function summary(results: Level[]): string | null {
  const measured = results.filter((level) => level.tokens_per_second_total !== undefined)
  if (measured.length < 2) return null
  const [first, last] = [measured[0], measured.at(-1)!]
  const best = Math.max(...measured.map((level) => level.tokens_per_second_total!))
  return (
    `At best ${best.toFixed(1)} tokens per second for all users together. ` +
    `The first token takes ${seconds(first.first_token_seconds_p95!)} with ${users(first.concurrency)} ` +
    `and ${seconds(last.first_token_seconds_p95!)} with ${last.concurrency}.`
  )
}

function Result({ run }: { run: Run }) {
  const text = run.state === 'running' ? null : summary(run.results)
  return (
    <section className="run">
      <h2>
        {run.target.name}
        <small>
          {run.target.model && (
            <>
              <code>{run.target.model}</code>,{' '}
            </>
          )}
          started at {run.startedAt.toLocaleTimeString()}
          {run.state === 'stopped' && ', stopped early'}
        </small>
      </h2>
      {run.error && <p role="alert">{run.error}</p>}
      {text && <p>{text}</p>}
      {(run.state === 'running' || run.results.length > 0) && (
        <table>
          <thead>
            <tr>
              <th>Users at once</th>
              <th className="number">Tokens/s, all users</th>
              <th className="number">Tokens/s, each user</th>
              <th className="number">First token, average</th>
              <th className="number">First token, p95</th>
              <th className="number">Failed</th>
            </tr>
          </thead>
          <tbody>
            {run.levels.map((level, i) => {
              const result = run.results[i]
              if (result) return <Measured key={level} level={result} />
              if (run.state !== 'running') return null
              return (
                <tr key={level}>
                  <th scope="row">{users(level)}</th>
                  <td colSpan={5} className="number muted">
                    {i === run.results.length ? 'Running' : 'Waiting'}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
    </section>
  )
}

function Measured({ level }: { level: Level }) {
  const cell = (label: string, value: number | null | undefined, format: (n: number) => string) => (
    <td data-label={label} className="number">
      {value == null ? 'Not measured' : format(value)}
    </td>
  )
  const speed = (n: number) => n.toFixed(1)
  return (
    <tr>
      <th scope="row">{users(level.concurrency)}</th>
      {cell('All users', level.tokens_per_second_total, (n) => `${speed(n)} tokens/s`)}
      {cell('Each user', level.tokens_per_second_per_request, (n) => `${speed(n)} tokens/s`)}
      {cell('First token, avg', level.first_token_seconds_avg, seconds)}
      {cell('First token, p95', level.first_token_seconds_p95, seconds)}
      <td data-label="Failed" className="number">
        <span className={level.errors > 0 ? 'down' : undefined}>
          {level.errors} of {level.requests}
        </span>
      </td>
    </tr>
  )
}
