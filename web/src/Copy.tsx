import { useState } from 'react'

type Props = { text: string; what?: string; label?: string; autoFocus?: boolean }

export function Copy({ text, what, label = 'Copy', autoFocus }: Props) {
  const [result, setResult] = useState<string | null>(null)
  // Browsers offer the clipboard only on HTTPS and localhost. The text can still be selected.
  if (!navigator.clipboard) return null

  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setResult('Copied')
    } catch {
      setResult('Copy failed')
    }
    setTimeout(() => setResult(null), 2000)
  }

  return (
    <button
      type="button"
      autoFocus={autoFocus}
      aria-label={result ?? (what ? `${label} ${what}` : label)}
      onClick={copy}
    >
      {result ?? label}
    </button>
  )
}
