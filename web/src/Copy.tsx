import { useState } from 'react'

export function Copy({ text, what }: { text: string; what: string }) {
  const [label, setLabel] = useState('Copy')
  // Browsers offer the clipboard only on HTTPS and localhost. The text can still be selected.
  if (!navigator.clipboard) return null

  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setLabel('Copied')
    } catch {
      setLabel('Copy failed')
    }
    setTimeout(() => setLabel('Copy'), 2000)
  }

  return (
    <button type="button" aria-label={label === 'Copy' ? `Copy ${what}` : label} onClick={copy}>
      {label}
    </button>
  )
}
