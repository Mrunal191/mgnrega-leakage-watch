/** Opens the Sahayak chat pre-filled with a question about the current record. */
export default function AskButton({ q, label = 'Ask Sahayak' }) {
  return (
    <button className="btn saffron sm" onClick={() => window.dispatchEvent(new CustomEvent('sahayak:ask', { detail: q }))}>
      💬 {label}
    </button>
  )
}
