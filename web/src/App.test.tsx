import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'

const TOKEN = 'the-admin-token-0123'
const now = () => Math.floor(Date.now() / 1000)

type Key = { id: number; name: string; last_four: string; created_at: number; revoked_at: number | null }
let keys: Key[]
let backends: object[]
let usage: object[]
let accepted: string

const reply = (status: number, body?: unknown) =>
  new Response(body === undefined ? null : JSON.stringify(body), { status })

/** A small stand-in for the gateway's admin API. */
async function answer(url: string, init: RequestInit) {
  if (new Headers(init.headers).get('Authorization') !== `Bearer ${accepted}`)
    return reply(401, { error: { message: 'Invalid admin token' } })
  const call = `${init.method} ${url}`
  if (call === 'GET /admin/api/keys') return reply(200, keys)
  if (call === 'GET /admin/api/backends') return reply(200, backends)
  if (call.startsWith('GET /admin/api/usage?since=')) return reply(200, usage)
  if (call === 'POST /admin/api/keys') {
    const { name } = JSON.parse(String(init.body))
    const key = { id: 2, name, last_four: 'wxyz', created_at: now(), revoked_at: null }
    keys = [key, ...keys]
    return reply(201, { ...key, key: 'llmux_sk_secret_wxyz' })
  }
  if (call === 'DELETE /admin/api/keys/1') {
    keys = keys.map((key) => (key.id === 1 ? { ...key, revoked_at: now() } : key))
    return reply(204)
  }
  return reply(404, { error: { message: `No route for ${call}` } })
}
const gateway = vi.fn(answer)

beforeEach(() => {
  accepted = TOKEN
  keys = [{ id: 1, name: 'n8n', last_four: 'abcd', created_at: now(), revoked_at: null }]
  backends = []
  usage = []
  vi.stubGlobal('fetch', gateway)
  // jsdom has no matchMedia. This system prefers the light theme.
  const system = { matches: false, addEventListener() {}, removeEventListener() {} }
  vi.stubGlobal('matchMedia', () => system)
})

afterEach(() => {
  cleanup()
  location.hash = ''
  localStorage.clear()
  vi.unstubAllGlobals()
  vi.clearAllMocks()
})

async function signIn(token = TOKEN) {
  render(<App />)
  fireEvent.change(screen.getByLabelText('Admin token'), { target: { value: token } })
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
}

test('a wrong token shows the error and stays on the sign-in page', async () => {
  await signIn('wrong')
  expect((await screen.findByRole('alert')).textContent).toBe('Invalid admin token')
  expect(screen.getByLabelText('Admin token')).toBeTruthy()
})

async function openKeys() {
  location.hash = '#keys'
  await signIn()
  await screen.findByText('n8n')
}

const gpu = (over: object) => ({
  name: 'colab-tesla-t4',
  url: 'https://gpu.test',
  chat_model: 'qwen3.5:9b',
  embed_model: 'qwen3-embedding:0.6b',
  context_length: 8192,
  registered_at: now(),
  last_seen_at: now(),
  healthy: true,
  ...over,
})
const headline = async () => (await screen.findByText(/^Chat goes to/, { selector: 'h1' })).textContent

test('the token is never put in browser storage', async () => {
  await openKeys()
  expect(localStorage.length + sessionStorage.length).toBe(0)
  expect(document.cookie).toBe('')
})

test('a new key is shown once and joins the list', async () => {
  await openKeys()
  fireEvent.change(screen.getByLabelText(/new key/), { target: { value: 'laptop' } })
  fireEvent.click(screen.getByRole('button', { name: 'Create key' }))
  await screen.findByText('llmux_sk_secret_wxyz')
  await screen.findByText('wxyz')

  // Looking at another page must not lose it.
  location.hash = '#routing'
  await headline()
  location.hash = '#keys'
  await screen.findByText('llmux_sk_secret_wxyz')

  fireEvent.click(screen.getByRole('button', { name: 'I have saved it' }))
  expect(screen.queryByText('llmux_sk_secret_wxyz')).toBeNull()
})

test('revoking asks first', async () => {
  await openKeys()
  fireEvent.click(screen.getByRole('button', { name: 'Revoke n8n' }))
  fireEvent.keyDown(screen.getByRole('button', { name: 'Keep it' }), { key: 'Escape' })
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Revoke n8n' }))
  expect(gateway.mock.calls.some(([, init]) => init.method === 'DELETE')).toBe(false)

  fireEvent.click(screen.getByRole('button', { name: 'Revoke n8n' }))
  fireEvent.click(screen.getByRole('button', { name: 'Revoke key' }))
  await screen.findByText('1 revoked key')
  expect(screen.getByRole('status').textContent).toMatch(/^Revoked n8n\./)
  expect(screen.queryByRole('button', { name: 'Revoke n8n' })).toBeNull()
})

test('the headline names the backend that gets the traffic', async () => {
  backends = [gpu({}), gpu({ name: 'colab-l4', last_seen_at: now() - 300, healthy: false })]
  await signIn()
  expect(await headline()).toBe('Chat goes to colab-tesla-t4')
  expect(document.title).toBe('colab-tesla-t4 | llmux')
  screen.getByText('No heartbeat for 5 min')
  screen.getByText('If it stops answering, the local Ollama takes over.')
})

test('a second healthy GPU is named as the one that takes over', async () => {
  backends = [gpu({}), gpu({ name: 'colab-a100', last_seen_at: now() - 9 })]
  await signIn()
  expect(await headline()).toBe('Chat goes to colab-tesla-t4')
  screen.getByText('If it stops answering, colab-a100 takes over.')
})

test('with no healthy GPU the local model gets the traffic, and the page says why', async () => {
  backends = [gpu({ healthy: false })] // seen just now, so it was a failed request
  await signIn()
  expect(await headline()).toBe('Chat goes to the local model')
  screen.getByText('Failed a request, back at its next heartbeat')
})

test('when the gateway goes away the page says its state is old', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ['setInterval', 'clearInterval'] })
  try {
    backends = [gpu({})]
    await signIn()
    await headline()
    gateway.mockRejectedValueOnce(new TypeError('Failed to fetch'))
    await vi.advanceTimersByTimeAsync(10_000)
    expect((await screen.findByRole('alert')).textContent).toMatch(
      /^Cannot reach the gateway\. This is the state at /,
    )
    expect(await headline()).toBe('Chat goes to colab-tesla-t4')
  } finally {
    vi.useRealTimers()
  }
})

test('a token that stops working signs you out and says so', async () => {
  await openKeys()
  accepted = 'rotated'
  location.hash = '#routing'
  await screen.findByLabelText('Admin token')
  expect(screen.getByRole('alert').textContent).toMatch(/stopped accepting/)
})

test('the theme follows the system until you choose, and the choice is remembered', () => {
  const theme = () => document.documentElement.dataset.theme
  render(<App />)
  expect(theme()).toBe('light')
  fireEvent.click(screen.getByRole('button', { name: 'Switch to dark theme' }))
  expect(theme()).toBe('dark')

  cleanup()
  render(<App />)
  expect(theme()).toBe('dark')

  fireEvent.click(screen.getByRole('button', { name: 'Switch to light theme' }))
  expect(theme()).toBe('light')
  expect(localStorage.length).toBe(0) // the same as the system again, so it follows it
})

test('a new key can be copied as .env lines', async () => {
  const writeText = vi.fn(async () => {})
  vi.stubGlobal('navigator', { clipboard: { writeText } })
  await openKeys()
  fireEvent.change(screen.getByLabelText(/new key/), { target: { value: 'laptop' } })
  fireEvent.click(screen.getByRole('button', { name: 'Create key' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Copy as .env' }))
  await screen.findByText('Copied')
  expect(writeText).toHaveBeenCalledWith(
    `OPENAI_BASE_URL=${location.origin}/v1\nOPENAI_API_KEY=llmux_sk_secret_wxyz\n`,
  )
})

const used = (key_id: number, model: string, requests: number, prompt: number, completion: number) => ({
  key_id,
  model,
  requests,
  prompt_tokens: prompt,
  completion_tokens: completion,
})
const rowNames = () => screen.getAllByRole('rowheader').map((cell) => cell.textContent)

async function openUsage() {
  location.hash = '#usage'
  await signIn()
}

test('usage names the app that used the most, over all its models', async () => {
  const rag = { id: 2, name: 'rag', last_four: 'wxyz', created_at: now(), revoked_at: now() }
  keys = [...keys, rag]
  // n8n has the biggest row, but rag uses more in total.
  usage = [used(1, 'llmux-chat', 1, 300, 100), used(2, 'llmux-chat', 2, 200, 100), used(2, 'llmux-embed', 3, 300, 0)]
  await openUsage()
  await screen.findByText(
    (_, element) =>
      element?.className === 'total' &&
      element.textContent ===
        '1,000 tokens in 6 requests in the last 7 days. rag used the most, 60%.',
  )
  expect(rowNames()).toEqual([
    'n8n ends in abcd',
    'rag revoked, ends in wxyz',
    'rag revoked, ends in wxyz',
  ])
})

test('choosing a period asks the gateway for that period', async () => {
  await openUsage()
  await screen.findByText('No app has used the gateway in the last 7 days.')
  const since = () => {
    const [url] = gateway.mock.calls.findLast(([called]) => called.includes('/usage'))!
    return Number(new URL(url, location.origin).searchParams.get('since'))
  }
  expect(Math.abs(now() - 7 * 86_400 - since())).toBeLessThanOrEqual(61)

  usage = [used(9, 'llmux-chat', 1, 1, 0)]
  fireEvent.click(screen.getByRole('button', { name: 'All time' }))
  await screen.findByText('1 token')
  expect(since()).toBe(0)
  expect(rowNames()).toEqual(['Key 9']) // a key the list does not know
  expect(screen.getByRole('button', { name: 'All time' }).getAttribute('aria-pressed')).toBe('true')
})

test('old numbers never stand under a new period', async () => {
  usage = [used(1, 'llmux-chat', 1, 40, 2)]
  await openUsage()
  await screen.findByText('42 tokens')
  gateway.mockRejectedValue(new TypeError('Failed to fetch'))
  try {
    fireEvent.click(screen.getByRole('button', { name: '24 hours' }))
    expect((await screen.findByRole('alert')).textContent).toMatch(/^Cannot reach the gateway\. Trying/)
    expect(screen.queryByText('42 tokens')).toBeNull()
  } finally {
    gateway.mockImplementation(answer)
  }
})
