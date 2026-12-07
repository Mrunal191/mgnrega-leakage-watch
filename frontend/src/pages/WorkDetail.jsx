import { Link, useParams } from 'react-router-dom'
import { inr, num, useApi } from '../api.js'
import { useLang } from '../i18n.jsx'
import { Crumbs, ErrorBox, Loading, PageHead, Panel, Reasons, RiskBadge, Status } from '../ui.jsx'
import CaseAction from '../components/CaseAction.jsx'
import AskButton from '../components/AskButton.jsx'
import { RatioGauge } from './Works.jsx'

export default function WorkDetail() {
  const { id } = useParams()
  const { t } = useLang()
  const { data, error, loading } = useApi(`/works/${id}`)
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  const k = data.work
  const expected = k.person_days * k.norm_units_per_pd
  const maxQ = Math.max(k.sanctioned_units, k.measured_units, expected) || 1
  const bars = [
    ['Sanctioned quantity', k.sanctioned_units, 'var(--bar-soft)'],
    ['Output the paid labour could produce', expected, 'var(--bar)'],
    ['Measured & recorded', k.measured_units, k.productivity_ratio > 1.5 || k.productivity_ratio < 0.6 ? 'var(--high)' : 'var(--green)'],
  ]
  const maxPd = Math.max(1, ...data.rolls.map(r => r.person_days))
  return (
    <>
      <Crumbs items={[{ label: t('Works & Measurement'), to: '/works' }, { label: k.panchayat, to: `/area/gp/${k.gp_id}` }, { label: k.work_id }]} />
      <PageHead title={k.name} sub={`${k.work_id} · ${k.category} · ${k.panchayat}, ${k.block}, ${k.district} · ${k.status}`}>
        <RiskBadge band={k.band} score={k.risk} />
        <AskButton q={`Explain the risk for work ${k.work_id} and what the technical assistant should re-measure.`} />
      </PageHead>
      {k.flagged ? <div className="notice bad"><b>Flagged for re-measurement / verification.</b> Amount under review {inr(k.amount_under_review + (k.labour_excess || 0))}.</div> : null}
      <div className="grid g-main">
        <div>
          <Panel title="Measurement vs labour" meta={`norm: ${k.norm_units_per_pd} ${k.unit} per person-day`}>
            {bars.map(([label, v, c]) => (
              <div key={label} style={{ display: 'grid', gridTemplateColumns: '250px 1fr 110px', gap: 10, alignItems: 'center', padding: '6px 0', fontSize: 13 }}>
                <span>{label}</span>
                <div style={{ height: 16, background: 'var(--zebra)', position: 'relative' }}><div style={{ position: 'absolute', inset: 0, right: 'auto', width: `${(100 * v) / maxQ}%`, background: c, borderRadius: '0 4px 4px 0' }} /></div>
                <b style={{ textAlign: 'right' }}>{num(v)} {k.unit}</b>
              </div>
            ))}
            <div style={{ marginTop: 10, display: 'flex', gap: 30, alignItems: 'center', flexWrap: 'wrap' }}>
              <div><small>Output ÷ labour norm</small><RatioGauge r={k.productivity_ratio} /></div>
              <p style={{ fontSize: 12.5, color: 'var(--muted)', margin: 0, maxWidth: 440 }}>Above 1.5× → more work recorded than the labour could do (inflated measurement). Below 0.6× → more labour paid than the output needs (inflated muster rolls / ghost workers).</p>
            </div>
          </Panel>
          <Panel title={`${t('Why flagged')} — explanation`}><Reasons reasons={k.reasons} /></Panel>
          <Panel title={`Muster rolls (${data.rolls.length})`} flush>
            <div className="tbl-wrap" style={{ maxHeight: 420, overflowY: 'auto' }}><table className="rpt">
              <thead><tr><th>MSR no.</th><th>Period</th><th>Mate</th><th className="n">Workers</th><th style={{ minWidth: 160 }}>Person-days</th><th className="n">Full 6/6</th><th className="n">Flagged workers</th></tr></thead>
              <tbody>{data.rolls.map(r => (
                <tr key={r.msr_no}><td className="mono">{r.msr_no}</td><td>{r.period_from} → {r.period_to}</td><td>{r.mate_name}</td><td className="n">{r.workers}</td>
                  <td><div className="hbar"><div className="trk"><div className="fill" style={{ width: `${(100 * r.person_days) / maxPd}%` }} /></div><span className="val">{r.person_days}</span></div></td>
                  <td className="n">{r.full_weeks}/{r.workers}</td><td className="n" style={r.flagged_workers ? { color: 'var(--high)', fontWeight: 700 } : null}>{r.flagged_workers}</td></tr>
              ))}</tbody>
            </table></div>
          </Panel>
        </div>
        <div>
          <Panel title="Work particulars" flush>
            <div className="kv">
              <div>Work code</div><div className="mono">{k.work_id}</div>
              <div>Category</div><div>{k.category}</div>
              <div>Period</div><div>{k.start_date} → {k.end_date}</div>
              <div>Sanctioned</div><div>{num(k.sanctioned_units)} {k.unit} · {inr(k.sanctioned_amount)}</div>
              <div>Measured</div><div>{num(k.measured_units)} {k.unit} ({Math.round(k.measured_vs_sanctioned * 100)}% of sanction)</div>
              <div>Person-days</div><div>{num(k.person_days)} by {k.n_workers} workers over {k.n_weeks} weeks</div>
              <div>Wages paid</div><div>{inr(k.wages_paid)}</div>
              <div>Material</div><div>{inr(k.material_amount)}</div>
              <div>Mate</div><div className="mono">{k.mate_id}</div>
              <div>Technical Asst.</div><div className="mono">{k.ta_id}</div>
            </div>
          </Panel>
          <Panel title="Crew (highest risk first)" flush>
            <div style={{ maxHeight: 360, overflowY: 'auto' }}><table className="rpt"><tbody>{data.crew.map(c => (
              <tr key={c.worker_id}><td><Link to={`/workers/${c.worker_id}`}>{c.name}</Link><br /><small className="mono">{c.worker_id}</small></td><td className="n">{c.days} d</td><td><RiskBadge band={c.flagged ? 'High' : c.risk >= 60 ? 'Medium' : 'Low'} score={c.risk} /></td></tr>
            ))}</tbody></table></div>
          </Panel>
          <Panel title="Audit case">
            {data.case ? <><p style={{ marginTop: 0 }}>Case <b className="mono">{data.case.case_id}</b> · <Status s={data.case.status} /></p><CaseAction c={data.case} /></>
              : <p style={{ margin: 0, color: 'var(--muted)' }}>No case — work is not flagged.</p>}
          </Panel>
        </div>
      </div>
    </>
  )
}
