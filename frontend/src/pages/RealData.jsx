import { Link, useParams, useSearchParams } from 'react-router-dom'
import { num, qs, useApi } from '../api.js'
import { BarChart, Crumbs, Empty, ErrorBox, HBar, Loading, PageHead, Panel, Reasons, RiskBadge } from '../ui.jsx'
import AskButton from '../components/AskButton.jsx'

const MONTHS = ['april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december', 'january', 'february', 'march']
const fmt = (k, v) => v == null ? '—' : k.endsWith('pct') ? `${Number(v).toFixed(1)}%` : k === 'over100_vs_state' ? `${v > 0 ? '+' : ''}${Number(v).toFixed(2)} pp` : k.endsWith('_state') || k === 'month_spike' ? `${Number(v).toFixed(2)}×` : Number(v).toFixed(1)

function Caveats() {
  return (
    <div className="notice">
      <b>Read before acting.</b> These are <b>official district-level aggregates</b>, not individual records. A high score means a district's
      record-keeping pattern is unusual and worth an audit visit — it is <b>not</b> evidence of fraud. Legitimate reasons exist: state-funded extra days
      (e.g. special programmes for migration-prone districts), job-card deletion drives that remove duplicates (good governance), data-entry backlogs, or
      a financial year still in progress. Person-day indicators are compared with districts of the same state to reduce policy effects.
    </div>
  )
}

function Overview() {
  const [sp, setSp] = useSearchParams()
  const state = sp.get('state') || ''
  const flagged = sp.get('flagged') || ''
  const sum = useApi('/real/summary')
  const list = useApi(`/real/districts${qs({ state, flagged, size: 800 })}`)
  if (sum.loading) return <Loading />
  if (sum.error) return <ErrorBox error={sum.error} />
  const m = sum.data.meta
  const set = (k, v) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); setSp(n) }
  return (
    <>
      <Crumbs items={[{ label: 'Real Data — India' }]} />
      <PageHead title="Real MGNREGA Data — All India, FY 2025-26" sub={`${m.districts} districts with MGNREGA activity · ${m.states} States/UTs · fetched ${m.fetched_at.replace('T', ' ')}`} />
      <div className="notice info">
        <b>Source:</b> Ministry of Rural Development MGNREGA MIS figures, published as open data services on ESRI India Living Atlas (<a href="https://livingatlas.esri.in/server1/rest/services/MGNREGA" target="_blank" rel="noreferrer">livingatlas.esri.in ↗</a>) — layers: Progress Report, e-Muster Roll &amp; Wage List, Job Card Deletion, Joint Accounts, Employment Period-wise, Monthly Pattern.
        Refresh with <span className="mono">python -m app.data.realdata --refresh</span>.
      </div>
      <Caveats />
      <div className="glance" style={{ gridTemplateColumns: 'repeat(4,1fr)' }}>
        <div className="cell"><div className="k">Districts scored</div><div className="v">{m.districts}</div><div className="s">real, official aggregates</div></div>
        <div className="cell warn"><div className="k">Priority for audit</div><div className="v">{m.flagged}</div><div className="s">top 5% anomaly score</div></div>
        <div className="cell"><div className="k">Indicators</div><div className="v">{Object.keys(m.indicators).length}</div><div className="s">leakage-process signals</div></div>
        <div className="cell"><div className="k">States / UTs</div><div className="v">{m.states}</div><div className="s">with active districts</div></div>
      </div>
      <div>
        <Panel title="District ranking" meta="click a district for its explanation" flush>
          <div className="filters">
            <label className="field">State / UT
              <select value={state} onChange={e => set('state', e.target.value)}><option value="">All India</option>{list.data?.states.map(s => <option key={s}>{s}</option>)}</select></label>
            <label className="field">Show
              <select value={flagged} onChange={e => set('flagged', e.target.value)}><option value="">All districts</option><option value="true">Priority (flagged) only</option></select></label>
          </div>
          {list.loading && <Loading />}
          {list.data && (list.data.items.length === 0 ? <Empty>No districts.</Empty> : (
            <div className="tbl-wrap" style={{ maxHeight: 640, overflowY: 'auto' }}><table className="rpt">
              <thead><tr><th className="sno">Rank</th><th>District</th><th>State</th><th className="n">Employed HH</th><th className="n">Zero-att. MR</th><th className="n">JC deleted</th><th className="n">MR w/o wage list</th><th>Top reason</th><th>Risk</th></tr></thead>
              <tbody>{list.data.items.map((d, i) => (
                <tr key={d.lgd_dist}>
                  <td className="sno">{i + 1}</td>
                  <td><Link to={`/real/${d.lgd_dist}`}><b>{d.district}</b></Link></td><td>{d.state}</td>
                  <td className="n">{num(d.employed_hh)}</td><td className="n">{fmt('pct', d.zero_att_mr_pct)}</td><td className="n">{fmt('pct', d.jc_deleted_pct)}</td><td className="n">{fmt('pct', d.mr_without_wagelist_pct)}</td>
                  <td style={{ minWidth: 340 }}><small>{d.reasons?.[0]?.text}</small></td>
                  <td><RiskBadge band={d.band} score={d.risk} /></td>
                </tr>))}</tbody>
            </table></div>))}
        </Panel>
        <div className="grid g2">
          <Panel title="States by average district risk">
            <BarChart rows={sum.data.states.slice(0, 15).map(s => ({ label: s.state, value: s.avg_risk, note: `${s.flagged} of ${s.districts} districts flagged` }))} fmt={v => Number(v).toFixed(1)} max={100} onClick={r => set('state', r.label)} />
            <p style={{ fontSize: 12, color: 'var(--muted)', margin: '8px 0 0' }}>Average percentile of the state's districts. Click a bar to filter.</p>
          </Panel>
          <Panel title="Indicators used" flush>
            <table className="rpt"><thead><tr><th>Indicator</th><th>Pattern</th></tr></thead>
              <tbody>{Object.entries(m.indicators).map(([k, v]) => <tr key={k}><td>{v.label}</td><td><small>{v.pattern}</small></td></tr>)}</tbody></table>
            <div className="tbl-note">Not used: published “% workers without account / photo” fields — their denominator could not be verified.</div>
          </Panel>
        </div>
      </div>
    </>
  )
}

function District({ lgd }) {
  const { data, error, loading } = useApi(`/real/district/${lgd}`)
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  const d = data.district, m = data.meta
  const months = MONTHS.map(x => ({ label: x[0].toUpperCase() + x.slice(1, 3), value: d[`m_${x}`] || 0 }))
  return (
    <>
      <Crumbs items={[{ label: 'Real Data — India', to: '/real' }, { label: d.state, to: `/real?state=${encodeURIComponent(d.state)}` }, { label: d.district }]} />
      <PageHead title={`${d.district} District, ${d.state}`} sub={`LGD code ${d.lgd_dist} · rank ${data.rank_in_state} of ${data.state_districts} in state · FY 2025-26 official aggregates`}>
        <RiskBadge band={d.band} score={d.risk} />
        <AskButton q={`What do the real MGNREGA indicators say about ${d.district} district?`} />
      </PageHead>
      <Caveats />
      <div className="glance">
        <div className="cell"><div className="k">Registered HH</div><div className="v">{num(d.registered_hh)}</div><div className="s">job-card households</div></div>
        <div className="cell"><div className="k">Employed HH</div><div className="v">{num(d.employed_hh)}</div><div className="s">this FY</div></div>
        <div className="cell"><div className="k">Person-days</div><div className="v">{num(d.persondays)}</div><div className="s">{Number(d.avg_days_per_hh).toFixed(0)} per HH</div></div>
        <div className="cell"><div className="k">Families 100 days</div><div className="v">{num(d.families_100_days)}</div><div className="s">completed guarantee</div></div>
        <div className="cell"><div className="k">Unmet demand</div><div className="v">{fmt('pct', d.unmet_demand_pct)}</div><div className="s">demanded − availed (HH)</div></div>
        <div className="cell warn"><div className="k">Risk percentile</div><div className="v">{Math.round(d.risk)}</div><div className="s">{d.flagged ? 'priority for audit' : 'not flagged'}</div></div>
      </div>
      <div className="grid g-main">
        <div>
          <Panel title="Why this district ranks here"><Reasons reasons={d.reasons} /></Panel>
          <Panel title="Indicators vs state and national medians" flush>
            <table className="rpt">
              <thead><tr><th>Indicator</th><th className="n">This district</th><th className="n">State median</th><th className="n">National median</th><th style={{ minWidth: 140 }}>vs national</th></tr></thead>
              <tbody>{Object.entries(m.indicators).map(([k, v]) => {
                const nat = m.medians[k], val = d[k]
                const rel = nat ? Math.min(400, (100 * (val || 0)) / nat) : 0
                return <tr key={k}><td>{v.label}<br /><small style={{ color: 'var(--muted)' }}>{v.pattern}</small></td><td className="n"><b>{fmt(k, val)}</b></td><td className="n">{fmt(k, data.state_median[k])}</td><td className="n">{fmt(k, nat)}</td>
                  <td>{nat ? <HBar value={rel} max={400} label={`${Math.round(rel)}%`} hot={rel > 200} /> : <small>median 0</small>}</td></tr>
              })}</tbody>
            </table>
            <div className="tbl-note">Raw values: households above 100 days (non-drought) {fmt('pct', d.over100_nondrought_pct)} · average days per employed HH {Number(d.avg_days_per_hh).toFixed(1)}.</div>
          </Panel>
        </div>
        <div>
          <Panel title="Households employed by month">
            <BarChart rows={months} fmt={v => num(v)} />
            <p style={{ fontSize: 12, color: 'var(--muted)', margin: '8px 0 0' }}>Months not yet reported show 0. A single dominant month can indicate a year-end rush or a one-off data upload.</p>
          </Panel>
        </div>
      </div>
    </>
  )
}

export default function RealData() {
  const { lgd } = useParams()
  return lgd ? <District lgd={lgd} /> : <Overview />
}
