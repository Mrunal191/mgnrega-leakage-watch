import { Link, useParams } from 'react-router-dom'
import { inr, num, pct, useApi } from '../api.js'
import { useLang } from '../i18n.jsx'
import { Crumbs, ErrorBox, HBar, Loading, PageHead, Panel, ReasonChips, RiskBadge } from '../ui.jsx'

function UnitTable({ rows, nameKey, idKey, level, label }) {
  const max = Math.max(1, ...rows.map(r => r.exposure_pct))
  return (
    <div className="tbl-wrap">
      <table className="rpt">
        <thead><tr><th className="sno">S.No.</th><th>{label}</th><th className="n">Workers</th><th className="n">Flagged</th><th className="n">Works (flagged)</th>
          <th className="n">Wages</th><th className="n">Material</th><th className="n">Under review</th><th style={{ minWidth: 170 }}>Exposure</th>
          <th className="c">Rings</th><th className="n">Avg pay delay</th><th>Band</th></tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r[idKey]}>
              <td className="sno">{i + 1}</td>
              <td><Link to={`/area/${level}/${r[idKey]}`}><b>{r[nameKey]}</b></Link></td>
              <td className="n">{num(r.workers)}</td><td className="n">{num(r.flagged_workers)}</td>
              <td className="n">{r.works} ({r.flagged_works})</td>
              <td className="n">{inr(r.wages)}</td><td className="n">{inr(r.material)}</td><td className="n">{inr(r.amount_under_review)}</td>
              <td><HBar value={r.exposure_pct} max={max} label={pct(r.exposure_pct)} hot={r.band === 'High'} /></td>
              <td className="c">{r.rings}</td><td className="n">{Math.round(r.avg_delay_days)} d</td><td><RiskBadge band={r.band} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Summary({ u }) {
  return (
    <div className="glance" style={{ gridTemplateColumns: 'repeat(6,1fr)' }}>
      <div className="cell"><div className="k">Workers</div><div className="v">{num(u.workers)}</div><div className="s">{num(u.flagged_workers)} flagged</div></div>
      <div className="cell"><div className="k">Works</div><div className="v">{num(u.works)}</div><div className="s">{num(u.flagged_works)} flagged</div></div>
      <div className="cell"><div className="k">Expenditure</div><div className="v">{inr(u.expenditure)}</div><div className="s">wages {inr(u.wages)}</div></div>
      <div className="cell warn"><div className="k">Under review</div><div className="v">{inr(u.amount_under_review)}</div><div className="s">{pct(u.exposure_pct)} exposure</div></div>
      <div className="cell warn"><div className="k">Rings</div><div className="v">{u.rings}</div><div className="s">collusion clusters</div></div>
      <div className="cell"><div className="k">Wages paid late</div><div className="v">{pct(u.delayed_pct, 0)}</div><div className="s">credited &gt;15 days after roll closed</div></div>
    </div>
  )
}

function Districts() {
  const { t } = useLang()
  const { data, error, loading } = useApi('/geo/districts')
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  return (
    <>
      <Crumbs items={[{ label: t('Area Drill-down') }]} />
      <PageHead title={t('Area Drill-down')} sub="State → District → Block → Gram Panchayat. Click a name to go one level down." />
      <Panel title="District-wise abstract" flush><UnitTable rows={[...data].sort((a, b) => b.exposure_pct - a.exposure_pct)} nameKey="district" idKey="district_id" level="district" label={t('District')} /></Panel>
    </>
  )
}

function District({ id }) {
  const { t } = useLang()
  const { data, error, loading } = useApi(`/geo/district/${id}`)
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  const d = data.district
  return (
    <>
      <Crumbs items={[{ label: t('Area Drill-down'), to: '/area' }, { label: d.district }]} />
      <PageHead title={`${d.district} District`} sub="Block-wise abstract of leakage exposure">
        <Link className="btn ghost sm" to={`/workers?district=${id}&flagged=true`}>Flagged workers →</Link>
      </PageHead>
      <Summary u={d} />
      <Panel title="Block-wise abstract" flush><UnitTable rows={data.blocks} nameKey="block" idKey="block_id" level="block" label={t('Block')} /></Panel>
    </>
  )
}

function Block({ id }) {
  const { t } = useLang()
  const { data, error, loading } = useApi(`/geo/block/${id}`)
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  const b = data.block
  return (
    <>
      <Crumbs items={[{ label: t('Area Drill-down'), to: '/area' }, { label: b.district, to: `/area/district/${b.district_id}` }, { label: b.block }]} />
      <PageHead title={`${b.block} Block`} sub={`${b.district} District · Gram Panchayat-wise abstract`}>
        <Link className="btn ghost sm" to={`/workers?block=${id}&flagged=true`}>Flagged workers →</Link>
      </PageHead>
      <Summary u={b} />
      <Panel title="Gram Panchayat-wise abstract" flush><UnitTable rows={data.panchayats} nameKey="panchayat" idKey="gp_id" level="gp" label={t('Gram Panchayat')} /></Panel>
    </>
  )
}

function GP({ id }) {
  const { t } = useLang()
  const { data, error, loading } = useApi(`/geo/panchayat/${id}`)
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  const g = data.panchayat
  return (
    <>
      <Crumbs items={[{ label: t('Area Drill-down'), to: '/area' }, { label: g.district, to: `/area/district/${g.district_id}` }, { label: g.block, to: `/area/block/${g.block_id}` }, { label: g.panchayat }]} />
      <PageHead title={`${g.panchayat} Gram Panchayat`} sub={`${g.block} Block · ${g.district} District · GP code ${g.gp_id}`}>
        <RiskBadge band={g.band} />
      </PageHead>
      <Summary u={g} />
      {data.rings.length > 0 && (
        <div className="notice bad"><b>Collusion ring detected in this panchayat:</b> {data.rings.map(r => <Link key={r.ring_id} to={`/rings/${r.ring_id}`} style={{ marginRight: 10 }}>{r.ring_id} (score {r.score}, mate {r.lead_mate_name})</Link>)}</div>
      )}
      <div className="grid g2">
        <Panel title="Mates (muster-roll supervisors)" meta="share of their workers flagged" flush>
          <table className="rpt">
            <thead><tr><th>Mate</th><th className="n">Workers</th><th className="n">Person-days</th><th style={{ minWidth: 150 }}>Flagged share</th></tr></thead>
            <tbody>{data.mates.map(m => (
              <tr key={m.official_id}><td>{m.name}<br /><small className="mono">{m.official_id}</small></td><td className="n">{m.workers}</td><td className="n">{num(m.days)}</td>
                <td><HBar value={m.flagged_share * 100} max={100} label={pct(m.flagged_share * 100, 0)} hot={m.flagged_share > 0.3} /></td></tr>
            ))}</tbody>
          </table>
          <div className="tbl-note">A mate whose crews are mostly flagged is a lead for the ring analysis, not proof.</div>
        </Panel>
        <Panel title="Works in this panchayat" flush>
          <div className="tbl-wrap"><table className="rpt">
            <thead><tr><th>Work</th><th className="n">Measured / Sanctioned</th><th className="n">Output ÷ norm</th><th>Risk</th></tr></thead>
            <tbody>{data.works.map(k => (
              <tr key={k.work_id}><td><Link to={`/works/${k.work_id}`}>{k.category}</Link><br /><small className="mono">{k.work_id}</small></td>
                <td className="n">{num(k.measured_units)} / {num(k.sanctioned_units)} {k.unit}</td><td className="n">{k.productivity_ratio.toFixed(2)}×</td>
                <td><RiskBadge band={k.band} score={k.risk} /></td></tr>
            ))}</tbody>
          </table></div>
        </Panel>
      </div>
      <Panel title={`Flagged workers (${data.flagged_workers.length})`} flush>
        <div className="tbl-wrap"><table className="rpt">
          <thead><tr><th className="sno">S.No.</th><th>Worker</th><th>Job card</th><th className="n">Days</th><th className="n">Under review</th><th>Why flagged</th><th>Risk</th></tr></thead>
          <tbody>{data.flagged_workers.map((w, i) => (
            <tr key={w.worker_id}><td className="sno">{i + 1}</td><td><Link to={`/workers/${w.worker_id}`}>{w.name}</Link><br /><small className="mono">{w.worker_id}</small></td>
              <td className="mono">{w.job_card_no}</td><td className="n">{w.total_days}</td><td className="n">{inr(w.amount_under_review)}</td>
              <td><ReasonChips reasons={w.reasons} max={3} /></td><td><RiskBadge band={w.band} score={w.risk} /></td></tr>
          ))}</tbody>
        </table></div>
      </Panel>
    </>
  )
}

export default function Area() {
  const { level, id } = useParams()
  if (level === 'district') return <District id={id} />
  if (level === 'block') return <Block id={id} />
  if (level === 'gp') return <GP id={id} />
  return <Districts />
}
