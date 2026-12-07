import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { inr, useApi } from '../api.js'
import { useLang } from '../i18n.jsx'
import { Crumbs, ErrorBox, Loading, PageHead, Panel, RiskBadge } from '../ui.jsx'
import AskButton from '../components/AskButton.jsx'

const W = 900, H = 520, PAD = 40

function Node({ n, x, y, hl, onEnter, onLeave, onClick }) {
  const common = { onMouseEnter: onEnter, onMouseLeave: onLeave, onClick, opacity: hl === false ? 0.25 : 1 }
  if (n.kind === 'mate') return <g {...common}><rect x={x - 13} y={y - 13} width={26} height={26} fill="#0b2a5b" /><text x={x} y={y + 26} textAnchor="middle" style={{ fontWeight: 700 }}>{n.label}</text></g>
  if (n.kind === 'account') return <g {...common}><polygon points={`${x},${y - 13} ${x + 13},${y} ${x},${y + 13} ${x - 13},${y}`} fill={n.shared ? '#d9640b' : '#8b97ad'} /></g>
  return <g {...common}><circle cx={x} cy={y} r={n.flagged ? 8 : 6} fill={n.flagged ? '#b3261e' : '#6f87b8'} /></g>
}

export default function RingDetail() {
  const { id } = useParams()
  const { t } = useLang()
  const nav = useNavigate()
  const { data, error, loading } = useApi(`/rings/${id}`)
  const [hover, setHover] = useState(null)
  const [tip, setTip] = useState(null)
  const pos = useMemo(() => {
    if (!data) return {}
    return Object.fromEntries(data.nodes.map(n => [n.node, [PAD + n.x * (W - 2 * PAD), PAD + n.y * (H - 2 * PAD)]]))
  }, [data])
  const neighbours = useMemo(() => {
    if (!data || !hover) return null
    const s = new Set([hover])
    data.edges.forEach(e => { if (e.source === hover) s.add(e.target); if (e.target === hover) s.add(e.source) })
    return s
  }, [data, hover])
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  const r = data.ring
  const workers = data.nodes.filter(n => n.kind === 'worker').sort((a, b) => (b.risk || 0) - (a.risk || 0))
  const accounts = data.nodes.filter(n => n.kind === 'account')
  const go = n => n.kind === 'worker' ? nav(`/workers/${n.label}`) : null

  return (
    <>
      <Crumbs items={[{ label: t('Collusion Rings'), to: '/rings' }, { label: r.ring_id }]} />
      <PageHead title={`Collusion ring ${r.ring_id}`} sub={`${r.panchayat} GP · ${r.block}, ${r.district} · lead mate ${r.lead_mate_name} (${r.lead_mate})`}>
        <RiskBadge band={r.score >= 80 ? 'High' : 'Medium'} score={r.score} />
        <AskButton q={`Summarise collusion ring ${r.ring_id} and suggest how to verify it.`} />
      </PageHead>
      <div className="glance">
        <div className="cell warn"><div className="k">Ring score</div><div className="v">{r.score}</div><div className="s">of 100</div></div>
        <div className="cell"><div className="k">Workers</div><div className="v">{r.n_workers}</div><div className="s">avg risk {r.avg_worker_risk}</div></div>
        <div className="cell warn"><div className="k">Shared accounts</div><div className="v">{r.n_shared_accounts}</div><div className="s">used by 2+ job cards</div></div>
        <div className="cell"><div className="k">Mates involved</div><div className="v">{r.n_mates}</div><div className="s">{Math.round(r.mate_concentration * 100)}% under lead mate</div></div>
        <div className="cell warn"><div className="k">Under review</div><div className="v">{inr(r.amount_under_review)}</div><div className="s">wages of ring workers</div></div>
        <div className="cell"><div className="k">Graph density</div><div className="v">{r.density}</div><div className="s">edges / possible</div></div>
      </div>
      <Panel title="Network graph" meta="hover a node to isolate its links · click a worker to open the profile" flush>
        <div className="graph" onMouseLeave={() => { setHover(null); setTip(null) }}>
          <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Network of ${r.n_workers} workers, ${accounts.length} accounts and ${r.n_mates} mates`}>
            {data.edges.map((e, i) => {
              const a = pos[e.source], b = pos[e.target]
              if (!a || !b) return null
              const on = !neighbours || (neighbours.has(e.source) && neighbours.has(e.target))
              return <line key={i} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} className={e.kind === 'paid_to' ? 'paid' : ''} strokeOpacity={on ? 0.85 : 0.08} strokeWidth={e.kind === 'mustered_by' ? Math.min(3, 0.6 + e.weight / 4) : undefined} />
            })}
            {data.nodes.map(n => (
              <Node key={n.node} n={n} x={pos[n.node][0]} y={pos[n.node][1]} hl={neighbours ? neighbours.has(n.node) : null}
                    onEnter={ev => { setHover(n.node); setTip({ x: ev.clientX + 14, y: ev.clientY + 12, n }) }}
                    onLeave={() => setTip(null)} onClick={() => go(n)} />
            ))}
          </svg>
          {tip && <div className="tip" style={{ left: tip.x, top: tip.y }}>
            <b>{tip.n.kind === 'worker' ? `${tip.n.name || ''} (${tip.n.label})` : tip.n.kind === 'mate' ? `Mate ${tip.n.label}` : `Account ${tip.n.label}`}</b><br />
            {tip.n.kind === 'worker' && <>Risk {Math.round(tip.n.risk)} · {tip.n.flagged ? 'flagged' : 'not flagged'}<br />{tip.n.job_card_no}</>}
            {tip.n.kind === 'account' && (tip.n.shared ? 'Shared across job cards' : 'Single job card')}
          </div>}
          <div className="legend" style={{ padding: '10px 14px' }}>
            <span><i style={{ background: '#0b2a5b' }} />Mate</span>
            <span><i style={{ background: '#d9640b', transform: 'rotate(45deg)' }} />Shared bank account</span>
            <span><i style={{ background: '#8b97ad', transform: 'rotate(45deg)' }} />Other account</span>
            <span><i style={{ background: '#b3261e', borderRadius: '50%' }} />Flagged worker</span>
            <span><i style={{ background: '#d9640b', height: 2 }} />wages credited</span>
            <span><i style={{ background: '#9aa7bf', height: 2 }} />on mate's muster roll</span>
          </div>
        </div>
      </Panel>
      <div className="grid g2">
        <Panel title={`Workers in ring (${workers.length})`} flush>
          <div style={{ maxHeight: 420, overflowY: 'auto' }}><table className="rpt">
            <thead><tr><th>Worker</th><th>Job card</th><th>Risk</th></tr></thead>
            <tbody>{workers.map(w => <tr key={w.node}><td><Link to={`/workers/${w.label}`}>{w.name || w.label}</Link><br /><small className="mono">{w.label}</small></td><td className="mono">{w.job_card_no}</td><td><RiskBadge band={w.flagged ? 'High' : 'Medium'} score={w.risk} /></td></tr>)}</tbody>
          </table></div>
        </Panel>
        <Panel title="Verification checklist for the field team">
          <ol style={{ margin: 0, paddingLeft: 20, fontSize: 13.5, lineHeight: 1.7 }}>
            <li>Physically verify each ring worker at the address on the job card; record who cannot be traced.</li>
            <li>Ask the bank branch for the KYC holder of each shared account ({accounts.filter(a => a.shared).map(a => a.label).join(', ') || '—'}).</li>
            <li>Compare the mate's muster rolls with NMMS geotagged attendance photos for the same dates.</li>
            <li>Re-measure works supervised by mate {r.lead_mate_name} with the Technical Assistant.</li>
            <li>Present findings in the Gram Sabha social audit before any recovery action.</li>
          </ol>
        </Panel>
      </div>
    </>
  )
}
