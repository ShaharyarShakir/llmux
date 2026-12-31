import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'

const TOKEN = 'the-admin-token-0123'
const now = () => Math.floor(Date.now() / 1000)

type Key = { id: number; name: string; last_four: string; created_at: number; revoked_at: number | null }
let keys: Key[]
let backends: object[]
let usage: object[]
let accepted: string
let bench: () => Response
let chat: () => Response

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
  if (call === 'POST /admin/api/bench') return bench()
  if (call === 'POST /admin/api/chat') return chat()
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
  await waitFor(() => expect(document.title).toBe('colab-tesla-t4 | llmux'))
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

/** A streamed reply whose events the test sends by hand. */
function liveStream() {
  let sink: ReadableStreamDefaultController<Uint8Array>
  const body = new ReadableStream<Uint8Array>({ start: (controller) => void (sink = controller) })
  return {
    response: () => new Response(body),
    send: (text: string) => sink.enqueue(new TextEncoder().encode(text)),
    close: () => sink.close(),
  }
}
function liveBench() {
  const live = liveStream()
  bench = live.response
  return live
}
function liveChat() {
  const live = liveStream()
  chat = live.response
  return live
}
const level = (concurrency: number, over: object = {}) =>
  `data: ${JSON.stringify({
    concurrency,
    requests: concurrency,
    errors: 0,
    first_token_seconds_avg: concurrency,
    first_token_seconds_p95: concurrency * 2,
    tokens_per_second_per_request: 10,
    tokens_per_second_total: 20 + concurrency,
    ...over,
  })}\n\n`

async function startBench() {
  location.hash = '#benchmark'
  await signIn()
  const start = await screen.findByRole<HTMLButtonElement>('button', { name: 'Start benchmark' })
  await waitFor(() => expect(start.disabled).toBe(false))
  fireEvent.change(screen.getByLabelText('Go up to'), { target: { value: '4' } })
  fireEvent.click(start)
  await screen.findByText('Testing 1 user at once, step 1 of 3.')
}
const benchCall = () => gateway.mock.calls.find(([url]) => url.endsWith('/bench'))![1]

test('a benchmark shows each level as it finishes, also after looking at another page', async () => {
  backends = [gpu({ name: 'broken', healthy: false }), gpu({})]
  const live = liveBench()
  await startBench()
  expect(JSON.parse(String(benchCall().body))).toEqual({
    backend: 'colab-tesla-t4',
    levels: [1, 2, 4],
  })
  expect(screen.queryByText(/broken/)).toBeNull()

  // Network chunks do not follow the events.
  const first = level(1)
  live.send(first.slice(0, 30))
  live.send(first.slice(30))
  await screen.findByText('21.0 tokens/s')
  screen.getByText('Testing 2 users at once, step 2 of 3.')

  location.hash = '#routing'
  await headline()
  live.send(level(2))
  location.hash = '#benchmark'
  await screen.findByText('22.0 tokens/s')

  live.send(level(4) + 'data: [DONE]\n\n')
  await screen.findByText(
    'At best 24.0 tokens per second for all users together. The first token takes 2.0 s with 1 user and 8.0 s with 4.',
  )
  screen.getByRole('button', { name: 'Start benchmark' })
})

test('stopping a benchmark closes the connection and keeps the finished levels', async () => {
  const live = liveBench()
  await startBench()
  live.send(level(1))
  await screen.findByText('21.0 tokens/s')
  // The browser breaks the body off when its signal aborts. The fake has to do that itself.
  benchCall().signal!.addEventListener('abort', live.close)
  fireEvent.click(screen.getByRole('button', { name: 'Stop' }))
  await screen.findByText(/stopped early/)
  screen.getByText('21.0 tokens/s')
  expect(screen.queryByRole('alert')).toBeNull()
})

test('signing out stops the benchmark', async () => {
  liveBench()
  await startBench()
  fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))
  expect(benchCall().signal!.aborted).toBe(true)
})

test('a benchmark says what went wrong', async () => {
  const live = liveBench()
  await startBench()
  live.send(level(1, { errors: 1, tokens_per_second_total: undefined }))
  await screen.findByText('1 of 1')
  screen.getByText('Not measured')
  live.close()
  expect((await screen.findByRole('alert')).textContent).toMatch(/closed the connection too early/)

  bench = () => reply(409, { error: { message: 'A benchmark is already running' } })
  fireEvent.click(screen.getByRole('button', { name: 'Start benchmark' }))
  await screen.findByText('A benchmark is already running')
})

const event = (data: object) => `data: ${JSON.stringify(data)}\n\n`
const says = (delta: object) => event({ model: 'm', choices: [{ delta }] })
const FROM_GPU = event({ backend: 'colab-tesla-t4', model: 'qwen3.5:9b' })
const DONE = 'data: [DONE]\n\n'

async function say(text: string) {
  fireEvent.change(await screen.findByLabelText('Message'), { target: { value: text } })
  fireEvent.keyDown(screen.getByLabelText('Message'), { key: 'Enter' })
}
async function openChat() {
  location.hash = '#chat'
  await signIn()
}
const chatCalls = () => gateway.mock.calls.filter(([url]) => url.endsWith('/chat')).map(([, init]) => init)
const sentMessages = () => JSON.parse(String(chatCalls().at(-1)!.body)).messages

test('a chat streams the answer, names the backend and remembers the conversation', async () => {
  let live = liveChat()
  await openChat()
  await say('Hi')
  await screen.findByText('Waiting for a backend')
  live.send(FROM_GPU + says({ reasoning: 'A greeting' }) + says({ content: 'Hel' }))
  await screen.findByText('Hel')
  screen.getByText('A greeting')
  screen.getByText('Answer from colab-tesla-t4 (qwen3.5:9b)')

  // Looking at another page must not lose it.
  location.hash = '#routing'
  await headline()
  live.send(says({ content: 'lo' }) + event({ model: 'm', choices: [], usage: { completion_tokens: 5 } }) + DONE)
  location.hash = '#chat'
  await screen.findByText('Hello')
  await screen.findByText(/^Answered by colab-tesla-t4 \(qwen3\.5:9b\)\. First token in .* tokens per second\.$/)

  live = liveChat()
  await say('And now?')
  // The thoughts are not sent back.
  expect(sentMessages()).toEqual([
    { role: 'user', content: 'Hi' },
    { role: 'assistant', content: 'Hello' },
    { role: 'user', content: 'And now?' },
  ])

  fireEvent.click(screen.getByRole('button', { name: 'New conversation' }))
  expect(chatCalls().at(-1)!.signal!.aborted).toBe(true)
  expect(screen.queryByText('Hello')).toBeNull()
})

test('an answer that breaks off says why and can be asked again', async () => {
  let live = liveChat()
  await openChat()
  await say('Hi')
  live.send(FROM_GPU + says({ content: 'Hel' }) + event({ error: { message: 'The backend failed' } }))
  expect((await screen.findByRole('alert')).textContent).toBe('The backend failed')
  screen.getByText('Hel')

  live = liveChat()
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  live.send(event({ backend: null, model: 'qwen3:1.7b' }) + says({ content: 'Hello' }) + DONE)
  await screen.findByText(/^Answered by the local model \(qwen3:1\.7b\)/)
  expect(sentMessages()).toEqual([{ role: 'user', content: 'Hi' }])
  expect(screen.queryByText('Hel')).toBeNull()
})

test('stopping an answer closes the connection and keeps the text', async () => {
  const live = liveChat()
  await openChat()
  await say('Hi')
  live.send(FROM_GPU + says({ content: 'Hel' }))
  await screen.findByText('Hel')
  chatCalls()[0].signal!.addEventListener('abort', live.close)
  fireEvent.click(screen.getByRole('button', { name: 'Stop' }))
  await screen.findByText(/^Stopped\. Answered by colab-tesla-t4/)
  screen.getByText('Hel')
  expect(screen.queryByRole('alert')).toBeNull()
})

test('Shift+Enter and an empty message send nothing', async () => {
  await openChat()
  await say('   ')
  fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Hi' } })
  fireEvent.keyDown(screen.getByLabelText('Message'), { key: 'Enter', shiftKey: true })
  expect(chatCalls()).toEqual([])
})
