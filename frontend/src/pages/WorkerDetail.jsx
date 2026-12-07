import { Link, useParams } from 'react-router-dom'
import { inr, num, useApi } from '../api.js'
import { useLang } from '../i18n.jsx'
import { Crumbs, ErrorBox, Loading, PageHead, Panel, Reasons, RiskBadge, Status } from '../ui.jsx'
import CaseAction from '../components/CaseAction.jsx'
import AskButton from '../components/AskButton.jsx'

const FEATS = [
  ['total_days', 'Person-days (worker)', v => num(v)],
  ['hh_days', 'Person-days (household)', v => num(v)],
  ['full_attendance_ratio', 'Rolls with full 6/6 attendance', v => `${Math.round(v * 100)}%`],
  ['overlap_weeks', 'Weeks with >6 days booked', v => num(v)],
  ['acct_shared_cards', 'Other job cards on same account', v => num(v)],
  ['foreign_acct_ratio', 'Wages to non-registered account', v => `${Math.round(v * 100)}%`],
  ['duplicate_txns', 'Duplicate transactions', v => num(v)],
  ['batch_registration', 'Job cards issued same day (GP)', v => num(v)],
  ['n_mates', 'Distinct mates', v => num(v)],
]

export default function WorkerDetail() {
  const { id } = useParams()
  const { t } = useLang()
  const { data, error, loading } = useApi(`/workers/${id}`)
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  const w = data.worker
  const weeks = Array.from({ length: 50 }, (_, i) => {
    const rs = data.rolls.filter(r => r.week === i)
    return { i, days: rs.reduce((a, r) => a + r.days, 0), n: rs.length }
  })

  return (
    <>
      <Crumbs items={[{ label: t('Workers Register'), to: '/workers' }, { label: w.panchayat, to: `/area/gp/${w.gp_id}` }, { label: w.worker_id }]} />
      <PageHead title={w.name} sub={`Worker ${w.worker_id} · Job card ${w.job_card_no} · ${w.panchayat}, ${w.block}, ${w.district}`}>
        <RiskBadge band={w.band} score={w.risk} />
        <AskButton q={`Why is worker ${w.worker_id} flagged and what should the field team verify?`} />
      </PageHead>

      {w.flagged ? (
        <div className="notice bad"><b>Flagged for field verification.</b> {w.flag_rule ? 'At least one hard rule fired' : 'The anomaly model ranks this record in the top 5%'}. Amount under review: <b>{inr(w.amount_under_review)}</b>.{w.ring_id && <> Linked to collusion ring <Link to={`/rings/${w.ring_id}`}>{w.ring_id}</Link>.</>}</div>
      ) : <div className="notice info">Not flagged. Risk percentile {Math.round(w.risk)} among all workers.</div>}

      <div className="grid g-main">
        <div>
          <Panel title={`${t('Why flagged')} — explanation`} meta="rules + model feature contributions">
            <Reasons reasons={w.reasons} />
          </Panel>

          <Panel title="Attendance timeline — FY 2025-26 (50 weeks)" meta="each cell = one week">
            <div className="weeks" role="img" aria-label="Weekly attendance">
              {weeks.map(x => <div key={x.i} className={x.days > 6 ? 'bad' : x.days ? 'on' : ''} title={`Week ${x.i + 1}: ${x.days} day(s) on ${x.n} roll(s)`} />)}
            </div>
            <div className="weeks-ax"><span>Apr 2025</span><span>Jul</span><span>Oct</span><span>Jan</span><span>Mar 2026</span></div>
            <div className="legend" style={{ marginTop: 8 }}><span><i style={{ background: 'var(--bar)' }} />worked (≤6 days)</span><span><i style={{ background: 'var(--high)' }} />&gt;6 days booked — impossible</span><span><i style={{ background: '#e7ebf2' }} />no work</span></div>
          </Panel>

          <Panel title={`Muster rolls (${data.rolls.length})`} flush>
            <div className="tbl-wrap" style={{ maxHeight: 360, overflowY: 'auto' }}>
              <table className="rpt">
                <thead><tr><th>MSR no.</th><th>Period</th><th>Work</th><th>Mate</th><th className="n">Days</th><th className="n">Week total</th></tr></thead>
                <tbody>{data.rolls.map(r => (
                  <tr key={r.msr_no} className={r.impossible ? 'bad' : ''}>
                    <td className="mono">{r.msr_no}</td><td>{r.period_from} → {r.period_to}</td>
                    <td><Link to={`/works/${r.work_id}`}>{r.work_name}</Link></td><td>{r.mate_name}</td>
                    <td className="n">{r.days}</td><td className="n">{r.week_total}{r.impossible && ' ⚠'}</td>
                  </tr>))}</tbody>
              </table>
            </div>
          </Panel>

          <Panel title={`Wage payments (${data.payments.length})`} flush>
            <div className="tbl-wrap" style={{ maxHeight: 360, overflowY: 'auto' }}>
              <table className="rpt">
                <thead><tr><th>Txn</th><th>MSR</th><th className="n">Amount</th><th>Credited to a/c</th><th>FTO date</th><th>Credit date</th><th>Signals</th></tr></thead>
                <tbody>{data.payments.map(p => (
                  <tr key={p.txn_id} className={p.suspicious ? 'bad' : ''}>
                    <td className="mono">{p.txn_id}</td><td className="mono">{p.msr_no}</td><td className="n">{inr(p.amount)}</td>
                    <td className="mono">{p.account_no}{p.account_no !== w.account_no && <span className="chip rule" style={{ marginLeft: 4 }}>not own</span>}</td>
                    <td>{p.fto_date}</td><td>{p.credit_date}</td>
                    <td>{p.s_overlap ? <span className="chip rule">&gt;6 d/wk</span> : null}{p.s_duplicate ? <span className="chip rule">duplicate</span> : null}{p.s_foreign ? <span className="chip rule">diverted</span> : null}{p.s_shared ? <span className="chip rule">shared a/c</span> : null}</td>
                  </tr>))}</tbody>
              </table>
            </div>
          </Panel>
        </div>

        <div>
          <Panel title="Worker particulars" flush>
            <div className="kv">
              <div>Worker ID</div><div className="mono">{w.worker_id}</div>
              <div>Name</div><div>{w.name}</div>
              <div>Gender / Age</div><div>{w.gender === 'F' ? 'Female' : 'Male'} / {w.age}</div>
              <div>Job card</div><div className="mono">{w.job_card_no}</div>
              <div>Registered on</div><div>{data.job_card?.registration_date} <small>({data.job_card?.category})</small></div>
              <div>Aadhaar seeded</div><div>{data.aadhaar_seeded ? '✔ Yes' : '✖ No'}</div>
              <div>Bank / Account</div><div>{w.bank}<br /><span className="mono">{w.account_no}</span></div>
              <div>Avg wage delay</div><div>{Math.round(w.avg_payment_delay)} days after FTO</div>
            </div>
          </Panel>

          <Panel title="Risk features vs peer median" flush>
            <table className="rpt">
              <thead><tr><th>Feature</th><th className="n">This worker</th><th className="n">Median</th></tr></thead>
              <tbody>{FEATS.map(([k, label, f]) => {
                const hi = data.medians[k] != null && w[k] > data.medians[k] * 1.5 && w[k] > 0
                return <tr key={k}><td>{label}</td><td className="n" style={hi ? { color: 'var(--high)', fontWeight: 700 } : null}>{f(w[k])}{hi ? ' ▲' : ''}</td><td className="n">{data.medians[k] != null ? f(data.medians[k]) : '—'}</td></tr>
              })}</tbody>
            </table>
          </Panel>

          <Panel title="Household (same job card)" flush>
            <table className="rpt"><tbody>{data.household.map(h => (
              <tr key={h.worker_id}><td>{h.worker_id === w.worker_id ? <b>{h.name}</b> : <Link to={`/workers/${h.worker_id}`}>{h.name}</Link>}<br /><small>{h.gender}, {h.age}</small></td><td className="n">{h.total_days} d</td><td><RiskBadge band={h.flagged ? 'High' : h.risk >= 60 ? 'Medium' : 'Low'} score={h.risk} /></td></tr>
            ))}</tbody></table>
          </Panel>

          <Panel title={`Accounts linked to other workers (${data.linked_accounts.length})`} flush>
            {data.linked_accounts.length === 0 ? <div className="empty">No other worker's wages went to these accounts.</div> : (
              <table className="rpt"><thead><tr><th>Account</th><th>Other worker</th><th>Job card</th></tr></thead><tbody>{data.linked_accounts.slice(0, 25).map((l, i) => (
                <tr key={i}><td className="mono">{l.account_no}</td><td><Link to={`/workers/${l.worker_id}`}>{l.name}</Link>{l.flagged ? ' ⚑' : ''}</td><td className="mono">{l.job_card_no}</td></tr>
              ))}</tbody></table>)}
          </Panel>

          <Panel title="Audit case">
            {data.case ? <><p style={{ marginTop: 0 }}>Case <b className="mono">{data.case.case_id}</b> · <Status s={data.case.status} /></p><CaseAction c={data.case} /></>
              : <p style={{ margin: 0, color: 'var(--muted)' }}>No case opened (cases are auto-created for workers with risk ≥ 90).</p>}
          </Panel>
        </div>
      </div>
    </>
  )
}
