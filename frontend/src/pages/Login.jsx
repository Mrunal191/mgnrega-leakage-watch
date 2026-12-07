import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, useApi } from '../api.js'
import { useAuth } from '../App.jsx'
import { useLang } from '../i18n.jsx'
import { Crumbs, PageHead, Panel } from '../ui.jsx'

const newCode = () => Math.random().toString(36).slice(2, 7).toUpperCase().replace(/[0O1IL]/g, 'X')

export default function Login() {
  const { t } = useLang()
  const { login, user } = useAuth()
  const nav = useNavigate()
  const [u, setU] = useState('')
  const [p, setP] = useState('')
  const [cap, setCap] = useState('')
  const [seed, setSeed] = useState(0)
  const code = useMemo(newCode, [seed])
  const [err, setErr] = useState(null)
  const health = useApi('/health')
  const submit = async e => {
    e.preventDefault(); setErr(null)
    if (cap.trim().toUpperCase() !== code) { setErr('Security code does not match.'); setSeed(s => s + 1); setCap(''); return }
    try { login(await api('/login', { method: 'POST', body: JSON.stringify({ username: u, password: p }) })); nav('/cases') }
    catch (e2) { setErr(e2.message); setSeed(s => s + 1); setCap('') }
  }
  return (
    <>
      <Crumbs items={[{ label: t('Officer Login') }]} />
      <PageHead title={t('Officer Login')} sub="Programme Officers / auditors log in to act on audit cases." />
      {user ? <div className="notice info">You are logged in as <b>{user.username}</b>.</div> : (
        <div className="login-card">
          <Panel title="Sign in">
            <form onSubmit={submit} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <label className="field">User ID<input value={u} onChange={e => setU(e.target.value)} autoComplete="username" required /></label>
              <label className="field">Password<input type="password" value={p} onChange={e => setP(e.target.value)} autoComplete="current-password" required /></label>
              <div className="captcha"><span className="code" aria-label={`Security code ${code.split('').join(' ')}`}>{code}</span><button type="button" className="btn ghost sm" onClick={() => setSeed(s => s + 1)}>↻</button></div>
              <label className="field">Enter security code<input value={cap} onChange={e => setCap(e.target.value)} required /></label>
              {err && <div className="notice bad" style={{ margin: 0 }}>{err}</div>}
              <button className="btn">Login</button>
              {health.data?.demo_login && <p style={{ fontSize: 12, color: 'var(--muted)', margin: 0 }}>Demo credentials: <span className="mono">officer</span> / <span className="mono">audit@123</span> (change via <span className="mono">MW_ADMIN_PASSWORD</span>).</p>}
            </form>
          </Panel>
        </div>
      )}
    </>
  )
}
