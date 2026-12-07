import { Link, useSearchParams } from 'react-router-dom'
import { inr, num, qs, useApi } from '../api.js'
import { useLang } from '../i18n.jsx'
import { Crumbs, Download, Empty, ErrorBox, Loading, PageHead, Pager, Panel, ReasonChips, RiskBadge } from '../ui.jsx'
import { GeoFilters } from './Workers.jsx'

/** Output ratio gauge: 1.0 = measured output matches the labour paid at the norm. */
export function RatioGauge({ r }) {
  const clamp = Math.max(0.25, Math.min(4, r || 0.25))
  const pos = ((Math.log2(clamp) + 2) / 4) * 100
  const bad = r > 1.5 || (r > 0 && r < 0.6)
  return (
    <div style={{ minWidth: 150 }} title="Measured output ÷ (person-days × norm). 1.0× is consistent.">
      <div style={{ position: 'relative', height: 10, background: 'linear-gradient(90deg, var(--high-bg) 0 26%, var(--low-bg) 26% 65%, var(--high-bg) 65%)', border: '1px solid var(--line)' }}>
        <div style={{ position: 'absolute', left: '50%', top: -2, bottom: -2, width: 1, background: 'var(--ink-2)' }} />
        <div style={{ position: 'absolute', left: `calc(${pos}% - 5px)`, top: -3, width: 10, height: 14, background: bad ? 'var(--high)' : 'var(--navy-2)', borderRadius: 2 }} />
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 10.5, color: 'var(--muted)' }}><span>0.25×</span><b style={{ color: bad ? 'var(--high)' : 'var(--ink)' }}>{(r || 0).toFixed(2)}×</b><span>4×</span></div>
    </div>
  )
}

export default function Works() {
  const { t } = useLang()
  const [sp, setSp] = useSearchParams()
  const set = patch => {
    const n = new URLSearchParams(sp)
    Object.entries({ page: '', ...patch }).forEach(([k, v]) => (v === '' || v == null ? n.delete(k) : n.set(k, v)))
    setSp(n)
  }
  const page = Number(sp.get('page') || 1)
  const params = Object.fromEntries(['district', 'block', 'gp', 'band', 'flagged', 'category', 'q', 'sort'].map(k => [k, sp.get(k) || '']))
  const { data, error, loading } = useApi(`/works${qs({ ...params, page, size: 25 })}`)
  return (
    <>
      <Crumbs items={[{ label: t('Works & Measurement') }]} />
      <PageHead title={t('Works & Measurement')} sub="Is the measured output consistent with the labour that was paid for it? Productivity norm = units one person-day can produce.">
        <Download kind="flagged-works" />
      </PageHead>
      <Panel flush>
        <div className="filters">
          <GeoFilters sp={sp} set={set} />
          <label className="field">Category
            <select value={params.category} onChange={e => set({ category: e.target.value })}>
              <option value="">All</option>{data?.categories?.map(c => <option key={c}>{c}</option>)}
            </select></label>
          <label className="field">Status
            <select value={params.flagged} onChange={e => set({ flagged: e.target.value })}>
              <option value="">All works</option><option value="true">Flagged only</option><option value="false">Not flagged</option>
            </select></label>
          <label className="field">Sort by
            <select value={params.sort || 'risk'} onChange={e => set({ sort: e.target.value })}>
              <option value="risk">Risk score</option><option value="amount">Amount under review</option><option value="id">Work code</option>
            </select></label>
        </div>
        {loading && <Loading />}
        {error && <ErrorBox error={error} />}
        {data && (data.items.length === 0 ? <Empty>No works match.</Empty> : (
          <>
            <div className="tbl-wrap"><table className="rpt">
              <thead><tr><th className="sno">S.No.</th><th>Work code / name</th><th>Gram Panchayat</th><th className="n">Sanctioned</th><th className="n">Measured</th><th className="n">Person-days</th><th>Output ÷ labour norm</th><th className="n">Under review</th><th>Why flagged</th><th>Risk</th></tr></thead>
              <tbody>{data.items.map((k, i) => (
                <tr key={k.work_id}>
                  <td className="sno">{(page - 1) * 25 + i + 1}</td>
                  <td><Link to={`/works/${k.work_id}`}>{k.name}</Link><br /><small className="mono">{k.work_id}</small></td>
                  <td>{k.panchayat}<br /><small style={{ color: 'var(--muted)' }}>{k.block}</small></td>
                  <td className="n">{num(k.sanctioned_units)} {k.unit}</td><td className="n">{num(k.measured_units)} {k.unit}</td>
                  <td className="n">{num(k.person_days)}</td><td><RatioGauge r={k.productivity_ratio} /></td>
                  <td className="n">{k.amount_under_review + (k.labour_excess || 0) > 0 ? inr(k.amount_under_review + (k.labour_excess || 0)) : '—'}</td>
                  <td><ReasonChips reasons={k.reasons} /></td><td><RiskBadge band={k.band} score={k.risk} /></td>
                </tr>))}</tbody>
            </table></div>
            <Pager page={page} size={25} total={data.total} onPage={p => set({ page: p })} />
          </>
        ))}
      </Panel>
    </>
  )
}
