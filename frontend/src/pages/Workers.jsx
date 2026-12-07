import { Link, useSearchParams } from 'react-router-dom'
import { inr, num, qs, useApi } from '../api.js'
import { useLang } from '../i18n.jsx'
import { Crumbs, Download, Empty, ErrorBox, Loading, PageHead, Pager, Panel, ReasonChips, RiskBadge } from '../ui.jsx'

export const SIGNAL_LABELS = {
  overlap: 'Booked >6 days/week', duplicate: 'Duplicate payment', shared_account: 'Shared account (3+ cards)',
  diverted: 'Diverted wages', model_only: 'Model-only (no hard rule)', over_cap: 'Household >100 days', unseeded: 'Aadhaar not seeded',
}

export function GeoFilters({ sp, set }) {
  const { data } = useApi('/geo/districts')
  const blocks = useApi(sp.get('district') ? `/geo/district/${sp.get('district')}` : null, [sp.get('district')])
  const gps = useApi(sp.get('block') ? `/geo/block/${sp.get('block')}` : null, [sp.get('block')])
  return (
    <>
      <label className="field">District
        <select value={sp.get('district') || ''} onChange={e => set({ district: e.target.value, block: '', gp: '' })}>
          <option value="">All districts</option>{data?.map(d => <option key={d.district_id} value={d.district_id}>{d.district}</option>)}
        </select></label>
      <label className="field">Block
        <select value={sp.get('block') || ''} disabled={!sp.get('district')} onChange={e => set({ block: e.target.value, gp: '' })}>
          <option value="">All blocks</option>{sp.get('district') && blocks.data?.blocks.map(b => <option key={b.block_id} value={b.block_id}>{b.block}</option>)}
        </select></label>
      <label className="field">Gram Panchayat
        <select value={sp.get('gp') || ''} disabled={!sp.get('block')} onChange={e => set({ gp: e.target.value })}>
          <option value="">All GPs</option>{sp.get('block') && gps.data?.panchayats.map(g => <option key={g.gp_id} value={g.gp_id}>{g.panchayat}</option>)}
        </select></label>
    </>
  )
}

export default function Workers() {
  const { t } = useLang()
  const [sp, setSp] = useSearchParams()
  const set = patch => {
    const n = new URLSearchParams(sp)
    Object.entries({ page: '', ...patch }).forEach(([k, v]) => (v === '' || v == null ? n.delete(k) : n.set(k, v)))
    setSp(n)
  }
  const page = Number(sp.get('page') || 1)
  const params = Object.fromEntries(['district', 'block', 'gp', 'band', 'flagged', 'signal', 'q', 'sort'].map(k => [k, sp.get(k) || '']))
  const { data, error, loading } = useApi(`/workers${qs({ ...params, page, size: 25 })}`)

  return (
    <>
      <Crumbs items={[{ label: t('Workers Register') }]} />
      <PageHead title={t('Workers Register')} sub="Every registered worker with an explainable risk score. Sorted by risk by default.">
        <Download kind="flagged-workers" label="Download CSV" />
      </PageHead>
      <Panel flush>
        <div className="filters">
          <GeoFilters sp={sp} set={set} />
          <label className="field">Risk band
            <select value={params.band} onChange={e => set({ band: e.target.value })}>
              <option value="">All</option><option>High</option><option>Medium</option><option>Low</option>
            </select></label>
          <label className="field">Status
            <select value={params.flagged} onChange={e => set({ flagged: e.target.value })}>
              <option value="">All workers</option><option value="true">Flagged only</option><option value="false">Not flagged</option>
            </select></label>
          <label className="field">Signal
            <select value={params.signal} onChange={e => set({ signal: e.target.value })}>
              <option value="">Any</option>{Object.entries(SIGNAL_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select></label>
          <label className="field">Sort by
            <select value={params.sort || 'risk'} onChange={e => set({ sort: e.target.value })}>
              <option value="risk">Risk score</option><option value="amount">Amount under review</option><option value="days">Person-days</option><option value="id">Worker ID</option>
            </select></label>
          <label className="field">Name / ID / Job card
            <input defaultValue={params.q} onKeyDown={e => e.key === 'Enter' && set({ q: e.target.value })} placeholder="press Enter" /></label>
          {[...sp.keys()].length > 0 && <button className="btn ghost sm" onClick={() => setSp(new URLSearchParams())}>Clear filters</button>}
        </div>
        {loading && <Loading />}
        {error && <ErrorBox error={error} />}
        {data && (data.items.length === 0 ? <Empty>No workers match these filters.</Empty> : (
          <>
            <div className="tbl-wrap">
              <table className="rpt">
                <thead><tr><th className="sno">S.No.</th><th>Worker ID</th><th>Name</th><th>Job card no.</th><th>Gram Panchayat</th><th className="n">Person-days</th><th className="n">Wages paid</th><th className="n">Under review</th><th>{t('Why flagged')}</th><th>{t('Risk score')}</th></tr></thead>
                <tbody>
                  {data.items.map((w, i) => (
                    <tr key={w.worker_id}>
                      <td className="sno">{(page - 1) * 25 + i + 1}</td>
                      <td><Link className="mono" to={`/workers/${w.worker_id}`}>{w.worker_id}</Link></td>
                      <td>{w.name}<br /><small style={{ color: 'var(--muted)' }}>{w.gender}, {w.age} yrs</small></td>
                      <td className="mono">{w.job_card_no}</td>
                      <td>{w.panchayat}<br /><small style={{ color: 'var(--muted)' }}>{w.block}, {w.district}</small></td>
                      <td className="n">{num(w.total_days)}</td><td className="n">{inr(w.total_paid)}</td>
                      <td className="n">{w.amount_under_review > 0 ? inr(w.amount_under_review) : '—'}</td>
                      <td><ReasonChips reasons={w.reasons} />{w.ring_id && <Link to={`/rings/${w.ring_id}`} className="chip rule">{w.ring_id}</Link>}</td>
                      <td><RiskBadge band={w.band} score={w.risk} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager page={page} size={25} total={data.total} onPage={p => set({ page: p })} />
          </>
        ))}
      </Panel>
    </>
  )
}
