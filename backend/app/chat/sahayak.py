"""Sahayak - the officer's assistant.

Retrieval-first design (so it cannot invent numbers):
  1. route the question to data "tools" (worker / work / ring / area lookups, rankings, rules notes)
  2. build a FACTS block from the database
  3. if a local LLM (Ollama) is available, ask it to answer ONLY from FACTS; otherwise return the facts
     formatted as a plain answer.
"""
from __future__ import annotations

import json
import re
import time

import httpx

from .. import db
from ..config import LLM_ENABLED, OLLAMA_MODEL, OLLAMA_TIMEOUT, OLLAMA_URL
from . import knowledge

_llm_cache = {"t": 0.0, "ok": False}
_geo_cache = {"t": 0.0, "rows": []}


def llm_status() -> dict:
    if not LLM_ENABLED:
        return {"available": False, "model": None, "reason": "disabled"}
    if time.time() - _llm_cache["t"] > 30:
        try:
            r = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=1.5)
            names = [m["name"] for m in r.json().get("models", [])]
            _llm_cache.update(ok=any(n.startswith(OLLAMA_MODEL.split(":")[0]) for n in names))
        except Exception:
            _llm_cache["ok"] = False
        _llm_cache["t"] = time.time()
    return {"available": _llm_cache["ok"], "model": OLLAMA_MODEL}


def _rs(x) -> str:
    x = float(x or 0)
    if x >= 1e7:
        return f"Rs {x / 1e7:.2f} crore"
    if x >= 1e5:
        return f"Rs {x / 1e5:.2f} lakh"
    return f"Rs {x:,.0f}"


def _geo():
    if time.time() - _geo_cache["t"] > 300:
        rows = []
        for r in db.query("SELECT district_id id, district name FROM district_stats"):
            rows.append(("district", r["id"], r["name"]))
        for r in db.query("SELECT block_id id, block name FROM block_stats"):
            rows.append(("block", r["id"], r["name"]))
        for r in db.query("SELECT gp_id id, panchayat name FROM gp_stats"):
            rows.append(("panchayat", r["id"], r["name"]))
        _geo_cache.update(t=time.time(), rows=sorted(rows, key=lambda x: -len(x[2])))
    return _geo_cache["rows"]


# ------------------------------------------------------------------ tools
def t_worker(wid):
    w = db.query_one("SELECT * FROM worker_scores WHERE worker_id=?", (wid,))
    if not w:
        return f"No worker with ID {wid}.", []
    reasons = json.loads(w["reasons"])
    lines = [f"Worker {w['worker_id']} ({w['name']}), job card {w['job_card_no']}, {w['panchayat']} GP, {w['block']} block, {w['district']} district.",
             f"Risk score {w['risk']:.0f}/100 ({w['band']}); {'FLAGGED' if w['flagged'] else 'not flagged'}. "
             f"{w['total_days']:.0f} person-days, wages paid {_rs(w['total_paid'])}, amount under review {_rs(w['amount_under_review'])}."]
    if w["ring_id"]:
        lines.append(f"Part of collusion ring {w['ring_id']}.")
    lines += [f"- Reason: {r['text']}" for r in reasons] or ["- No specific red flags."]
    return "\n".join(lines), [{"type": "worker", "id": wid, "label": f"Worker {wid}"}]


def t_work(kid):
    k = db.query_one("SELECT * FROM work_scores WHERE work_id=?", (kid,))
    if not k:
        return f"No work with ID {kid}.", []
    reasons = json.loads(k["reasons"])
    lines = [f"Work {kid}: {k['name']} ({k['category']}), {k['panchayat']} GP, {k['block']} block.",
             f"Risk {k['risk']:.0f}/100 ({k['band']}), {'FLAGGED' if k['flagged'] else 'not flagged'}. Sanctioned {k['sanctioned_units']:.0f} {k['unit']}, "
             f"measured {k['measured_units']:.0f} {k['unit']}, {k['person_days']:.0f} person-days paid, productivity {k['productivity_ratio']:.2f}x norm."]
    lines += [f"- Reason: {r['text']}" for r in reasons] or ["- No specific red flags."]
    return "\n".join(lines), [{"type": "work", "id": kid, "label": f"Work {kid}"}]


def t_ring(rid=None):
    if rid:
        r = db.query_one("SELECT * FROM rings WHERE ring_id=?", (rid,))
        if not r:
            return f"No ring {rid}.", []
        return (f"Ring {rid}: score {r['score']}/100, {r['n_workers']} workers, {r['n_shared_accounts']} bank accounts shared across job cards, "
                f"led by mate {r['lead_mate_name']} ({r['lead_mate']}) who handles {r['mate_concentration']:.0%} of the ring's days, "
                f"in {r['panchayat']} GP ({r['block']}, {r['district']}). Amount under review {_rs(r['amount_under_review'])}."), \
            [{"type": "ring", "id": rid, "label": rid}]
    rows = db.query("SELECT * FROM rings ORDER BY score DESC LIMIT 5")
    if not rows:
        return "No collusion rings detected in the current run.", []
    lines = [f"{len(db.query('SELECT ring_id FROM rings'))} collusion-ring candidates detected. Top ones:"]
    lines += [f"- {r['ring_id']} (score {r['score']}): {r['n_workers']} workers, {r['n_shared_accounts']} shared accounts, mate {r['lead_mate_name']}, "
              f"{r['panchayat']} GP, {r['district']}; {_rs(r['amount_under_review'])} under review" for r in rows]
    return "\n".join(lines), [{"type": "ring", "id": r["ring_id"], "label": r["ring_id"]} for r in rows[:3]]


def t_area(kind, aid):
    table, key = {"district": ("district_stats", "district_id"), "block": ("block_stats", "block_id"),
                  "panchayat": ("gp_stats", "gp_id")}[kind]
    a = db.query_one(f"SELECT * FROM {table} WHERE {key}=?", (aid,))
    name = a.get("panchayat") or a.get("block") or a.get("district")
    txt = (f"{kind.title()} {name}: {a['workers']} workers analysed, {a['flagged_workers']} flagged; {a['works']} works, {a['flagged_works']} flagged; "
           f"expenditure {_rs(a['expenditure'])}, amount under review {_rs(a['amount_under_review'])} ({a['exposure_pct']}% exposure, {a['band']} band); "
           f"{a['rings']} ring(s); average wage credit {a['avg_delay_days']:.0f} days after muster closure, {a['delayed_pct']:.0f}% paid after 15 days.")
    child = {"district": ("block_stats", "district_id", "block"), "block": ("gp_stats", "block_id", "panchayat")}.get(kind)
    if child:
        rows = db.query(f"SELECT {child[2]} n, exposure_pct e FROM {child[0]} WHERE {child[1]}=? ORDER BY exposure_pct DESC LIMIT 3", (aid,))
        txt += " Highest-exposure units inside: " + ", ".join(f"{r['n']} ({r['e']}%)" for r in rows) + "."
    return txt, [{"type": kind, "id": aid, "label": name}]


def t_rank(level):
    table, col = {"district": ("district_stats", "district"), "block": ("block_stats", "block"),
                  "panchayat": ("gp_stats", "panchayat")}[level]
    idcol = {"district": "district_id", "block": "block_id", "panchayat": "gp_id"}[level]
    rows = db.query(f"SELECT * FROM {table} ORDER BY exposure_pct DESC LIMIT 5")
    lines = [f"Top {level}s by leakage exposure (amount under review / expenditure):"]
    lines += [f"{i + 1}. {r[col]}{' (' + r['district'] + ')' if level != 'district' else ''}: {r['exposure_pct']}% - {_rs(r['amount_under_review'])} "
              f"under review, {r['flagged_workers']} flagged workers, {r['rings']} ring(s)" for i, r in enumerate(rows)]
    return "\n".join(lines), [{"type": level, "id": r[idcol], "label": r[col]} for r in rows[:3]]


def t_overview():
    m = json.loads(db.query_one("SELECT value FROM meta WHERE key='run'")["value"])
    t = m["totals"]
    return (f"Analysis run {m['run_at']} on the {m['dataset']} dataset (FY {m['financial_year']}): {t['workers']:,} workers, {t['works']:,} works, "
            f"{t['payments']:,} payments across {t['districts']} districts / {t['blocks']} blocks / {t['panchayats']} GPs. "
            f"Flagged: {t['flagged_workers']:,} workers and {t['flagged_works']:,} works; {t['rings']} collusion rings. "
            f"Total expenditure {_rs(t['expenditure'])}; amount under review {_rs(t['amount_under_review'])} "
            f"({100 * t['amount_under_review'] / max(1, t['expenditure']):.1f}%)."), [{"type": "page", "id": "/", "label": "Dashboard"}]


def t_cases():
    rows = db.query("SELECT status, COUNT(*) n FROM cases GROUP BY status")
    top = db.query("SELECT case_id, title, risk FROM cases WHERE status='Open' ORDER BY risk DESC LIMIT 3")
    return ("Audit case queue: " + ", ".join(f"{r['status']}: {r['n']}" for r in rows) + ". Highest-risk open cases: " +
            "; ".join(f"{c['case_id']} - {c['title']} (risk {c['risk']:.0f})" for c in top)), \
        [{"type": "page", "id": "/cases", "label": "Case queue"}]


def t_signals():
    s = db.query_one("""SELECT SUM(overlap_weeks>0) o, SUM(duplicate_txns>0) d, SUM(acct_shared_cards>=2) sh,
        SUM(foreign_acct_ratio>0.2) f, SUM(flagged=1 AND flag_rule=0) m FROM worker_scores""")
    k = db.query_one("SELECT SUM(productivity_ratio>1.5) hi, SUM(productivity_ratio>0 AND productivity_ratio<0.6) lo FROM work_scores")
    return (f"Red-flag counts - workers booked >6 days/week: {s['o']}; duplicate payments: {s['d']}; accounts shared by 3+ job cards: {s['sh']}; "
            f"wages diverted to non-registered accounts: {s['f']}; flagged by the model alone (unusual pattern, no hard rule): {s['m']}. "
            f"Works with measured output far above labour: {k['hi']}; works with labour far above measured output: {k['lo']}."), \
        [{"type": "page", "id": "/workers", "label": "Workers register"}]


# ------------------------------------------------------------------ real (all-India) data tools
_real_cache = {"t": 0.0, "d": [], "s": []}


def _real_names():
    if not db.table_exists("real_districts"):
        return [], []
    if time.time() - _real_cache["t"] > 300:
        d = [(r["lgd_dist"], r["district"]) for r in db.query("SELECT lgd_dist, district FROM real_districts")]
        st = [r["state"] for r in db.query("SELECT DISTINCT state FROM real_districts")]
        _real_cache.update(t=time.time(), d=sorted(d, key=lambda x: -len(x[1])), s=sorted(st, key=len, reverse=True))
    return _real_cache["d"], _real_cache["s"]


def t_real_district(lgd):
    d = db.query_one("SELECT * FROM real_districts WHERE lgd_dist=?", (lgd,))
    reasons = json.loads(d["reasons"])
    txt = (f"REAL official data (FY 2025-26, district aggregate): {d['district']}, {d['state']} - risk percentile {d['risk']:.0f}/100 "
           f"({'priority for audit' if d['flagged'] else 'not flagged'}). Employed households {d['employed_hh']:,.0f}, person-days {d['persondays']:,.0f}, "
           f"zero-attendance muster rolls {d['zero_att_mr_pct']:.1f}%, job cards deleted {d['jc_deleted_pct']:.1f}%, filled muster rolls without wage list "
           f"{d['mr_without_wagelist_pct']:.1f}%.")
    txt += "".join(f"\n- Reason: {r['text']}" for r in reasons)
    txt += "\nNote: aggregate indicators can have legitimate explanations (state-funded extra days, deletion drives, data backlog)."
    return txt, [{"type": "real", "id": lgd, "label": f"{d['district']} (real data)"}]


def t_real_top(state=None):
    if state:
        rows = db.query("SELECT * FROM real_districts WHERE state=? ORDER BY risk DESC LIMIT 5", (state,))
        head = f"REAL data - highest-risk districts in {state} (FY 2025-26):"
    else:
        rows = db.query("SELECT * FROM real_districts ORDER BY risk DESC LIMIT 5")
        head = "REAL data - highest-risk districts in India (FY 2025-26, official district aggregates):"
    lines = [head] + [f"{i + 1}. {r['district']}, {r['state']} (risk {r['risk']:.0f}): {json.loads(r['reasons'])[0]['text'] if r['reasons'] != '[]' else ''}"
                      for i, r in enumerate(rows)]
    lines.append("A high score means an unusual pattern worth an audit visit, not proof of fraud.")
    return "\n".join(lines), [{"type": "real", "id": r["lgd_dist"], "label": r["district"]} for r in rows[:3]]


# ------------------------------------------------------------------ router
def route(msg: str) -> tuple[list[str], list[dict], list[str]]:
    m = msg.lower()
    facts, sources, used = [], [], []

    def add(res, name):
        facts.append(res[0]); sources.extend(res[1]); used.append(name)

    for wid in re.findall(r"\bw\d{6}\b", m)[:3]:
        add(t_worker(wid.upper()), "worker")
    for kid in re.findall(r"\bwk-d\d{2}b\d{2}g\d{2}-\d{2}\b", m)[:2]:
        add(t_work(kid.upper()), "work")
    for rid in re.findall(r"\bring-\d{3}\b", m)[:2]:
        add(t_ring(rid.upper()), "ring")
    jc = re.findall(r"\bdm-\d{2}-\d{3}-\d{3}/\d{3}\b", m)
    for j in jc[:1]:
        for r in db.query("SELECT worker_id FROM worker_scores WHERE job_card_no=?", (j.upper(),))[:4]:
            add(t_worker(r["worker_id"]), "worker")

    if not used:
        for kind, aid, name in _geo():
            if re.search(rf"\b{re.escape(name.lower())}\b", m):
                add(t_area(kind, aid), kind)
                break

    real_kw = any(w in m for w in ["real", "india", "actual", "official", "state", "वास्तविक", "भारत"])
    if not used and db.table_exists("real_districts"):
        dists, states = _real_names()
        hit = next(((lgd, n) for lgd, n in dists if re.search(rf"\b{re.escape(n.lower())}\b", m)), None)
        st_hit = next((s_ for s_ in states if re.search(rf"\b{re.escape(s_.lower())}\b", m)), None)
        if hit and (real_kw or not st_hit or hit[1].lower() != st_hit.lower()):
            add(t_real_district(hit[0]), "real")
        elif st_hit or real_kw:
            add(t_real_top(st_hit), "real")

    rank_words = ["top", "highest", "riskiest", "worst", "most", "rank", "सबसे", "ज्यादा", "zyada", "sabse", "which"]
    if any(w in m for w in rank_words) and "real" not in used:   # never mix real and demo rankings
        for lvl, words in (("panchayat", ["panchayat", "gp", "gram", "village", "पंचायत", "गांव"]),
                           ("block", ["block", "taluka", "ब्लॉक", "तालुका"]), ("district", ["district", "jila", "zila", "जिला", "जिले"])):
            if any(w in m for w in words):
                add(t_rank(lvl), "rank"); break
        else:
            if not used and not any(w in m for w in ["worker", "ring", "work"]):
                add(t_rank("panchayat"), "rank")
    if "ring" not in used and any(w in m for w in ["ring", "collusion", "nexus", "cartel", "gang", "racket", "गिरोह", "साठगांठ", "mate"]):
        add(t_ring(), "rings")
    if any(w in m for w in ["case", "queue", "pending", "verification", "केस", "मामले"]):
        add(t_cases(), "cases")
    if any(w in m for w in ["signal", "red flag", "pattern", "type of fraud", "kind of", "breakdown", "प्रकार"]):
        add(t_signals(), "signals")
    if not used or any(w in m for w in ["overview", "summary", "total", "how many", "overall", "kitne", "कितने", "सारांश"]):
        if "overview" not in used and (not used or "total" in m or "summary" in m or "overview" in m or "how many" in m):
            add(t_overview(), "overview")
    for e in knowledge.search(msg):
        facts.append(f"[Reference note - {e['title']}] {e['text']}")
        used.append("kb")
    return facts, sources, used


SYSTEM = """You are Sahayak, an assistant inside "MGNREGA Leakage Watch", an audit-analytics tool for programme officers.
Rules:
- Answer ONLY from the FACTS block. Do not invent names, IDs, numbers or rules. If FACTS do not contain the answer, say what you can't see and suggest a page to check.
- A flag is a lead for field verification, never proof of fraud. Never call a named person a criminal.
- Be concise: at most 6 short sentences or a short bullet list. Use Indian number style (lakh/crore) as given in FACTS.
- Reference notes about the Act are summaries; tell the user to verify with the Act/MoRD circular when quoting them.
- Reply in {lang}."""


def _messages(msg, facts, history, lang):
    msgs = [{"role": "system", "content": SYSTEM.format(lang="Hindi (Devanagari)" if lang == "hi" else "English")}]
    for h in history:
        if h.get("role") in ("user", "assistant") and isinstance(h.get("content"), str):
            msgs.append({"role": h["role"], "content": h["content"][:400]})
    tail = "\n\nWrite the answer in Hindi (Devanagari script). Keep IDs and numbers as they are." if lang == "hi" else ""
    msgs.append({"role": "user", "content": "FACTS:\n" + "\n".join(facts) + f"\n\nQUESTION: {msg}" + tail})
    return msgs


def stream(msg: str, history: list[dict] | None = None, lang: str = "en"):
    """Yield LLM text chunks (Ollama streaming). Local CPU models are slow, so the UI shows the
    data answer first and streams this rewrite underneath it."""
    facts, _, _ = route(msg)
    try:
        with httpx.stream("POST", f"{OLLAMA_URL}/api/chat", timeout=httpx.Timeout(OLLAMA_TIMEOUT, read=OLLAMA_TIMEOUT),
                          json={"model": OLLAMA_MODEL, "messages": _messages(msg, facts, history or [], lang)[-5:], "stream": True,
                                "keep_alive": "30m", "options": {"temperature": 0.2, "num_predict": 220, "num_ctx": 3072}}) as r:
            for line in r.iter_lines():
                if not line:
                    continue
                j = json.loads(line)
                piece = j.get("message", {}).get("content", "")
                if piece:
                    yield piece
                if j.get("done"):
                    break
    except Exception as e:
        yield f"\n[AI unavailable: {type(e).__name__}]"


def _llm(msg, facts, history, lang):
    msgs = [{"role": "system", "content": SYSTEM.format(lang="Hindi (Devanagari)" if lang == "hi" else "English")}]
    for h in history:
        if h.get("role") in ("user", "assistant") and isinstance(h.get("content"), str):
            msgs.append({"role": h["role"], "content": h["content"][:600]})
    msgs.append({"role": "user", "content": "FACTS:\n" + "\n".join(facts) + f"\n\nQUESTION: {msg}"})
    r = httpx.post(f"{OLLAMA_URL}/api/chat", timeout=OLLAMA_TIMEOUT,
                   json={"model": OLLAMA_MODEL, "messages": msgs, "stream": False,
                         "options": {"temperature": 0.2, "num_predict": 320, "num_ctx": 4096}})
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


SUGGEST = ["Which panchayats have the highest leakage exposure?", "Which real districts in India rank highest?", "Why is worker {w} flagged?",
           "How are risk scores calculated?", "What is the rule on wage payment delays?", "Status of the audit case queue"]


def answer(msg: str, history: list[dict] | None = None, lang: str = "en", use_llm: bool = True) -> dict:
    t0 = time.time()
    if not db.table_exists("meta"):
        return {"answer": "No analysis has been run yet. Please run the pipeline first.", "mode": "rules", "sources": [], "facts": []}
    facts, sources, used = route(msg)
    top = db.query_one("SELECT worker_id FROM worker_scores ORDER BY risk DESC LIMIT 1")
    suggestions = [s.format(w=top["worker_id"] if top else "W000001") for s in SUGGEST]
    mode, text, err = "rules", "\n\n".join(facts), None
    if use_llm and llm_status()["available"]:
        try:
            text = _llm(msg, facts, history or [], lang)
            mode = "llm"
        except Exception as e:      # timeout / model error -> fall back to the facts
            err = f"LLM unavailable ({type(e).__name__}); showing data answer."
    return {"answer": text, "mode": mode, "sources": sources, "facts": facts, "tools": used, "note": err,
            "suggestions": suggestions[:4], "seconds": round(time.time() - t0, 1)}
