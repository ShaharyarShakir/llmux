import { useMemo, useState } from 'react'
import { createApi } from './api'
import { Backends } from './Backends'
import { Keys } from './Keys'
import { SignIn } from './SignIn'

const PAGES = { 'API keys': Keys, Backends }
type PageName = keyof typeof PAGES

export default function App() {
  // In memory only: reloading the page signs you out.
  const [token, setToken] = useState<string | null>(null)
  const [page, setPage] = useState<PageName>('API keys')
  const api = useMemo(() => token && createApi(token, () => setToken(null)), [token])

  if (!api) return <SignIn onSignIn={setToken} />

  const Page = PAGES[page]
  return (
    <>
      <header>
        <strong>llmux</strong>
        <nav>
          {(Object.keys(PAGES) as PageName[]).map((name) => (
            <button
              key={name}
              type="button"
              aria-current={name === page ? 'page' : undefined}
              onClick={() => setPage(name)}
            >
              {name}
            </button>
          ))}
        </nav>
        <button type="button" onClick={() => setToken(null)}>
          Sign out
        </button>
      </header>
      <main>
        <Page api={api} />
      </main>
    </>
  )
}
