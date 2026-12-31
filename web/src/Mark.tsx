/** The logo: the circuit symbol for a multiplexer, drawn the way requests flow. One in, many out. */
export function Mark() {
  return (
    <svg className="mark" viewBox="0 0 32 32" aria-hidden="true">
      <path d="M10 9l11-6v26l-11-6z" fill="currentColor" />
      <path d="M1 16h10M20 10h12M20 22h12" stroke="currentColor" strokeWidth="3" />
    </svg>
  )
}
