/** The logo: a switch resting on one of its two contacts, as in the routing diagram. */
export function Mark() {
  return (
    <svg className="mark" viewBox="0 0 32 32" aria-hidden="true">
      <path d="M0 16h9L22 8h10M22 24h10" fill="none" stroke="currentColor" strokeWidth="3" />
      <circle cx="9" cy="16" r="3.5" fill="currentColor" />
      <circle cx="22" cy="8" r="3.5" fill="currentColor" />
      <circle cx="22" cy="24" r="3.5" fill="currentColor" />
    </svg>
  )
}
