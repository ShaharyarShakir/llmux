import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import type { Turn, useChat } from './useChat'

export function Chat({ chat }: { chat: ReturnType<typeof useChat> }) {
  const { turns } = chat
  const [draft, setDraft] = useState('')
  const answering = turns.at(-1)?.state === 'answering'
  useFollow(turns)

  function submit(event: FormEvent) {
    event.preventDefault()
    if (answering || !draft.trim()) return
    chat.send(draft.trim())
    setDraft('')
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // While composing, Enter picks a character, for example in Japanese.
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    event.currentTarget.form!.requestSubmit()
  }

  return (
    <section className="page">
      <h1>Chat</h1>
      <p className="muted">
        Try the model your apps get as <code>llmux-chat</code>. It takes the same route, but does
        not count towards usage or rate limits.
      </p>

      <ol className="turns">
        {turns.map((turn, i) => (
          <Exchange
            key={turn.id}
            turn={turn}
            onRetry={i === turns.length - 1 ? chat.retry : undefined}
          />
        ))}
      </ol>

      <form className="composer" onSubmit={submit}>
        <label htmlFor="message">Message</label>
        <textarea
          id="message"
          rows={3}
          autoFocus
          aria-describedby="message-hint"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={onKeyDown}
        />
        <div className="actions">
          {answering ? (
            <button key="stop" type="button" onClick={chat.stop}>
              Stop
            </button>
          ) : (
            <button key="send" type="submit" className="primary">
              Send
            </button>
          )}
          {turns.length > 0 && (
            <button type="button" className="quiet" onClick={chat.clear}>
              New conversation
            </button>
          )}
          <small id="message-hint">Enter sends, Shift+Enter starts a new line.</small>
        </div>
      </form>
    </section>
  )
}

/** Keeps the end in view while an answer grows, unless you have scrolled up to read. */
function useFollow(turns: Turn[]) {
  const atEnd = useRef(true)
  const count = useRef(turns.length)
  useEffect(() => {
    const page = document.documentElement
    const update = () => {
      atEnd.current = page.scrollHeight - page.scrollTop - page.clientHeight < 40
    }
    addEventListener('scroll', update)
    return () => removeEventListener('scroll', update)
  }, [])
  useEffect(() => {
    const asked = turns.length > count.current
    count.current = turns.length
    const page = document.documentElement
    if (turns.length > 0 && (asked || atEnd.current)) page.scrollTop = page.scrollHeight
  }, [turns])
}

function status({ state, source, firstTokenSeconds, tokensPerSecond }: Turn): string {
  const name = source && (source.name ?? 'the local model')
  if (!name) return state === 'answering' ? 'Waiting for a backend' : 'Stopped before an answer'
  if (state === 'answering') return `Answer from ${name} (${source.model})`
  return [
    `${state === 'stopped' ? 'Stopped. ' : ''}Answered by ${name} (${source.model}).`,
    firstTokenSeconds !== undefined && `First token in ${firstTokenSeconds.toFixed(1)} s.`,
    tokensPerSecond !== undefined && `${tokensPerSecond.toFixed(1)} tokens per second.`,
  ]
    .filter(Boolean)
    .join(' ')
}

function Exchange({ turn, onRetry }: { turn: Turn; onRetry?: () => void }) {
  return (
    <li>
      <p className="prompt">{turn.prompt}</p>
      {turn.thinking && (
        <details>
          <summary>{turn.reply || turn.state !== 'answering' ? 'Thoughts' : 'Thinking'}</summary>
          <p className="muted">{turn.thinking}</p>
        </details>
      )}
      {turn.reply && <p className="reply">{turn.reply}</p>}
      {turn.state === 'done' && !turn.reply && <p>The model finished without an answer.</p>}
      {turn.state === 'failed' ? (
        <div className="actions">
          <p role="alert">{turn.error}</p>
          {onRetry && (
            <button type="button" onClick={onRetry}>
              Try again
            </button>
          )}
        </div>
      ) : (
        <p role="status" className="muted footnote">
          {status(turn)}
        </p>
      )}
    </li>
  )
}
