import { useLang } from '../i18n.jsx'
import { Crumbs, PageHead, Panel } from '../ui.jsx'

const REPORTS = [
  ['R-1', 'flagged-workers', 'Flagged workers with reasons', 'All workers flagged by the model or a hard rule, with plain-language reasons, risk score and amount under review. For field verification teams.'],
  ['R-2', 'flagged-works', 'Works with measurement mismatch', 'Works where measured output and paid labour disagree, or measurement exceeds sanction. For Technical Assistants to re-measure.'],
  ['R-3', 'panchayat-risk', 'Gram Panchayat-wise leakage exposure', 'Expenditure, amount under review, exposure %, flagged counts, rings and payment-delay statistics per GP.'],
  ['R-4', 'rings', 'Collusion ring register', 'Every detected ring with lead mate, shared accounts, concentration and score.'],
  ['R-5', 'cases', 'Audit case register', 'All audit cases with current status, officer remarks and assignment.'],
]

export default function Reports() {
  const { t } = useLang()
  return (
    <>
      <Crumbs items={[{ label: t('Reports') }]} />
      <PageHead title={t('Reports')} sub="Standard report formats (CSV, opens in Excel). Generated live from the latest analysis run.">
        <button className="btn ghost sm" onClick={() => window.print()}>🖨 Print this page</button>
      </PageHead>
      <Panel title="Report catalogue" flush>
        <table className="rpt">
          <thead><tr><th className="sno">Code</th><th>Report</th><th>Description</th><th>Format</th><th /></tr></thead>
          <tbody>{REPORTS.map(([code, kind, name, desc]) => (
            <tr key={kind}><td className="sno mono">{code}</td><td><b>{name}</b></td><td>{desc}</td><td>CSV</td><td><a className="btn sm" href={`/api/export/${kind}.csv`}>⭳ Download</a></td></tr>
          ))}</tbody>
        </table>
      </Panel>
      <div className="notice">Reports contain names and bank account numbers. In a real deployment these must be handled under the applicable data-protection rules and shared only with authorised officers. All data in this demonstration is fictional.</div>
    </>
  )
}
