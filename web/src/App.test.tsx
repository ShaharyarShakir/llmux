import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'

const TOKEN = 'the-admin-token-0123'
const now = () => Math.floor(Date.now() / 1000)

type Key = { id: number; name: string; last_four: string; created_at: number; revoked_at: number | null }
let keys: Key[]
let backends: object[]
let accepted: string

const reply = (status: number, body?: unknown) =>
  new Response(body === undefined ? null : JSON.stringify(body), { status })

/** A small stand-in for the gateway's admin API. */
const gateway = vi.fn(async (url: string, init: RequestInit) => {
  if (new Headers(init.headers).get('Authorization') !== `Bearer ${accepted}`)
    return reply(401, { error: { message: 'Invalid admin token' } })
  const call = `${init.method} ${url}`
  if (call === 'GET /admin/api/keys') return reply(200, keys)
  if (call === 'GET /admin/api/backends') return reply(200, backends)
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
})

beforeEach(() => {
  accepted = TOKEN
  keys = [{ id: 1, name: 'n8n', last_four: 'abcd', created_at: now(), revoked_at: null }]
  backends = []
  vi.stubGlobal('fetch', gateway)
})

afterEach(() => {
  cleanup()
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

test('the token is never put in browser storage', async () => {
  await signIn()
  await screen.findByText('n8n')
  expect(localStorage.length + sessionStorage.length).toBe(0)
  expect(document.cookie).toBe('')
})

test('a new key is shown once and joins the list', async () => {
  await signIn()
  fireEvent.change(await screen.findByLabelText('New key name'), { target: { value: 'laptop' } })
  fireEvent.click(screen.getByRole('button', { name: 'Create key' }))
  await screen.findByText('llmux_sk_secret_wxyz')
  await screen.findByText('…wxyz')
  fireEvent.click(screen.getByRole('button', { name: 'Done' }))
  expect(screen.queryByText('llmux_sk_secret_wxyz')).toBeNull()
})

test('revoking asks first', async () => {
  const confirm = vi.fn(() => false)
  vi.stubGlobal('confirm', confirm)
  await signIn()
  fireEvent.click(await screen.findByRole('button', { name: 'Revoke n8n' }))
  expect(gateway.mock.calls.some(([, init]) => init.method === 'DELETE')).toBe(false)

  confirm.mockReturnValue(true)
  fireEvent.click(screen.getByRole('button', { name: 'Revoke n8n' }))
  await screen.findByText(/^Revoked /)
})

test('backends show whether they are healthy', async () => {
  const backend = {
    url: 'https://gpu.test',
    chat_model: 'qwen3.5:9b',
    embed_model: 'qwen3-embedding:0.6b',
    context_length: 8192,
    registered_at: now(),
  }
  backends = [
    { ...backend, name: 'colab-tesla-t4', last_seen_at: now(), healthy: true },
    { ...backend, name: 'colab-l4', last_seen_at: now() - 300, healthy: false },
  ]
  await signIn()
  fireEvent.click(await screen.findByRole('button', { name: 'Backends' }))
  expect((await screen.findByText('colab-tesla-t4')).closest('tr')?.textContent).toContain('Healthy')
  expect(screen.getByText('colab-l4').closest('tr')?.textContent).toContain('Down5 min ago')
})

test('a token that stops working signs you out', async () => {
  await signIn()
  await screen.findByText('n8n')
  accepted = 'rotated'
  fireEvent.click(screen.getByRole('button', { name: 'Backends' }))
  await screen.findByLabelText('Admin token')
})
