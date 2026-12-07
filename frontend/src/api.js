import { useEffect, useState } from 'react'

export function token() {
  try { return localStorage.getItem('mw_token') } catch { return null }
}

export async function api(path, opts = {}) {
  const headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) }
  const t = token()
  if (t) headers.Authorization = `Bearer ${t}`
  const res = await fetch(`/api${path}`, { ...opts, headers })
  if (!res.ok) {
    let msg = res.statusText
    try { msg = (await res.json()).detail || msg } catch { /* ignore */ }
    throw new Error(msg)
  }
  return res.json()
}

export function useApi(path, deps = []) {
  const [state, set] = useState({ data: null, error: null, loading: true })
  useEffect(() => {
    if (!path) return
    let live = true
    set(s => ({ ...s, loading: true, error: null }))
    api(path).then(
      data => live && set({ data, error: null, loading: false }),
      error => live && set({ data: null, error: error.message, loading: false }),
    )
    return () => { live = false }
  }, [path, ...deps])
  return state
}

export const qs = obj => {
  const p = new URLSearchParams()
  Object.entries(obj).forEach(([k, v]) => { if (v !== '' && v != null) p.set(k, v) })
  const s = p.toString()
  return s ? `?${s}` : ''
}

/* Indian number formatting */
export const inr = x => {
  const n = Number(x || 0)
  if (n >= 1e7) return `₹${(n / 1e7).toFixed(2)} Cr`
  if (n >= 1e5) return `₹${(n / 1e5).toFixed(2)} L`
  return `₹${Math.round(n).toLocaleString('en-IN')}`
}
export const num = x => Math.round(Number(x || 0)).toLocaleString('en-IN')
export const pct = (x, d = 1) => `${Number(x || 0).toFixed(d)}%`
