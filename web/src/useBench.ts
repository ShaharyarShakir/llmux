import { useCallback, useEffect, useRef, useState } from 'react'
import { errorMessage, type Api } from './api'

/** One finished level. The measurements are missing when every request failed. */
export type Level = {
  concurrency: number
  requests: number
  errors: number
  first_token_seconds_avg?: number
  first_token_seconds_p95?: number
  tokens_per_second_per_request?: number | null
  tokens_per_second_total?: number
}

export type Target = { id: string; name: string; model?: string }

export type Run = {
  id: number
  target: Target
  startedAt: Date
  levels: number[]
  results: Level[]
  state: 'running' | 'done' | 'stopped' | 'failed'
  error?: string
}

/** The runs since sign-in. Used in App, so that a run goes on while you look at other pages. */
export function useBench(api: Api | null) {
  const [runs, setRuns] = useState<Run[]>([])
  const controller = useRef<AbortController | null>(null)
  const nextId = useRef(1)

  // Signing out stops the run and forgets the results.
  useEffect(
    () => () => {
      controller.current?.abort()
      setRuns([])
    },
    [api],
  )

  async function start(target: Target, levels: number[]) {
    if (!api) return
    const id = nextId.current++
    const { signal } = (controller.current = new AbortController())
    const update = (change: (run: Run) => Partial<Run>) =>
      setRuns((all) => all.map((run) => (run.id === id ? { ...run, ...change(run) } : run)))

    const run: Run = { id, target, levels, startedAt: new Date(), results: [], state: 'running' }
    setRuns((all) => [run, ...all])
    try {
      for await (const level of api.stream<Level>('/bench', { backend: target.id, levels }, signal))
        update(({ results }) => ({ results: [...results, level] }))
      update(() => ({ state: 'done' }))
    } catch (failure) {
      update(() =>
        signal.aborted ? { state: 'stopped' } : { state: 'failed', error: errorMessage(failure) },
      )
    }
  }

  // Closing the connection is what makes the gateway stop.
  const stop = useCallback(() => controller.current?.abort(), [])
  return { runs, start, stop }
}
