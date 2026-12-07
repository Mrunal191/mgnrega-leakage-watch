import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, useApi } from '../api.js'
import { useLang } from '../i18n.jsx'

const SRC_LINK = { worker: id => `/workers/${id}`, work: id => `/works/${id}`, ring: id => `/rings/${id}`, district: id => `/area/district/${id}`, block: id => `/area/block/${id}`, panchayat: id => `/area/gp/${id}`, real: id => `/real/${id}`, page: id => id }

const WELCOME = {
  en: 'Namaste! I am Sahayak, your audit assistant. Ask me about risky panchayats, a worker or work ID, collusion rings, the case queue, or MGNREGA rules. I answer from the analysis data and show my sources.',
  hi: 'नमस्ते! मैं सहायक हूँ। जोखिम वाली पंचायतें, किसी श्रमिक/कार्य की आईडी, साठगांठ नेटवर्क, ऑडिट प्रकरण या मनरेगा नियमों के बारे में पूछें।',
}

export default function Chat() {
  const { lang, t } = useLang()
  const health = useApi('/health')
  const llmOk = health.data?.llm?.available
  const [open, setOpen] = useState(false)
  const [useAI, setUseAI] = useState(true)
  const [msgs, setMsgs] = useState([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [sugg, setSugg] = useState(['Which panchayats have the highest leakage exposure?', 'Show the collusion rings', 'How are risk scores calculated?', 'What is the rule on wage payment delays?'])
  const end = useRef()
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth' }) }, [msgs, open])
  useEffect(() => {
    const h = e => { setOpen(true); send(e.detail) }
    window.addEventListener('sahayak:ask', h)
    return () => window.removeEventListener('sahayak:ask', h)
  })

  const update = (id, patch) => setMsgs(ms => ms.map(m => (m.id === id ? { ...m, ...patch } : m)))

  async function send(text) {
    const q = (text ?? input).trim()
    if (!q || busy) return
    setInput('')
    const history = msgs.flatMap(m => (m.role === 'user' ? [{ role: 'user', content: m.text }] : m.ai ? [{ role: 'assistant', content: m.ai }] : []))
    const id = Date.now()
    setMsgs(ms => [...ms, { id: id - 1, role: 'user', text: q }, { id, role: 'bot', text: '', loading: true }])
    setBusy(true)
    try {
      // 1) instant, data-grounded answer
      const r = await api('/chat', { method: 'POST', body: JSON.stringify({ message: q, history, lang, use_llm: false }) })
      update(id, { text: r.answer, sources: r.sources, loading: false })
      if (r.suggestions) setSugg(r.suggestions)
      // 2) optional: local LLM rewrites it in natural language (streamed)
      if (useAI && llmOk) {
        update(id, { ai: '', aiLoading: true })
        const res = await fetch('/api/chat/stream', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ message: q, history, lang }) })
        if (!res.ok || !res.body) throw new Error('AI stream unavailable')
        const reader = res.body.getReader(); const dec = new TextDecoder(); let acc = ''
        for (;;) {
          const { value, done } = await reader.read()
          if (done) break
          acc += dec.decode(value, { stream: true })
          update(id, { ai: acc, aiLoading: false })
        }
        update(id, { aiLoading: false })
      }
    } catch (e) {
      update(id, { loading: false, aiLoading: false, error: e.message })
    }
    setBusy(false)
  }

  if (!open) return (
    <button className="sahayak-fab" onClick={() => setOpen(true)} aria-label="Open Sahayak assistant">
      <span className="face" aria-hidden>🙏</span><span>{t('Ask Sahayak')}<small>AI audit assistant · सहायक</small></span>
    </button>
  )

  return (
    <aside className="chat" role="dialog" aria-label="Sahayak assistant">
      <div className="hd">
        <span className="face" aria-hidden>🙏</span>
        <span><b>Sahayak · सहायक</b><small>{llmOk ? `Local AI on (${health.data.llm.model})` : 'Data mode (local AI offline)'}</small></span>
        <label style={{ marginLeft: 'auto' }} title="Rewrite answers with the local language model (slower)"><input type="checkbox" checked={useAI && !!llmOk} disabled={!llmOk} onChange={e => setUseAI(e.target.checked)} /> AI</label>
        <button className="x" onClick={() => setOpen(false)} aria-label="Close">✕</button>
      </div>
      <div className="msgs" aria-live="polite">
        <div className="m bot"><span className="tag data">Sahayak</span><br />{WELCOME[lang] || WELCOME.en}</div>
        {msgs.map(m => m.role === 'user' ? <div key={m.id} className="m user">{m.text}</div> : (
          <div key={m.id} className="m bot">
            {m.loading ? <span className="typing"><i /><i /><i /></span> : <>
              <span className="tag data">From the data</span><br />{m.text}
              {m.sources?.length > 0 && <div className="srcs">{m.sources.map((s, i) => <Link key={i} to={SRC_LINK[s.type]?.(s.id) || '/'} onClick={() => window.innerWidth < 700 && setOpen(false)}>↗ {s.label}</Link>)}</div>}
              {(m.ai !== undefined) && <div className="ai-part"><span className="tag ai">AI summary · {lang === 'hi' ? 'हिंदी' : 'local LLM'}</span><br />{m.aiLoading && !m.ai ? <><span className="typing"><i /><i /><i /></span> <small style={{ color: 'var(--muted)' }}>local model is thinking (CPU, ~20 s)…</small></> : m.ai}</div>}
              {m.error && <div style={{ color: 'var(--high)', fontSize: 12, marginTop: 6 }}>{m.error}</div>}
            </>}
          </div>
        ))}
        <div ref={end} />
      </div>
      <div className="sugg">{sugg.map(s => <button key={s} onClick={() => send(s)} disabled={busy}>{s}</button>)}</div>
      <form onSubmit={e => { e.preventDefault(); send() }}>
        <input value={input} onChange={e => setInput(e.target.value)} placeholder={lang === 'hi' ? 'अपना प्रश्न लिखें…' : 'Ask about a panchayat, worker ID, ring…'} aria-label="Your question" />
        <button disabled={busy || !input.trim()}>Send</button>
      </form>
    </aside>
  )
}
