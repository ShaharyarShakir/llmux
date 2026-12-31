import { useCallback, useEffect, useRef, useState } from 'react'
import { errorMessage, type Api } from './api'

/** One question and its answer. */
export type Turn = {
  id: number
  prompt: string
  reply: string
  thinking: string
  state: 'answering' | 'done' | 'stopped' | 'failed'
  /** Unknown until a backend answers. A null name is the local model. */
  source?: { name: string | null; model: string }
  firstTokenSeconds?: number
  tokensPerSecond?: number
  error?: string
}

type ChatEvent = {
  backend?: string | null
  model: string
  choices?: { delta?: { content?: string; reasoning?: string; reasoning_content?: string } }[]
  usage?: { completion_tokens?: number }
}

/** The conversation since sign-in. Used in App, so that it survives a look at other pages. */
export function useChat(api: Api | null) {
  const [turns, setTurns] = useState<Turn[]>([])
  const controller = useRef<AbortController | null>(null)
  const nextId = useRef(1)

  const clear = useCallback(() => {
    controller.current?.abort()
    setTurns([])
  }, [])

  // Signing out stops the answer and forgets the conversation.
  useEffect(() => clear, [api, clear])

  async function ask(prompt: string, before: Turn[]) {
    if (!api) return
    const id = nextId.current++
    const { signal } = (controller.current = new AbortController())
    const update = (change: (turn: Turn) => Partial<Turn>) =>
      setTurns((all) => all.map((turn) => (turn.id === id ? { ...turn, ...change(turn) } : turn)))

    setTurns([...before, { id, prompt, reply: '', thinking: '', state: 'answering' }])
    const messages = [
      // A question without an answer would only confuse the model.
      ...before
        .filter((turn) => turn.reply)
        .flatMap((turn) => [
          { role: 'user', content: turn.prompt },
          { role: 'assistant', content: turn.reply },
        ]),
      { role: 'user', content: prompt },
    ]
    const start = performance.now()
    const elapsed = () => (performance.now() - start) / 1000
    let first: number | undefined
    try {
      for await (const event of api.stream<ChatEvent>('/chat', { messages }, signal)) {
        if (event.backend !== undefined) {
          const source = { name: event.backend, model: event.model }
          update(() => ({ source }))
        }
        const delta = event.choices?.[0]?.delta
        const text = delta?.content ?? ''
        const thought = delta?.reasoning ?? delta?.reasoning_content ?? ''
        if (text || thought) {
          const firstTokenSeconds = (first ??= elapsed())
          update(({ reply, thinking }) => ({
            reply: reply + text,
            thinking: thinking + thought,
            firstTokenSeconds,
          }))
        }
        const tokens = event.usage?.completion_tokens
        const writing = first === undefined ? 0 : elapsed() - first
        if (tokens && writing > 0) update(() => ({ tokensPerSecond: tokens / writing }))
      }
      update(() => ({ state: 'done' }))
    } catch (failure) {
      update(() =>
        signal.aborted ? { state: 'stopped' } : { state: 'failed', error: errorMessage(failure) },
      )
    }
  }

  return {
    turns,
    clear,
    send: (prompt: string) => void ask(prompt, turns),
    /** Asks the last question again, in place of its failed answer. */
    retry: () => void ask(turns.at(-1)!.prompt, turns.slice(0, -1)),
    // Closing the connection is what makes the backend stop.
    stop: () => controller.current?.abort(),
  }
}
