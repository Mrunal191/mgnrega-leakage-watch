import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'
import { useAuth } from '../App.jsx'

const STATUSES = ['Open', 'Under Verification', 'Confirmed', 'Dismissed']

/** Officer action form: change case status + add remarks (requires login). */
export default function CaseAction({ c, onSaved }) {
  const { user } = useAuth()
  const [status, setStatus] = useState(c.status)
  const [remarks, setRemarks] = useState('')
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  if (!user) return <p style={{ margin: 0, fontSize: 13 }}><Link to="/login">Log in as an officer</Link> to update this case.</p>
  const save = async e => {
    e.preventDefault()
    setBusy(true); setMsg(null)
    try {
      const r = await api(`/cases/${encodeURIComponent(c.case_id)}`, { method: 'PATCH', body: JSON.stringify({ status, remarks: remarks || null, assigned_to: user.username }) })
      setMsg({ ok: true, text: `Saved: ${r.status}` }); setRemarks('')
      onSaved && onSaved(r)
    } catch (err) { setMsg({ ok: false, text: err.message }) }
    setBusy(false)
  }
  return (
    <form onSubmit={save} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <label className="field">Status
        <select value={status} onChange={e => setStatus(e.target.value)}>{STATUSES.map(s => <option key={s}>{s}</option>)}</select></label>
      <label className="field">Remarks / field verification note
        <textarea value={remarks} onChange={e => setRemarks(e.target.value)} placeholder={c.remarks || 'e.g. Visited worksite on …; 4 of 9 workers could not be traced'} /></label>
      <div><button className="btn" disabled={busy}>{busy ? 'Saving…' : 'Save'}</button></div>
      {msg && <div className={`notice ${msg.ok ? 'info' : 'bad'}`} style={{ margin: 0 }}>{msg.text}</div>}
    </form>
  )
}
