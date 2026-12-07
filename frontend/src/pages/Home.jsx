import { Link, useNavigate } from 'react-router-dom'
import { inr, num, pct, useApi } from '../api.js'
import { useLang } from '../i18n.jsx'
import { BarChart, ErrorBox, HBar, Loading, Panel, RiskBadge } from '../ui.jsx'

const SIGNALS = [
  ['overlap', 'Booked >6 days/week', 'Muster roll manipulation'],
  ['shared_account', 'Account shared (3+ cards)', 'Ghost / diverted payment'],
  ['diverted', 'Wages to non-own account', 'Diverted payment'],
  ['duplicate', 'Paid twice, same roll', 'Duplicate payment'],
  ['model_only', 'Model-only anomaly', 'Isolation Forest'],
]

export default function Home() {
  const { t } = useLang()
  const nav = useNavigate()
  const { data, error, loading } = useApi('/overview')
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  const T = data.meta.totals
  const bands = Object.fromEntries(data.bands.map(b => [b.band, b.n]))
  const totalW = T.workers || 1
  const maxExp = Math.max(...data.districts.map(d => d.exposure_pct))
  const cases = Object.fromEntries(data.cases.map(c => [c.status, c.n]))

  return (
    <>
      <div className="band" style={{ margin: '16px 0' }}>
        <div className="wrap">
          <div>
            <h1>Leakage risk dashboard — FY {data.meta.financial_year}</h1>
            <p>Unsupervised risk scoring of {num(T.workers)} workers, {num(T.works)} works and {num(T.payments)} wage transactions across {T.districts} districts, {T.blocks} blocks and {T.panchayats} gram panchayats. Every flag carries its reasons.</p>
          </div>
          <div className="stamp">{data.meta.dataset === 'synthetic' ? 'Demonstration data' : 'Real imported data'}<b>{data.meta.run_at.slice(0, 10)}</b>last analysis</div>
        </div>
      </div>

      {data.meta.dataset !== 'synthetic' && (
        <div className="notice"><b>Real imported records.</b> These are real worker-level records imported from MGNREGA MIS files. Real data carries no fraud labels, so scores are rankings for verification only and no accuracy is shown. Work-measurement checks are neutral because muster rolls do not contain measurement-book quantities. Do not share this screen publicly — it contains personal data.</div>
      )}
      {data.meta.dataset === 'synthetic' && (
        <div className="notice info"><b>Demonstration dataset.</b> All names, places and accounts are fictional and generated with known (planted) leakage patterns so the detection accuracy can be measured — see <Link to="/method">Methodology &amp; Evaluation</Link>. For <b>real official figures</b> for every district in India (FY 2025-26), open <Link to="/real">Real Data — India</Link>.</div>
      )}

      <h2 className="sr-only">{t('Key Statistics')}</h2>
      <div className="glance">
        <div className="cell"><div className="k">{t('Workers analysed')}</div><div className="v">{num(T.workers)}</div><div className="s">{num(T.households)} households</div></div>
        <div className="cell warn"><div className="k">{t('Workers flagged')}</div><div className="v">{num(T.flagged_workers)}</div><div className="s">{pct((100 * T.flagged_workers) / totalW)} of workers</div></div>
        <div className="cell warn"><div className="k">{t('Works flagged')}</div><div className="v">{num(T.flagged_works)}</div><div className="s">of {num(T.works)} works</div></div>
        <div className="cell warn"><div className="k">{t('Collusion rings')}</div><div className="v">{T.rings}</div><div className="s">mate–account clusters</div></div>
        <div className="cell"><div className="k">{t('Total expenditure')}</div><div className="v">{inr(T.expenditure)}</div><div className="s">wages + material</div></div>
        <div className="cell warn"><div className="k">{t('Amount under review')}</div><div className="v">{inr(T.amount_under_review)}</div><div className="s">{pct((100 * T.amount_under_review) / T.expenditure)} of expenditure</div></div>
      </div>

      <div className="grid g-main">
        <div>
          <Panel title={t('District-wise leakage exposure')} meta="Exposure = amount under review ÷ expenditure" flush>
            <div className="tbl-wrap">
              <table className="rpt">
                <thead><tr><th className="sno">S.No.</th><th>{t('District')}</th><th className="n">Workers</th><th className="n">Flagged</th><th className="n">Works flagged</th><th className="n">Expenditure</th><th className="n">Under review</th><th style={{ minWidth: 150 }}>{t('Exposure')}</th></tr></thead>
                <tbody>
                  {data.districts.map((d, i) => (
                    <tr key={d.district_id}>
                      <td className="sno">{i + 1}</td>
                      <td><Link to={`/area/district/${d.district_id}`}><b>{d.district}</b></Link></td>
                      <td className="n">{num(d.workers)}</td><td className="n">{num(d.flagged_workers)}</td><td className="n">{d.flagged_works}/{d.works}</td>
                      <td className="n">{inr(d.expenditure)}</td><td className="n">{inr(d.amount_under_review)}</td>
                      <td><HBar value={d.exposure_pct} max={maxExp} label={pct(d.exposure_pct)} /></td>
                    </tr>
                  ))}
                </tbody>
                <tfoot><tr><td /><td>Total</td><td className="n">{num(T.workers)}</td><td className="n">{num(T.flagged_workers)}</td><td className="n">{T.flagged_works}/{T.works}</td><td className="n">{inr(T.expenditure)}</td><td className="n">{inr(T.amount_under_review)}</td><td>{pct((100 * T.amount_under_review) / T.expenditure)}</td></tr></tfoot>
              </table>
            </div>
          </Panel>

          <Panel title={t('Panchayats needing attention')} meta="Top 10 by exposure" flush>
            <div className="tbl-wrap">
              <table className="rpt">
                <thead><tr><th className="sno">Rank</th><th>{t('Gram Panchayat')}</th><th>{t('Block')} / {t('District')}</th><th className="n">Flagged workers</th><th className="n">Under review</th><th className="n">{t('Exposure')}</th><th>Band</th></tr></thead>
                <tbody>
                  {data.top_panchayats.map((g, i) => (
                    <tr key={g.gp_id}>
                      <td className="sno">{i + 1}</td>
                      <td><Link to={`/area/gp/${g.gp_id}`}><b>{g.panchayat}</b></Link>{g.rings > 0 && <span className="chip rule" style={{ marginLeft: 6 }}>ring</span>}</td>
                      <td>{g.block}, {g.district}</td>
                      <td className="n">{g.flagged_workers}/{g.workers}</td>
                      <td className="n">{inr(g.amount_under_review)}</td>
                      <td className="n"><b>{pct(g.exposure_pct)}</b></td>
                      <td><RiskBadge band={g.band} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        </div>

        <div>
          <Panel title={t('Red-flag signals')} meta="workers triggering each signal">
            <BarChart rows={SIGNALS.map(([k, label, pat]) => ({ label, value: data.signals[k] || 0, note: `Pattern: ${pat}`, k }))}
                      fmt={v => num(v)} onClick={r => nav(`/workers?signal=${r.k}`)} />
            <p style={{ fontSize: 12, color: 'var(--muted)', margin: '8px 0 0' }}>Click a bar to open the matching workers. One worker can trigger several signals.</p>
          </Panel>

          <Panel title="Worker risk distribution">
            <div className="stack" role="img" aria-label={`High ${bands.High || 0}, Medium ${bands.Medium || 0}, Low ${bands.Low || 0}`}>
              {['High', 'Medium', 'Low'].map(b => <div key={b} title={`${b}: ${num(bands[b] || 0)}`} style={{ width: `${(100 * (bands[b] || 0)) / totalW}%`, background: `var(--${b === 'High' ? 'high' : b === 'Medium' ? 'med' : 'low'})`, minWidth: 3 }} />)}
            </div>
            <div className="legend">
              {['High', 'Medium', 'Low'].map(b => <span key={b}><i style={{ background: `var(--${b === 'High' ? 'high' : b === 'Medium' ? 'med' : 'low'})` }} />{t(b)} — <b>{num(bands[b] || 0)}</b></span>)}
            </div>
            <p style={{ fontSize: 12, color: 'var(--muted)', margin: '8px 0 0' }}>High = flagged (top 5% model score or a hard rule). Medium = watch-list (80th–95th percentile, no hard rule).</p>
          </Panel>

          <Panel title="Top collusion rings" meta={<Link to="/rings">View all →</Link>} flush>
            <table className="rpt">
              <tbody>
                {data.rings.map(r => (
                  <tr key={r.ring_id}>
                    <td><Link to={`/rings/${r.ring_id}`}><b className="mono">{r.ring_id}</b></Link><br /><small>{r.panchayat}, {r.district}</small></td>
                    <td><small>Mate</small><br />{r.lead_mate_name}</td>
                    <td className="n">{r.n_workers} workers<br /><small>{inr(r.amount_under_review)}</small></td>
                    <td className="n"><span className="score">{r.score}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>

          <Panel title="Audit case queue" meta={<Link to="/cases">Open queue →</Link>}>
            <div className="kv">
              {['Open', 'Under Verification', 'Confirmed', 'Dismissed'].map(s => [<div key={s}>{s}</div>, <div key={s + 'v'}><b>{num(cases[s] || 0)}</b></div>])}
            </div>
          </Panel>
        </div>
      </div>

      <Panel title={t('Quick Links')} flush>
        <div className="tiles">
          <Link to="/workers?flagged=true"><span className="ico">👷</span><span>Flagged workers<small>ranked by risk</small></span></Link>
          <Link to="/works?flagged=true"><span className="ico">📐</span><span>Measurement mismatches<small>output vs labour</small></span></Link>
          <Link to="/rings"><span className="ico">🕸</span><span>Collusion rings<small>network graph</small></span></Link>
          <Link to="/cases"><span className="ico">📋</span><span>Audit cases<small>verify &amp; close</small></span></Link>
          <Link to="/area"><span className="ico">🗺</span><span>Area drill-down<small>district → GP</small></span></Link>
          <Link to="/reports"><span className="ico">⭳</span><span>Download reports<small>CSV for field teams</small></span></Link>
          <Link to="/method"><span className="ico">⚙</span><span>How scoring works<small>and accuracy</small></span></Link>
          <Link to="/real"><span className="ico">🇮🇳</span><span>Real data — India<small>782 districts, FY 2025-26</small></span></Link>
        </div>
      </Panel>
    </>
  )
}
