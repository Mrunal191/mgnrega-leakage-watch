import { Link } from 'react-router-dom'
import { inr, useApi } from '../api.js'
import { useLang } from '../i18n.jsx'
import { Crumbs, Download, Empty, ErrorBox, HBar, Loading, PageHead, Panel } from '../ui.jsx'

export default function Rings() {
  const { t } = useLang()
  const { data, error, loading } = useApi('/rings')
  return (
    <>
      <Crumbs items={[{ label: t('Collusion Rings') }]} />
      <PageHead title={t('Collusion Rings')} sub="Clusters where flagged workers share bank accounts and sit under the same mate — found with graph community detection (NetworkX, Louvain).">
        <Download kind="rings" />
      </PageHead>
      <div className="notice info">
        <b>How a ring is found.</b> Workers, bank accounts and mates become nodes in a graph; wages link a worker to an account, muster rolls link a worker to a mate.
        Within the sub-graph of flagged workers, Louvain community detection groups tightly linked nodes. A group is reported only if it has at least one account shared across job cards
        (money flows together). Ring score = 45% average worker risk + 30% shared accounts + 25% concentration under one mate.
      </div>
      {loading && <Loading />}
      {error && <ErrorBox error={error} />}
      {data && (data.length === 0 ? <Empty>No rings detected.</Empty> : (
        <Panel title={`${data.length} ring(s) detected`} flush>
          <div className="tbl-wrap"><table className="rpt">
            <thead><tr><th className="sno">Rank</th><th>Ring</th><th>Gram Panchayat</th><th>Lead mate</th><th className="n">Workers</th><th className="n">Shared a/cs</th><th style={{ minWidth: 150 }}>Mate concentration</th><th className="n">Avg worker risk</th><th className="n">Under review</th><th style={{ minWidth: 150 }}>Ring score</th></tr></thead>
            <tbody>{data.map((r, i) => (
              <tr key={r.ring_id}>
                <td className="sno">{i + 1}</td>
                <td><Link to={`/rings/${r.ring_id}`}><b className="mono">{r.ring_id}</b></Link></td>
                <td><Link to={`/area/gp/${r.gp_id}`}>{r.panchayat}</Link><br /><small>{r.block}, {r.district}</small></td>
                <td>{r.lead_mate_name}<br /><small className="mono">{r.lead_mate}</small></td>
                <td className="n">{r.n_workers}</td><td className="n">{r.n_shared_accounts}</td>
                <td><HBar value={r.mate_concentration * 100} max={100} label={`${Math.round(r.mate_concentration * 100)}%`} /></td>
                <td className="n">{r.avg_worker_risk}</td><td className="n">{inr(r.amount_under_review)}</td>
                <td><HBar value={r.score} max={100} label={r.score} hot={r.score >= 80} /></td>
              </tr>))}</tbody>
          </table></div>
        </Panel>
      ))}
    </>
  )
}
