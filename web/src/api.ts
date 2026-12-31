import { useCallback, useEffect, useState } from 'react'

export type Api = {
  <T>(method: string, path: string, body?: unknown): Promise<T>
  /** Posts `body` and yields each server-sent event until `[DONE]`. Throws on an error event. */
  stream: <T>(path: string, body: unknown, signal: AbortSignal) => AsyncGenerator<T>
}

export type KeyInfo = {
  id: number
  name: string
  last_four: string
  created_at: number
  revoked_at: number | null
}

export type Backend = {
  name: string
  url: string
  chat_model: string
  embed_model: string
  context_length: number
  registered_at: number
  last_seen_at: number
  healthy: boolean
}

/** What one key used of one model. */
export type UsageTotal = {
  key_id: number
  model: string
  requests: number
  prompt_tokens: number
  completion_tokens: number
}

/** Calls `/admin/api` with the admin token, which lives only in this closure. */
export function createApi(token: string, onUnauthorized?: () => void): Api {
  async function send(method: string, path: string, body?: unknown, signal?: AbortSignal) {
    const headers: Record<string, string> = { Authorization: `Bearer ${token}` }
    if (body !== undefined) headers['Content-Type'] = 'application/json'
    const response = await fetch(`/admin/api${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    }).catch(() => {
      throw new Error('Cannot reach the gateway')
    })
    if (response.status === 401) onUnauthorized?.()
    if (!response.ok) {
      const error = await response.json().catch(() => null)
      throw new Error(error?.error?.message ?? `Request failed (${response.status})`)
    }
    return response
  }

  async function call(method: string, path: string, body?: unknown) {
    const response = await send(method, path, body)
    return response.status === 204 ? undefined : await response.json()
  }

  async function* stream(path: string, body: unknown, signal: AbortSignal) {
    const response = await send('POST', path, body, signal)
    const reader = response.body!.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    while (true) {
      const { done, value } = await reader.read().catch(() => ({ done: true, value: undefined }))
      if (done) throw new Error('The gateway closed the connection too early')
      // A chunk can end in the middle of an event: the last part waits for the rest.
      const events = (buffer + decoder.decode(value, { stream: true })).split('\n\n')
      buffer = events.pop()!
      for (const event of events) {
        const data = event.replace(/^data: /, '')
        if (data === '[DONE]') return
        const parsed = JSON.parse(data)
        if (parsed.error) throw new Error(parsed.error.message)
        yield parsed
      }
    }
  }

  return Object.assign(call, { stream })
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

/** Loads `path`, again every `everyMs` if given. Keeps the last data when a reload fails. */
export function useLoad<T>(api: Api, path: string, everyMs?: number) {
  const [data, setData] = useState<T | null>(null)
  const [loadedAt, setLoadedAt] = useState<Date | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let live = true
    const load = async () => {
      try {
        const loaded = await api<T>('GET', path)
        if (!live) return
        setData(loaded)
        setLoadedAt(new Date())
        setError(null)
      } catch (failure) {
        if (live) setError(errorMessage(failure))
      }
    }
    void load()
    const timer = everyMs ? setInterval(load, everyMs) : undefined
    return () => {
      live = false
      clearInterval(timer)
    }
  }, [api, path, everyMs, version])

  const reload = useCallback(() => setVersion((current) => current + 1), [])
  return { data, loadedAt, error, reload }
}
