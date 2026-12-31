import { useEffect, useLayoutEffect, useState } from 'react'

type Theme = 'light' | 'dark'
const STORED = 'llmux-theme'

const systemDark = () => matchMedia('(prefers-color-scheme: dark)')
const systemTheme = (): Theme => (systemDark().matches ? 'dark' : 'light')

function storedTheme(): Theme | null {
  try {
    const stored = localStorage.getItem(STORED)
    return stored === 'light' || stored === 'dark' ? stored : null
  } catch {
    return null // storage is blocked: just follow the system
  }
}

/** Follows the system until you choose. Choosing what the system has follows it again. */
export function ThemeSwitch() {
  const [theme, setTheme] = useState<Theme>(() => storedTheme() ?? systemTheme())
  const other = theme === 'dark' ? 'light' : 'dark'

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])

  useEffect(() => {
    const system = systemDark()
    const follow = () => setTheme(storedTheme() ?? systemTheme())
    system.addEventListener('change', follow)
    return () => system.removeEventListener('change', follow)
  }, [])

  function change() {
    setTheme(other)
    try {
      if (other === systemTheme()) localStorage.removeItem(STORED)
      else localStorage.setItem(STORED, other)
    } catch {
      // Storage is blocked: the choice lasts until a reload.
    }
  }

  const label = `Switch to ${other} theme`
  return (
    <button type="button" className="quiet icon" aria-label={label} title={label} onClick={change}>
      <svg viewBox="0 0 24 24" aria-hidden="true">
        {theme === 'dark' ? (
          <g fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="12" cy="12" r="4.5" />
            <path d="M12 1v3M12 20v3M1 12h3M20 12h3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1" />
          </g>
        ) : (
          <path fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z" />
        )}
      </svg>
    </button>
  )
}
