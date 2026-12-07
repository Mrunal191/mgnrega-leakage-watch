import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, inr, num, qs, useApi } from '../api.js'
import { useLang } from '../i18n.jsx'
import { useAuth } from '../App.jsx'
import { Crumbs, Download, Empty, ErrorBox, Loading, PageHead, Pager, Panel, Status } from '../ui.jsx'
import CaseAction from '../components/CaseAction.jsx'

const LINK = { worker: id => `/workers/${id}`, work: id => `/works/${id}`, ring: id => `/rings/${id}` }

function Log({ id }) {
  const { data } = useApi(`/cases/${encodeURIComponent(id)}/log`)
  if (!data?.length) return <p style={{ fontSize: 12, color: 'var(--muted)' }}>No actions recorded yet.</p>
  return <ul style={{ fontSize: 12.5, paddingLeft: 18, margin: '6px 0' }}>{data.map(l => <li key={l.id}><b>{l.status}</b> by {l.by_user} on {l.at.replace('T', ' ')}{l.remarks && <> — “{l.remarks}”</>}</li>)}</ul>
}

export default function Cases() {
  const { t } = useLang()
  const { user } = useAuth()
  const [sp, setSp] = useSearchParams()
  const [open, setOpen] = useState(null)
  const [tick, setTick] = useState(0)
  const set = patch => { const n = new URLSearchParams(sp); Object.entries({ page: '', ...patch }).forEach(([k, v]) => (v ? n.set(k, v) : n.delete(k))); setSp(n) }
  const page = Number(sp.get('page') || 1)
  const status = sp.get('status') || '', type = sp.get('entity_type') || ''
  const { data, error, loading } = useApi(`/cases${qs({ status, entity_type: type, page, size: 25 })}`, [tick])
  const counts = Object.fromEntries((data?.counts || []).map(c => [c.status, c.n]))
  const [runMsg, setRunMsg] = useState(null)
  const rerun = async () => {
    try { await api('/pipeline/run', { method: 'POST' }); setRunMsg('Re-analysis started — takes about a minute. Officer remarks are preserved.') } catch (e) { setRunMsg(e.message) }
  }

  return (
    <>
      <Crumbs items={[{ label: t('Audit Cases') }]} />
      <PageHead title={t('Audit Cases')} sub="Work queue for field verification. Cases are created automatically for rings, flagged works and workers with risk ≥ 90.">
        <Download kind="cases" />
        {user && <button className="btn ghost sm" onClick={rerun}>↻ Re-run analysis</button>}
      </PageHead>
      {runMsg && <div className="notice info">{runMsg}</div>}
      {!user && <div className="notice">You are viewing read-only. <Link to="/login">Log in as an officer</Link> to update case status and add verification remarks.</div>}
      <div className="glance" style={{ gridTemplateColumns: 'repeat(4,1fr)' }}>
        {['Open', 'Under Verification', 'Confirmed', 'Dismissed'].map(s => (
          <button key={s} className={`cell ${s === 'Confirmed' ? 'warn' : s === 'Dismissed' ? 'ok' : ''}`} style={{ textAlign: 'left', border: 0, borderRight: '1px solid var(--line)', background: status === s ? 'var(--hover)' : 'var(--panel)', cursor: 'pointer', color: 'inherit', font: 'inherit' }} onClick={() => set({ status: status === s ? '' : s })}>
            <div className="k">{s}</div><div className="v">{num(counts[s] || 0)}</div><div className="s">{status === s ? 'filter on — click to clear' : 'click to filter'}</div>
          </button>
        ))}
      </div>
      <Panel flush>
        <div className="filters">
          <label className="field">Case type
            <select value={type} onChange={e => set({ entity_type: e.target.value })}><option value="">All</option><option value="ring">Collusion ring</option><option value="work">Work / measurement</option><option value="worker">Worker</option></select></label>
        </div>
        {loading && <Loading />}
        {error && <ErrorBox error={error} />}
        {data && (data.items.length === 0 ? <Empty>No cases.</Empty> : (
          <>
            <div className="tbl-wrap"><table className="rpt">
              <thead><tr><th className="sno">S.No.</th><th>Case ID</th><th>Type</th><th>Subject</th><th>Location</th><th className="n">Risk</th><th className="n">Amount</th><th>Status</th><th>Last update</th><th /></tr></thead>
              <tbody>{data.items.map((c, i) => [
                <tr key={c.case_id}>
                  <td className="sno">{(page - 1) * 25 + i + 1}</td>
                  <td className="mono">{c.case_id}</td><td style={{ textTransform: 'capitalize' }}>{c.entity_type}</td>
                  <td><Link to={LINK[c.entity_type](c.entity_id)}>{c.title}</Link></td>
                  <td>{c.panchayat}<br /><small>{c.block}, {c.district}</small></td>
                  <td className="n score">{Math.round(c.risk)}</td><td className="n">{inr(c.amount_at_risk)}</td>
                  <td><Status s={c.status} />{c.assigned_to && <><br /><small>{c.assigned_to}</small></>}</td>
                  <td><small>{c.updated_at?.replace('T', ' ')}</small>{c.remarks && <><br /><small title={c.remarks}>“{c.remarks.slice(0, 40)}{c.remarks.length > 40 ? '…' : ''}”</small></>}</td>
                  <td><button className="btn ghost sm" onClick={() => setOpen(open === c.case_id ? null : c.case_id)}>{open === c.case_id ? 'Close' : 'Action'}</button></td>
                </tr>,
                open === c.case_id && <tr key={c.case_id + 'x'}><td colSpan={10} style={{ background: 'var(--hover)' }}>
                  <div className="grid g2"><div><CaseAction c={c} onSaved={() => setTick(x => x + 1)} /></div><div><b style={{ fontSize: 13 }}>Action history</b><Log id={c.case_id} /></div></div>
                </td></tr>,
              ])}</tbody>
            </table></div>
            <Pager page={page} size={25} total={data.total} onPage={p => set({ page: String(p) })} />
          </>
        ))}
      </Panel>
    </>
  )
}
