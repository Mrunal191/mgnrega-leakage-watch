import { inr, useApi } from '../api.js'
import { useLang } from '../i18n.jsx'
import { Crumbs, ErrorBox, Loading, PageHead, Panel } from '../ui.jsx'

const P = x => (x == null ? '—' : `${(x * 100).toFixed(1)}%`)

function MetricTable({ block }) {
  const rows = Object.entries(block).filter(([k]) => !['recall_by_type', 'precision_at_100'].includes(k))
  return (
    <table className="rpt">
      <thead><tr><th>Method</th><th className="n">Precision</th><th className="n">Recall</th><th className="n">F1</th><th className="n">ROC-AUC</th><th className="n">Avg. precision</th><th className="n">Flagged</th><th className="n">TP / FP / FN</th></tr></thead>
      <tbody>{rows.map(([name, m]) => (
        <tr key={name}><td><b>{name}</b></td><td className="n">{P(m.precision)}</td><td className="n">{P(m.recall)}</td><td className="n">{P(m.f1)}</td><td className="n">{m.roc_auc ?? '—'}</td><td className="n">{m.avg_precision ?? '—'}</td><td className="n">{m.n_flagged}</td><td className="n">{m.tp} / {m.fp} / {m.fn}</td></tr>
      ))}</tbody>
    </table>
  )
}

const STEPS = [
  ['Data engineering', 'Job cards, workers, muster rolls, attendance, works, measurements and wage payments are joined into one record chain (SQLite). Real MIS exports can be imported; a synthetic generator with planted leakage is used for evaluation.'],
  ['Feature engineering', '10 worker features and 6 work features, each tied to one CAG-documented leakage pattern — e.g. >6 days booked in a week, account shared across job cards, measured output vs what the paid labour could produce.'],
  ['Isolation Forest', 'Unsupervised: no fraud labels are needed. 300 trees; one-sided clipping at the peer median so “worked less than average” is never called risky; log-scaling for heavy-tailed counts. Output → 0–100 percentile.'],
  ['Hard rules', 'Things that are wrong by definition (impossible weeks, duplicate payment, wages to a non-registered or widely shared account, measured output > 1.5× labour). Any rule raises the score to ≥ 85.'],
  ['Explainability', 'For every record, each feature is reset to the peer median and the drop in anomaly score is measured. The largest drops become plain-language reasons, shown with the rule hits.'],
  ['Network analysis', 'Graph of workers–accounts–mates (NetworkX). Louvain communities on the flagged sub-graph; a ring needs a shared account. Scored by risk, shared accounts and mate concentration.'],
  ['Officer workflow', 'Cases are opened automatically; officers verify in the field, record remarks and close them as Confirmed / Dismissed. Remarks survive re-runs and can later become labels for a supervised model.'],
]

export default function Method() {
  const { t } = useLang()
  const { data, error, loading } = useApi('/meta')
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  const ev = data.evaluation || {}
  return (
    <>
      <Crumbs items={[{ label: t('Methodology') }]} />
      <PageHead title="Methodology & Evaluation" sub="How risk is scored, and how well it recovers the leakage planted in the demonstration data." />
      <Panel title="Pipeline" flush>
        <table className="rpt"><tbody>{STEPS.map(([h, d], i) => <tr key={h}><td className="sno">{i + 1}</td><td style={{ width: 190 }}><b>{h}</b></td><td>{d}</td></tr>)}</tbody></table>
      </Panel>

      <div className="grid g2">
        <Panel title="Worker features" flush>
          <table className="rpt"><thead><tr><th>Feature</th><th>Targets</th><th className="n">Median</th></tr></thead>
            <tbody>{Object.entries(data.worker_features).map(([k, f]) => <tr key={k}><td>{f.label}<br /><small className="mono">{k}</small></td><td>{f.pattern}</td><td className="n">{Number(data.worker_medians[k] ?? 0).toFixed(2)}</td></tr>)}</tbody></table>
        </Panel>
        <Panel title="Work features" flush>
          <table className="rpt"><thead><tr><th>Feature</th><th>Targets</th><th className="n">Median</th></tr></thead>
            <tbody>{Object.entries(data.work_features).map(([k, f]) => <tr key={k}><td>{f.label}<br /><small className="mono">{k}</small></td><td>{f.pattern}</td><td className="n">{Number(data.work_medians[k] ?? 0).toFixed(2)}</td></tr>)}</tbody></table>
        </Panel>
      </div>

      {ev.workers ? (
        <>
          <div className="notice"><b>Read this before quoting the numbers.</b> These metrics are measured on the <i>synthetic</i> dataset, against leakage that was planted by our own generator. They show the pipeline recovers the documented patterns; they are <b>not</b> an estimate of accuracy on real MGNREGA data, where fraud is more varied and labels do not exist. Real-world validation needs field-verified cases (the case queue collects exactly that).</div>
          <Panel title="Worker-level detection" meta={`${ev.workers['hybrid (model OR rules)'].n.toLocaleString('en-IN')} workers · ${ev.workers['hybrid (model OR rules)'].n_positive} planted`} flush>
            <MetricTable block={ev.workers} />
            <div className="tbl-note">Recall by planted pattern: {Object.entries(ev.workers.recall_by_type).map(([k, v]) => `${k.replace('_', ' ')} ${P(v)}`).join(' · ')} · Precision of top-100 ranked workers: {P(ev.workers.precision_at_100)}</div>
          </Panel>
          <Panel title="Work-level detection" flush>
            <MetricTable block={ev.works} />
            <div className="tbl-note">Recall by planted pattern: {Object.entries(ev.works.recall_by_type).map(([k, v]) => `${k} ${P(v)}`).join(' · ')}</div>
          </Panel>
          <div className="grid g2">
            <Panel title="Collusion-ring detection" flush>
              <div className="kv">
                <div>Planted rings</div><div>{ev.rings.planted_rings}</div>
                <div>Reported (score ≥ 50)</div><div>{ev.rings.reported_rings_score_ge_50}</div>
                <div>Precision (lead mate correct)</div><div>{P(ev.rings.precision)}</div>
                <div>Recall (rings found)</div><div>{P(ev.rings.recall)}</div>
              </div>
            </Panel>
            <Panel title="Money coverage" flush>
              <div className="kv">
                <div>Planted leakage (wages)</div><div>{inr(ev.amount.planted_leakage_wages)}</div>
                <div>…inside flagged workers</div><div>{inr(ev.amount.leakage_wages_in_flagged_workers)}</div>
                <div>Coverage</div><div>{P(ev.amount.coverage)}</div>
              </div>
            </Panel>
          </div>
        </>
      ) : <div className="notice">No evaluation available — the current dataset has no ground truth (imported real data).</div>}

      <Panel title="Limitations" id="limitations">
        <ul style={{ margin: 0, paddingLeft: 20, fontSize: 13.5, lineHeight: 1.7 }}>
          <li>Synthetic data is cleaner than reality; the hard rules are therefore very precise here. Expect more false positives on real data (data-entry errors, legitimate shared family accounts).</li>
          <li>Isolation Forest flags the unusual, not the fraudulent — honest but atypical workers can be ranked high. Every flag needs field verification.</li>
          <li>Wage rate and productivity norms are illustrative; a deployment must use the notified state wage rate and the state Schedule of Rates.</li>
          <li>Real MIS aggregate import works at panchayat level only; individual-level real scoring needs muster-roll level downloads.</li>
        </ul>
      </Panel>
      <Panel title="Accessibility" id="accessibility">
        <p style={{ margin: 0, fontSize: 13.5 }}>Skip link, keyboard focus outlines, text-size controls (A- / A / A+), high-contrast mode (◐), Hindi/English toggle, risk shown with icon + text + colour (never colour alone), tables with headers for screen readers, reduced-motion support for the ticker.</p>
      </Panel>
    </>
  )
}
