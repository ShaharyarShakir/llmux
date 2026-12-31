import { useEffect, useMemo, useState } from 'react'
import { createApi } from './api'
import { Keys, type Created } from './Keys'
import { Mark } from './Mark'
import { Routing } from './Routing'
import { SignIn } from './SignIn'

const PAGES = [
  { hash: '#routing', name: 'Routing' },
  { hash: '#keys', name: 'Keys' },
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
        <span className="brand">
          <Mark /> llmux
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
        <button type="button" className="quiet" onClick={() => setToken(null)}>
          Sign out
        </button>
      </header>
      <main>
        {current.hash === '#keys' ? (
          <Keys api={api} created={created} setCreated={setCreated} />
        ) : (
          <Routing api={api} />
        )}
      </main>
    </>
  )
}
