import { useState } from 'react'
import { useLoad, type Api, type KeyInfo, type UsageTotal } from './api'

const REFRESH_MS = 10_000
const DAY = 24 * 3600

const PERIODS = [
  { name: '24 hours', phrase: 'in the last 24 hours', seconds: DAY },
  { name: '7 days', phrase: 'in the last 7 days', seconds: 7 * DAY },
  { name: '30 days', phrase: 'in the last 30 days', seconds: 30 * DAY },
  { name: 'All time', phrase: 'since the gateway was set up', seconds: null },
]
type Period = (typeof PERIODS)[number]

const tokens = (row: UsageTotal) => row.prompt_tokens + row.completion_tokens
const sum = (rows: UsageTotal[], value: (row: UsageTotal) => number) =>
  rows.reduce((total, row) => total + value(row), 0)
const count = (n: number, noun: string) => `${n.toLocaleString()} ${noun}${n === 1 ? '' : 's'}`

/** In whole minutes, so the path does not change (and load again) on every render. */
const start = ({ seconds }: Period) =>
  seconds === null ? 0 : Math.floor(Date.now() / 60_000) * 60 - seconds

export function Usage({ api }: { api: Api }) {
  const [period, setPeriod] = useState(PERIODS[1])
  return (
    <section className="page">
      <h1>Usage</h1>
      <div className="periods" role="group" aria-label="Period">
        {PERIODS.map((choice) => (
          <button
            key={choice.name}
            type="button"
            className={choice === period ? 'primary' : undefined}
            aria-pressed={choice === period}
            onClick={() => setPeriod(choice)}
          >
            {choice.name}
          </button>
        ))}
      </div>
      {/* The key drops the old numbers, so they never stand under the wrong period. */}
      <Totals key={period.name} api={api} period={period} />
    </section>
  )
}

function Totals({ api, period }: { api: Api; period: Period }) {
  const usage = useLoad<UsageTotal[]>(api, `/usage?since=${start(period)}`, REFRESH_MS)
  const keys = useLoad<KeyInfo[]>(api, '/keys', REFRESH_MS)
  const error = usage.error ?? keys.error

  if (!usage.data || !keys.data) {
    return error ? (
      <p role="alert">{error}. Trying again every 10 seconds.</p>
    ) : (
      <p className="muted">Counting</p>
    )
  }

  const byId = new Map(keys.data.map((key) => [key.id, key]))
  const nameOf = (id: number) => byId.get(id)?.name ?? `Key ${id}`
  const rows = usage.data.toSorted((a, b) => tokens(b) - tokens(a))
  const total = sum(rows, tokens)

  // An app can have a row per model, so add those up before naming the biggest.
  const [top, ...others] = [...new Set(rows.map((row) => row.key_id))]
    .map((id) => ({ id, tokens: sum(rows.filter((row) => row.key_id === id), tokens) }))
    .toSorted((a, b) => b.tokens - a.tokens)

  return (
    <>
      {error && usage.loadedAt && (
        <p role="alert">
          {error}. These are the numbers at {usage.loadedAt.toLocaleTimeString()}.
        </p>
      )}
      {rows.length === 0 ? (
        <p className="empty">No app has used the gateway {period.phrase}.</p>
      ) : (
        <>
          <p className="total">
            <strong>{count(total, 'token')}</strong> in{' '}
            {count(sum(rows, (row) => row.requests), 'request')} {period.phrase}.
            {others.length > 0 &&
              total > 0 &&
              ` ${nameOf(top.id)} used the most, ${Math.round((100 * top.tokens) / total)}%.`}
          </p>
          <h2>
            By key and model
            {usage.loadedAt && <small>Counted at {usage.loadedAt.toLocaleTimeString()}</small>}
          </h2>
          <table>
            <thead>
              <tr>
                <th>Key</th>
                <th>Model</th>
                <th className="number">Requests</th>
                <th className="number">Prompt tokens</th>
                <th className="number">Completion tokens</th>
                <th className="number">Total tokens</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const key = byId.get(row.key_id)
                return (
                  <tr key={`${row.key_id} ${row.model}`}>
                    <th scope="row">
                      {nameOf(row.key_id)}
                      {key && (
                        <small>
                          {' '}
                          {key.revoked_at !== null && 'revoked, '}ends in{' '}
                          <code>{key.last_four}</code>
                        </small>
                      )}
                    </th>
                    <td data-label="Model">
                      <code>{row.model}</code>
                    </td>
                    <td data-label="Requests" className="number">
                      {row.requests.toLocaleString()}
                    </td>
                    <td data-label="Prompt tokens" className="number">
                      {row.prompt_tokens.toLocaleString()}
                    </td>
                    <td data-label="Completion tokens" className="number">
                      {row.completion_tokens.toLocaleString()}
                    </td>
                    <td data-label="Total tokens" className="number">
                      {tokens(row).toLocaleString()}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </>
      )}
      <p className="muted footnote">
        Failed requests and streams the app stopped early are not counted.
      </p>
    </>
  )
}
