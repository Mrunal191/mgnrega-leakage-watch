import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useLang } from './i18n.jsx'
import { inr, num } from './api.js'

export function Crumbs({ items }) {
  const { t } = useLang()
  return (
    <nav className="crumbs" aria-label="Breadcrumb">
      <Link to="/">{t('Home')}</Link>
      {items.map((it, i) => (
        <span key={i}><span className="sep">›</span>{it.to ? <Link to={it.to}>{it.label}</Link> : <span>{it.label}</span>}</span>
      ))}
    </nav>
  )
}

export function PageHead({ title, sub, children }) {
  return (
    <div className="pagehead">
      <h1>{title}{sub && <small>{sub}</small>}</h1>
      {children && <div className="actions">{children}</div>}
    </div>
  )
}

export function Panel({ title, meta, children, flush, id }) {
  return (
    <section className="panel" id={id}>
      {title && <header><h2>{title}</h2>{meta && <span className="meta">{meta}</span>}</header>}
      <div className={`body${flush ? ' flush' : ''}`}>{children}</div>
    </section>
  )
}

const ICON = { High: '▲', Medium: '◆', Low: '▼' }
export function RiskBadge({ band, score }) {
  const { t } = useLang()
  const b = band || 'Low'
  return <span className={`rb ${b}`} title={`Risk ${score ?? ''}`}><span aria-hidden>{ICON[b]}</span>{t(b)}{score != null && <span className="score">&nbsp;{Math.round(score)}</span>}</span>
}

export function Status({ s }) {
  return <span className={`status ${(s || '').split(' ')[0]}`}>{s}</span>
}

export function Loading({ what = 'Loading…' }) { return <div className="loading">{what}</div> }
export function ErrorBox({ error }) { return <div className="notice bad"><b>Could not load data.</b> {error}. Is the backend running on port 8000?</div> }
export function Empty({ children }) { return <div className="empty">{children}</div> }

/** Inline single-hue bar with its value printed (value never carried by colour alone). */
export function HBar({ value, max, label, hot }) {
  const w = Math.max(0, Math.min(100, (100 * (value || 0)) / (max || 1)))
  return (
    <div className="hbar">
      <div className="trk"><div className={`fill${hot ? ' hot' : ''}`} style={{ width: `${w}%` }} /></div>
      <span className="val">{label ?? value}</span>
    </div>
  )
}

/** Horizontal bar chart: one series, one hue, labelled, with hover tooltip. */
export function BarChart({ rows, fmt = v => v, max, unit, onClick }) {
  const [tip, setTip] = useState(null)
  const m = max ?? Math.max(1, ...rows.map(r => r.value))
  return (
    <div className="barchart" onMouseLeave={() => setTip(null)}>
      {rows.map(r => (
        <div className="row" key={r.label}
             onMouseMove={e => setTip({ x: e.clientX + 14, y: e.clientY + 12, r })}
             onClick={() => onClick && onClick(r)} style={{ cursor: onClick ? 'pointer' : 'default' }}>
          <span className="lab" title={r.label}>{r.label}</span>
          <div className="trk"><div className="fill" style={{ width: `${(100 * r.value) / m}%` }} /></div>
          <span className="v">{fmt(r.value)}</span>
        </div>
      ))}
      <div className="axis"><span /><span style={{ display: 'flex', justifyContent: 'space-between' }}><span>0</span><span>{fmt(m)}{unit ? ` ${unit}` : ''}</span></span><span /></div>
      {tip && <div className="tip" style={{ left: tip.x, top: tip.y }}><b>{tip.r.label}</b><br />{fmt(tip.r.value)}{tip.r.note ? <><br />{tip.r.note}</> : null}</div>}
    </div>
  )
}

export function Pager({ page, size, total, onPage }) {
  const pages = Math.max(1, Math.ceil(total / size))
  const near = [...new Set([1, page - 1, page, page + 1, pages])].filter(p => p >= 1 && p <= pages).sort((a, b) => a - b)
  return (
    <div className="pager">
      <span>Showing {num(Math.min(total, (page - 1) * size + 1))}–{num(Math.min(total, page * size))} of {num(total)} records</span>
      <div className="pg">
        <button disabled={page <= 1} onClick={() => onPage(page - 1)}>‹ Prev</button>
        {near.map(p => <button key={p} className={p === page ? 'cur' : ''} onClick={() => onPage(p)}>{p}</button>)}
        <button disabled={page >= pages} onClick={() => onPage(page + 1)}>Next ›</button>
      </div>
    </div>
  )
}

export function Reasons({ reasons }) {
  if (!reasons || !reasons.length) return <Empty>No red flags — record looks consistent with its peers.</Empty>
  return (
    <ul className="reasons">
      {reasons.map((r, i) => (
        <li key={i}>
          <span className={`why ${r.kind}`}>{r.kind === 'rule' ? '● Hard rule' : '○ Model'}</span>
          <span>{r.text}{r.pattern && <span className="pat">Pattern: {r.pattern}{r.weight != null ? ` · contribution ${r.weight.toFixed(3)}` : ''}</span>}</span>
        </li>
      ))}
    </ul>
  )
}

export function ReasonChips({ reasons, max = 2 }) {
  if (!reasons || !reasons.length) return <span className="chip">—</span>
  return <>{reasons.slice(0, max).map((r, i) => <span key={i} className={`chip ${r.kind}`} title={r.text}>{short(r.feature)}</span>)}{reasons.length > max && <span className="chip">+{reasons.length - max}</span>}</>
}

const SHORT = {
  overlap_weeks: '>6 days/week', duplicate_txns: 'Duplicate pay', acct_shared_cards: 'Shared account', foreign_acct_ratio: 'Diverted wages',
  aadhaar_unseeded: 'Aadhaar unseeded', batch_registration: 'Batch job card', hh_days: 'HH >100 days', total_days: 'High days',
  full_attendance_ratio: 'Always 6/6', n_mates: 'Many mates', productivity_ratio: 'Output vs labour', measured_vs_sanctioned: 'Over sanction',
  full_att_share: 'Uniform attendance', shared_acct_share: 'Shared-acct wages', overlap_share: 'Double-booked crew', pd_per_week: 'High pd/week',
}
export const short = f => SHORT[f] || f

export function Money({ v }) { return <span title={`₹${num(v)}`}>{inr(v)}</span> }

export function Download({ kind, label = 'Download CSV' }) {
  const { t } = useLang()
  return <a className="btn ghost sm" href={`/api/export/${kind}.csv`}>⭳ {t(label)}</a>
}
