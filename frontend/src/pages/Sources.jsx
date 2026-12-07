import { useApi } from '../api.js'
import { useLang } from '../i18n.jsx'
import { Crumbs, ErrorBox, Loading, PageHead, Panel } from '../ui.jsx'

export default function Sources() {
  const { t } = useLang()
  const { data, error, loading } = useApi('/sources')
  const meta = useApi('/meta')
  return (
    <>
      <Crumbs items={[{ label: t('Data Sources') }]} />
      <PageHead title={t('Data Sources')} sub="Where the data comes from, and how to load real MGNREGA MIS reports." />
      <div className="grid g2">
        <Panel title="1 · Record-level dataset (current analysis)">
          {meta.data && <div className="kv">
            <div>Dataset</div><div><b>{meta.data.dataset === 'synthetic' ? 'Synthetic demonstration data' : 'Imported'}</b></div>
            <div>Financial year</div><div>{meta.data.financial_year}</div>
            <div>Last run</div><div>{meta.data.run_at.replace('T', ' ')} ({meta.data.seconds}s)</div>
            <div>Random seed</div><div>{meta.data.seed}</div>
            <div>Wage rate used</div><div>₹{meta.data.wage_rate}/day (illustrative)</div>
            <div>Records</div><div>{meta.data.totals.households.toLocaleString('en-IN')} job cards · {meta.data.totals.workers.toLocaleString('en-IN')} workers · {meta.data.totals.works} works · {meta.data.totals.payments.toLocaleString('en-IN')} payments</div>
          </div>}
          <p style={{ fontSize: 13 }}>Real individual-level muster rolls are published on the MGNREGA MIS per panchayat, but there is no fraud label. The synthetic generator reproduces the same record chain (job card → worker → muster roll → payment; work → measurement) and plants the leakage patterns documented by CAG audits, so detection accuracy can be measured.</p>
          <p style={{ fontSize: 13, margin: 0 }}>Regenerate: <span className="mono">python -m app.pipeline.run --seed 7</span></p>
        </Panel>
        <Panel title="2 · Real MIS reports (aggregate, panchayat-level)">
          <ol style={{ fontSize: 13, paddingLeft: 18, margin: 0, lineHeight: 1.7 }}>
            <li>Open the MGNREGA MIS (<a href="https://nrega.dord.gov.in/" target="_blank" rel="noreferrer">nrega.dord.gov.in</a> → Reports) and choose a panchayat-wise report (employment provided, payment timeliness, works status).</li>
            <li>Select state → district → block and use the page's Excel / print export.</li>
            <li>Save the file into <span className="mono">backend/data/raw/</span>.</li>
            <li>Run <span className="mono">python -m app.data.mis_import data/raw/&lt;file&gt;</span>. Columns are matched by keyword; an Isolation Forest ranks unusual panchayats.</li>
          </ol>
          <p style={{ fontSize: 13 }}>Automatic scraping: <span className="mono">python -m app.data.scraper</span> tries the public report pages politely and caches what it gets. Many MIS pages need browser form post-backs, so the manual export is the reliable route.</p>
        </Panel>
      </div>
      {loading && <Loading />}
      {error && <ErrorBox error={error} />}
      {data && (
        <>
          <Panel title="Scraper log (latest attempts)" flush>
            {data.scrape_log.length === 0 ? <div className="empty">Scraper has not been run yet.</div> : (
              <table className="rpt"><thead><tr><th>When</th><th>URL</th><th>Result</th><th className="n">Tables</th><th>Note</th></tr></thead>
                <tbody>{data.scrape_log.map((s, i) => <tr key={i}><td>{s.at.replace('T', ' ')}</td><td className="mono" style={{ wordBreak: 'break-all' }}>{s.url}</td><td>{s.ok ? 'Downloaded' : 'Failed'}{s.status ? ` (HTTP ${s.status})` : ''}</td><td className="n">{s.tables}</td><td><small>{s.error}</small></td></tr>)}</tbody></table>)}
          </Panel>
          <Panel title="Imported MIS units — ranked by anomaly" flush>
            {!data.has_mis_scores ? <div className="empty">No MIS report imported yet. Follow step 2 above.</div> : (
              <div className="tbl-wrap"><table className="rpt">
                <thead><tr><th>Unit</th>{Object.keys(data.mis_scores[0]).filter(k => !['unit', 'anomaly', 'risk', 'top_reasons', 'level', 'source_file'].includes(k)).map(k => <th key={k} className="n">{k}</th>)}<th className="n">Risk</th><th>Why unusual</th></tr></thead>
                <tbody>{data.mis_scores.map((r, i) => <tr key={i}><td>{r.unit}</td>{Object.keys(r).filter(k => !['unit', 'anomaly', 'risk', 'top_reasons', 'level', 'source_file'].includes(k)).map(k => <td key={k} className="n">{r[k] == null ? '—' : Number(r[k]).toFixed(1)}</td>)}<td className="n score">{r.risk}</td><td><small>{r.top_reasons}</small></td></tr>)}</tbody>
              </table></div>)}
          </Panel>
        </>
      )}
    </>
  )
}
