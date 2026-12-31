import { useEffect, useMemo, useState } from 'react'
import { createApi } from './api'
import { Bench } from './Bench'
import { Chat } from './Chat'
import { Keys, type Created } from './Keys'
import { Mark } from './Mark'
import { Routing } from './Routing'
import { SignIn } from './SignIn'
import { ThemeSwitch } from './ThemeSwitch'
import { Usage } from './Usage'
import { useBench } from './useBench'
import { useChat } from './useChat'

const PAGES = [
  { hash: '#routing', name: 'Routing' },
  { hash: '#keys', name: 'Keys' },
  { hash: '#usage', name: 'Usage' },
  { hash: '#benchmark', name: 'Benchmark' },
  { hash: '#chat', name: 'Chat' },
]

/** The page lives in the URL, so the browser's back button works. */
function useHash() {
  const [hash, setHash] = useState(location.hash)
  useEffect(() => {
    const update = () => setHash(location.hash)
    addEventListener('hashchange', update)
    return () => removeEventListener('hashchange', update)
  }, [])
  return hash
}

export default function App() {
  // In memory only: reloading the page signs you out.
  const [token, setToken] = useState<string | null>(null)
  const [expired, setExpired] = useState(false)
  const [created, setCreated] = useState<Created | null>(null)
  const hash = useHash()
  const api = useMemo(
    () =>
      token &&
      createApi(token, () => {
        setToken(null)
        setExpired(true)
      }),
    [token],
  )

  const bench = useBench(api || null)
  const chat = useChat(api || null)

  // A reload would lose a key that nobody can show again.
  useEffect(() => {
    if (!created) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    addEventListener('beforeunload', warn)
    return () => removeEventListener('beforeunload', warn)
  }, [created])

  if (!api) {
    return (
      <SignIn
        expired={expired}
        onSignIn={(accepted) => {
          setExpired(false)
          setCreated(null)
          setToken(accepted)
        }}
      />
    )
  }

  const current = PAGES.find((page) => page.hash === hash) ?? PAGES[0]
  return (
    <>
      <header className="bar">
        <span className="brand" role="img" aria-label="llmux">
          <Mark />
        </span>
        <nav>
          {PAGES.map((page) => (
            <a
              key={page.hash}
              href={page.hash}
              aria-current={page === current ? 'page' : undefined}
            >
              {page.name}
            </a>
          ))}
        </nav>
        <ThemeSwitch />
        <button type="button" className="quiet" onClick={() => setToken(null)}>
          Sign out
        </button>
      </header>
      <main>
        {current.hash === '#keys' ? (
          <Keys api={api} created={created} setCreated={setCreated} />
        ) : current.hash === '#usage' ? (
          <Usage api={api} />
        ) : current.hash === '#benchmark' ? (
          <Bench api={api} bench={bench} />
        ) : current.hash === '#chat' ? (
          <Chat chat={chat} />
        ) : (
          <Routing api={api} />
        )}
      </main>
    </>
  )
}
