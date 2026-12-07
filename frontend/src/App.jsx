import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { Link, NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { api, useApi } from './api.js'
import { useLang } from './i18n.jsx'
import Chat from './components/Chat.jsx'
import Home from './pages/Home.jsx'
import Area from './pages/Area.jsx'
import Workers from './pages/Workers.jsx'
import WorkerDetail from './pages/WorkerDetail.jsx'
import Works from './pages/Works.jsx'
import WorkDetail from './pages/WorkDetail.jsx'
import Rings from './pages/Rings.jsx'
import RingDetail from './pages/RingDetail.jsx'
import Cases from './pages/Cases.jsx'
import Reports from './pages/Reports.jsx'
import Method from './pages/Method.jsx'
import Sources from './pages/Sources.jsx'
import Login from './pages/Login.jsx'
import RealData from './pages/RealData.jsx'

const AuthCtx = createContext(null)
export const useAuth = () => useContext(AuthCtx)

function Emblem({ size = 58 }) {
  // Original project mark (NOT the State Emblem of India): spade + wheat ring + chakra-like spokes.
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden>
      <circle cx="32" cy="32" r="30" fill="#0b2a5b" />
      <circle cx="32" cy="32" r="25" fill="none" stroke="#ff9933" strokeWidth="2.5" />
      {Array.from({ length: 24 }).map((_, i) => {
        const a = (i * Math.PI * 2) / 24
        return <line key={i} x1={32 + 25 * Math.cos(a)} y1={32 + 25 * Math.sin(a)} x2={32 + 28.5 * Math.cos(a)} y2={32 + 28.5 * Math.sin(a)} stroke="#ff9933" strokeWidth="1.2" />
      })}
      <path d="M32 13 v22" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" />
      <path d="M23.5 35 h17 l-2.8 12.5 q-5.7 3.5 -11.4 0 z" fill="#fff" />
      <path d="M17 44 q4-9 2-17 M47 44 q-4-9 -2-17" stroke="#138808" strokeWidth="2.4" fill="none" strokeLinecap="round" />
      <circle cx="32" cy="41" r="2.2" fill="#000080" />
    </svg>
  )
}

function SearchBox() {
  const { t } = useLang()
  const [q, setQ] = useState('')
  const [res, setRes] = useState(null)
  const nav = useNavigate()
  const box = useRef()
  useEffect(() => {
    if (q.trim().length < 2) { setRes(null); return }
    const id = setTimeout(() => api(`/search?q=${encodeURIComponent(q.trim())}`).then(setRes).catch(() => setRes(null)), 220)
    return () => clearTimeout(id)
  }, [q])
  useEffect(() => {
    const close = e => { if (box.current && !box.current.contains(e.target)) setRes(null) }
    document.addEventListener('click', close)
    return () => document.removeEventListener('click', close)
  }, [])
  const go = to => { setRes(null); setQ(''); nav(to) }
  const any = res && (res.workers.length || res.works.length || res.panchayats.length)
  return (
    <form className="searchbox" ref={box} role="search" onSubmit={e => { e.preventDefault(); if (q.trim()) go(`/workers?q=${encodeURIComponent(q.trim())}`) }}>
      <label className="sr-only" htmlFor="gs">{t('Search worker, job card, work or panchayat')}</label>
      <input id="gs" value={q} onChange={e => setQ(e.target.value)} placeholder={t('Search worker, job card, work or panchayat')} autoComplete="off" />
      <button className="go" aria-label="Search">⌕</button>
      {res && (
        <div className="search-pop">
          {!any && <div className="empty">No match for “{q}”.</div>}
          {res.panchayats.length > 0 && <h5>Gram Panchayats</h5>}
          {res.panchayats.map(r => <a key={r.id} onClick={() => go(`/area/gp/${r.id}`)} href="#"><span>{r.name}<br /><small>{r.sub}</small></span><small>{r.risk}% exp.</small></a>)}
          {res.workers.length > 0 && <h5>Workers</h5>}
          {res.workers.map(r => <a key={r.id} onClick={e => { e.preventDefault(); go(`/workers/${r.id}`) }} href="#"><span>{r.name} <span className="mono">{r.id}</span><br /><small>{r.sub}</small></span><small>risk {Math.round(r.risk)}</small></a>)}
          {res.works.length > 0 && <h5>Works</h5>}
          {res.works.map(r => <a key={r.id} onClick={e => { e.preventDefault(); go(`/works/${r.id}`) }} href="#"><span>{r.name}<br /><small className="mono">{r.id}</small></span><small>risk {Math.round(r.risk)}</small></a>)}
        </div>
      )}
    </form>
  )
}

function Ticker() {
  const { t } = useLang()
  const { data } = useApi('/overview')
  const [paused, setPaused] = useState(false)
  if (!data) return null
  const items = [
    `Analysis refreshed ${data.meta.run_at.replace('T', ' ')} — ${data.meta.totals.flagged_workers.toLocaleString('en-IN')} workers flagged for field verification`,
    ...data.rings.slice(0, 3).map(r => `Collusion ring ${r.ring_id} (score ${r.score}) detected in ${r.panchayat}, ${r.district} — ${r.n_workers} workers linked`),
    ...data.top_panchayats.slice(0, 3).map(g => `${g.panchayat} GP (${g.block}) shows ${g.exposure_pct}% leakage exposure`),
    'Reminder: a flag is a lead for verification, not proof of wrongdoing',
  ]
  return (
    <div className="ticker" aria-label={t("What's New")}>
      <div className="wrap">
        <span className="lbl">{t("What's New")}</span>
        <div className="track"><div className="move" style={{ animationPlayState: paused ? 'paused' : 'running' }}>{items.map((s, i) => <span key={i}>{s}</span>)}</div></div>
        <button className="pause" onClick={() => setPaused(p => !p)} aria-label={paused ? 'Play ticker' : 'Pause ticker'}>{paused ? '▶' : '❚❚'}</button>
      </div>
    </div>
  )
}

const NAV = [
  ['/', 'Home'], ['/area', 'Area Drill-down'], ['/workers', 'Workers Register'], ['/works', 'Works & Measurement'],
  ['/rings', 'Collusion Rings'], ['/real', 'Real Data — India'], ['/cases', 'Audit Cases'], ['/reports', 'Reports'], ['/method', 'Methodology'], ['/sources', 'Data Sources'],
]

export default function App() {
  const { t, lang, setLang } = useLang()
  const [user, setUser] = useState(() => { try { return JSON.parse(localStorage.getItem('mw_user')) } catch { return null } })
  const [fs, setFs] = useState(15)
  const [contrast, setContrast] = useState(false)
  const [menu, setMenu] = useState(false)
  const loc = useLocation()
  const health = useApi('/health')
  useEffect(() => { document.documentElement.style.fontSize = `${fs}px` }, [fs])
  useEffect(() => { document.documentElement.dataset.contrast = contrast ? 'high' : '' }, [contrast])
  useEffect(() => { document.documentElement.lang = lang; setMenu(false); window.scrollTo(0, 0) }, [lang, loc.pathname])

  const login = u => { setUser(u); try { localStorage.setItem('mw_user', JSON.stringify(u)); localStorage.setItem('mw_token', u.token) } catch { /* ignore */ } }
  const logout = () => { setUser(null); try { localStorage.removeItem('mw_user'); localStorage.removeItem('mw_token') } catch { /* ignore */ } }

  return (
    <AuthCtx.Provider value={{ user, login, logout }}>
      <a className="skip" href="#main">{t('Skip to main content')}</a>
      <div className="tricolour" />
      <div className="utility">
        <div className="wrap">
          <div className="gov"><span>🇮🇳</span><b>Rural Development · MGNREGA Audit Analytics</b><span className="sep">|</span><span>Academic prototype</span></div>
          <div className="tools">
            <a href="#main">{t('Skip to main content')}</a><span className="sep">|</span>
            <Link to="/method#accessibility">{t('Screen Reader Access')}</Link><span className="sep">|</span>
            <span className="fs" role="group" aria-label="Text size">
              <button onClick={() => setFs(f => Math.max(13, f - 1))} aria-label="Decrease text size">A-</button>
              <button onClick={() => setFs(15)} aria-label="Default text size">A</button>
              <button onClick={() => setFs(f => Math.min(19, f + 1))} aria-label="Increase text size">A+</button>
            </span>
            <button onClick={() => setContrast(c => !c)} aria-pressed={contrast} title="High contrast">◐</button>
            <button className="lang" onClick={() => setLang(lang === 'en' ? 'hi' : 'en')}>{lang === 'en' ? 'हिन्दी' : 'English'}</button>
          </div>
        </div>
      </div>
      <header className="masthead">
        <div className="wrap">
          <Link to="/" className="brand">
            <Emblem />
            <span>
              <span className="hi">मनरेगा रिसाव निगरानी</span>
              <span className="en" style={{ display: 'block' }}>MGNREGA Leakage Watch</span>
              <span className="sub">{t('Audit Analytics Portal for Programme Officers')}</span>
            </span>
          </Link>
          <div className="mast-right">
            <SearchBox />
            {user
              ? <div className="officer"><span className="av">{user.username[0].toUpperCase()}</span><span><b>{user.username}</b><br /><small>{user.role}</small></span><button className="btn ghost sm" onClick={logout}>{t('Logout')}</button></div>
              : <Link className="btn sm" to="/login">🔒 {t('Officer Login')}</Link>}
            <span className="disclaim-badge" title="This is a student project. It is not affiliated with or endorsed by the Government of India.">Not an official GoI site</span>
          </div>
        </div>
      </header>
      <nav className="mainnav" aria-label="Main">
        <div className="wrap">
          <button className="menu-toggle" onClick={() => setMenu(m => !m)} aria-expanded={menu}>☰ Menu</button>
          <div className={`links${menu ? ' open' : ''}`} style={{ display: menu ? undefined : undefined }}>
            <div style={{ display: 'flex', flexWrap: 'wrap' }}>
              {NAV.map(([to, label]) => (
                <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => isActive ? 'active' : ''}>
                  {to === '/' && <span className="home-ico" aria-hidden>⌂</span>}{t(label)}
                </NavLink>
              ))}
            </div>
          </div>
        </div>
      </nav>
      <Ticker />
      <main id="main" className="wrap" tabIndex={-1}>
        {health.data && !health.data.has_data && <div className="notice bad">No analysis has been run yet. In the backend folder run <span className="mono">python -m app.pipeline.run</span>.</div>}
        {health.error && <div className="notice bad">Backend not reachable. Start it with <span className="mono">uvicorn app.main:app --port 8000</span> in the backend folder.</div>}
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/area" element={<Area />} />
          <Route path="/area/:level/:id" element={<Area />} />
          <Route path="/workers" element={<Workers />} />
          <Route path="/workers/:id" element={<WorkerDetail />} />
          <Route path="/works" element={<Works />} />
          <Route path="/works/:id" element={<WorkDetail />} />
          <Route path="/rings" element={<Rings />} />
          <Route path="/rings/:id" element={<RingDetail />} />
          <Route path="/cases" element={<Cases />} />
          <Route path="/reports" element={<Reports />} />
          <Route path="/method" element={<Method />} />
          <Route path="/sources" element={<Sources />} />
          <Route path="/login" element={<Login />} />
          <Route path="/real" element={<RealData />} />
          <Route path="/real/:lgd" element={<RealData />} />
          <Route path="*" element={<div className="notice">Page not found. <Link to="/">Go to Home</Link></div>} />
        </Routes>
      </main>
      <footer className="site">
        <div className="wrap cols">
          <div>
            <h4>About this portal</h4>
            <p style={{ margin: 0 }}>MGNREGA Leakage Watch is a final-year academic project that applies anomaly detection, network analysis and explainable risk scoring to the MGNREGA record chain — job cards, muster rolls, measurements and wage payments — to help auditors prioritise field verification.</p>
          </div>
          <div><h4>{t('Quick Links')}</h4><Link to="/area">Area drill-down</Link><Link to="/workers?flagged=true">Flagged workers</Link><Link to="/rings">Collusion rings</Link><Link to="/cases">Audit case queue</Link></div>
          <div><h4>Reference</h4><a href="https://nrega.dord.gov.in/" target="_blank" rel="noreferrer">MGNREGA (official) ↗</a><a href="https://rural.gov.in/" target="_blank" rel="noreferrer">Ministry of Rural Development ↗</a><a href="https://cag.gov.in/" target="_blank" rel="noreferrer">CAG of India ↗</a><Link to="/method">Methodology</Link></div>
          <div><h4>{t('Disclaimer')}</h4><p style={{ margin: 0 }}>Not an official Government website. Record-level pages use a synthetic demonstration dataset (fictional people and places); the Real Data section uses official district aggregates. Risk flags are leads for verification, not findings of fraud.</p></div>
        </div>
        <div className="bottom wrap">
          <span>© {new Date().getFullYear()} MGNREGA Leakage Watch — Final Year Project</span>
          <span>{t('Last updated')}: {health.data ? new Date().toLocaleDateString('en-IN') : '—'} · Best viewed at 1280×800 · WCAG-minded design</span>
        </div>
      </footer>
      <Chat />
    </AuthCtx.Provider>
  )
}
