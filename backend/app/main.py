"""FastAPI application - officer-facing API for the MGNREGA Leakage Watch dashboard.

Ground-truth columns (gt_*) from the synthetic generator are NEVER returned by record endpoints;
they are only used inside the evaluation summary.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import secrets
import threading

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from . import db
from .chat import sahayak
from .config import ADMIN_PASSWORD, ADMIN_USER

app = FastAPI(title="MGNREGA Leakage Watch API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])

HIDDEN = {"gt_fraud", "gt_ring", "gt_real_pd", "gt_total_pd"}
_pipeline_state = {"running": False, "last_error": None}


def clean(rows):
    out = []
    for r in rows:
        r = {k: v for k, v in r.items() if k not in HIDDEN}
        if isinstance(r.get("reasons"), str):
            r["reasons"] = json.loads(r["reasons"])
        out.append(r)
    return out


def meta() -> dict:
    row = db.query_one("SELECT value FROM meta WHERE key='run'") if db.table_exists("meta") else None
    if not row:
        raise HTTPException(503, "No analysis run yet. Run: python -m app.pipeline.run")
    return json.loads(row["value"])


# ------------------------------------------------------------------ auth (demo-grade session token)
class Login(BaseModel):
    username: str
    password: str


@app.post("/api/login")
def login(body: Login):
    if not (secrets.compare_digest(body.username, ADMIN_USER) and secrets.compare_digest(body.password, ADMIN_PASSWORD)):
        raise HTTPException(401, "Invalid username or password")
    db.ensure_app_tables()
    token = secrets.token_urlsafe(24)
    with db.session() as con:
        con.execute("INSERT INTO sessions VALUES (?,?,?)", (token, body.username, dt.datetime.now().isoformat()))
    return {"token": token, "username": body.username, "role": "Programme Officer (Audit)"}


def require_user(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Login required")
    db.ensure_app_tables()
    row = db.query_one("SELECT username FROM sessions WHERE token=?", (authorization[7:],))
    if not row:
        raise HTTPException(401, "Session expired - please log in again")
    return row["username"]


@app.get("/api/me")
def me(user: str = Depends(require_user)):
    return {"username": user, "role": "Programme Officer (Audit)"}


# ------------------------------------------------------------------ overview & geography
@app.get("/api/health")
def health():
    return {"ok": True, "has_data": db.table_exists("meta"), "pipeline_running": _pipeline_state["running"],
            "llm": sahayak.llm_status(), "demo_login": ADMIN_PASSWORD == "audit@123"}


@app.get("/api/meta")
def get_meta():
    return meta()


@app.get("/api/overview")
def overview():
    m = meta()
    signals = db.query_one("""SELECT SUM(overlap_weeks>0) overlap, SUM(duplicate_txns>0) duplicate,
        SUM(acct_shared_cards>=2) shared_account, SUM(foreign_acct_ratio>0.2) diverted,
        SUM(flagged=1 AND flag_rule=0) model_only, SUM(over_cap) over_cap FROM worker_scores""")
    work_signals = db.query_one("""SELECT SUM(productivity_ratio>1.5) over_measured, SUM(productivity_ratio>0 AND productivity_ratio<0.6) labour_inflated,
        SUM(measured_vs_sanctioned>1.25) over_sanctioned FROM work_scores""")
    bands = db.query("SELECT band, COUNT(*) n FROM worker_scores GROUP BY band")
    return {"meta": {k: m[k] for k in ("run_at", "dataset", "financial_year", "wage_rate", "totals")},
            "districts": db.query("SELECT * FROM district_stats ORDER BY exposure_pct DESC"),
            "top_panchayats": db.query("SELECT * FROM gp_stats ORDER BY exposure_pct DESC LIMIT 10"),
            "signals": signals, "work_signals": work_signals, "bands": bands,
            "rings": db.query("SELECT ring_id, score, n_workers, lead_mate_name, panchayat, district, amount_under_review FROM rings ORDER BY score DESC LIMIT 5"),
            "cases": db.query("SELECT status, COUNT(*) n FROM cases GROUP BY status")}


@app.get("/api/geo/districts")
def districts():
    return db.query("SELECT * FROM district_stats ORDER BY district")


@app.get("/api/geo/district/{district_id}")
def district(district_id: str):
    d = db.query_one("SELECT * FROM district_stats WHERE district_id=?", (district_id,))
    if not d:
        raise HTTPException(404, "District not found")
    return {"district": d, "blocks": db.query("SELECT * FROM block_stats WHERE district_id=? ORDER BY exposure_pct DESC", (district_id,))}


@app.get("/api/geo/block/{block_id}")
def block(block_id: str):
    b = db.query_one("SELECT * FROM block_stats WHERE block_id=?", (block_id,))
    if not b:
        raise HTTPException(404, "Block not found")
    return {"block": b, "panchayats": db.query("SELECT * FROM gp_stats WHERE block_id=? ORDER BY exposure_pct DESC", (block_id,))}


@app.get("/api/geo/panchayat/{gp_id}")
def panchayat(gp_id: str):
    g = db.query_one("SELECT * FROM gp_stats WHERE gp_id=?", (gp_id,))
    if not g:
        raise HTTPException(404, "Panchayat not found")
    mates = db.query("""SELECT o.official_id, o.name, o.role, COUNT(DISTINCT a.worker_id) workers, SUM(a.days) days,
        COUNT(DISTINCT CASE WHEN ws.flagged=1 THEN a.worker_id END) flagged_workers
        FROM officials o JOIN muster_rolls m ON m.mate_id=o.official_id JOIN attendance a ON a.msr_no=m.msr_no
        LEFT JOIN worker_scores ws ON ws.worker_id=a.worker_id WHERE o.gp_id=? GROUP BY o.official_id""", (gp_id,))
    for m in mates:
        m["flagged_share"] = round(m["flagged_workers"] / max(1, m["workers"]), 3)
    return {"panchayat": g,
            "works": clean(db.query("SELECT * FROM work_scores WHERE gp_id=? ORDER BY risk DESC", (gp_id,))),
            "flagged_workers": clean(db.query("SELECT * FROM worker_scores WHERE gp_id=? AND flagged=1 ORDER BY risk DESC", (gp_id,))),
            "mates": mates,
            "rings": db.query("SELECT * FROM rings WHERE gp_id=?", (gp_id,))}


# ------------------------------------------------------------------ workers
SORTS = {"risk": "risk DESC", "amount": "amount_under_review DESC", "days": "total_days DESC", "id": "worker_id"}
SIGNAL_SQL = {"overlap": "overlap_weeks>0", "duplicate": "duplicate_txns>0", "shared_account": "acct_shared_cards>=2",
              "diverted": "foreign_acct_ratio>0.2", "model_only": "flagged=1 AND flag_rule=0", "over_cap": "over_cap=1",
              "unseeded": "aadhaar_unseeded=1"}


def _filters(district, block, gp, band, flagged, q, extra=None):
    where, params = ["1=1"], []
    for col, val in (("district_id", district), ("block_id", block), ("gp_id", gp), ("band", band)):
        if val:
            where.append(f"{col}=?"); params.append(val)
    if flagged is not None:
        where.append("flagged=?"); params.append(int(flagged))
    if extra:
        where.append(extra)
    return where, params


@app.get("/api/workers")
def workers(district: str | None = None, block: str | None = None, gp: str | None = None, band: str | None = None,
            flagged: bool | None = None, signal: str | None = None, q: str | None = None, sort: str = "risk",
            page: int = Query(1, ge=1), size: int = Query(25, ge=1, le=200)):
    where, params = _filters(district, block, gp, band, flagged, q, SIGNAL_SQL.get(signal or ""))
    if q:
        where.append("(worker_id LIKE ? OR name LIKE ? OR job_card_no LIKE ?)"); params += [f"%{q}%"] * 3
    w = " AND ".join(where)
    total = db.query_one(f"SELECT COUNT(*) n FROM worker_scores WHERE {w}", params)["n"]
    rows = db.query(f"""SELECT worker_id, name, gender, age, job_card_no, panchayat, block, district, gp_id, total_days, total_paid,
        risk, band, flagged, flag_rule, flag_model, n_rules, amount_under_review, ring_id, reasons FROM worker_scores
        WHERE {w} ORDER BY {SORTS.get(sort, SORTS['risk'])} LIMIT ? OFFSET ?""", params + [size, (page - 1) * size])
    return {"total": total, "page": page, "size": size, "items": clean(rows)}


@app.get("/api/workers/{worker_id}")
def worker(worker_id: str):
    w = db.query_one("SELECT * FROM worker_scores WHERE worker_id=?", (worker_id,))
    if not w:
        raise HTTPException(404, "Worker not found")
    w = clean([w])[0]
    rolls = db.query("""SELECT a.msr_no, a.days, m.week, m.period_from, m.period_to, m.work_id, k.name work_name, m.mate_id,
        o.name mate_name FROM attendance a JOIN muster_rolls m ON m.msr_no=a.msr_no JOIN works k ON k.work_id=m.work_id
        LEFT JOIN officials o ON o.official_id=m.mate_id WHERE a.worker_id=? ORDER BY m.week, a.msr_no""", (worker_id,))
    week_days = {}
    for r in rolls:
        week_days[r["week"]] = week_days.get(r["week"], 0) + r["days"]
    for r in rolls:
        r["week_total"] = week_days[r["week"]]
        r["impossible"] = week_days[r["week"]] > 6
    pays = db.query("""SELECT txn_id, msr_no, amount, account_no, fto_date, credit_date, s_overlap, s_duplicate, s_foreign, s_shared, suspicious
        FROM payments WHERE worker_id=? ORDER BY credit_date""", (worker_id,))
    accts = sorted({p["account_no"] for p in pays} | {w["account_no"]})
    linked = db.query(f"""SELECT DISTINCT p.account_no, ws.worker_id, ws.name, ws.job_card_no, ws.risk, ws.flagged FROM payments p
        JOIN worker_scores ws ON ws.worker_id=p.worker_id WHERE p.account_no IN ({",".join("?" * len(accts))}) AND p.worker_id<>?""",
                      accts + [worker_id])
    household = db.query("""SELECT worker_id, name, gender, age, total_days, risk, flagged FROM worker_scores
        WHERE job_card_no=? ORDER BY worker_id""", (w["job_card_no"],))
    card = db.query_one("SELECT * FROM job_cards WHERE job_card_no=?", (w["job_card_no"],))
    seeded = db.query_one("SELECT aadhaar_seeded FROM workers WHERE worker_id=?", (worker_id,))
    case = db.query_one("SELECT * FROM cases WHERE entity_id=?", (worker_id,)) if db.table_exists("cases") else None
    return {"worker": w, "job_card": clean([card])[0] if card else None, "aadhaar_seeded": bool(seeded["aadhaar_seeded"]),
            "rolls": rolls, "payments": pays, "linked_accounts": linked, "household": household, "case": case,
            "medians": meta()["worker_medians"]}


# ------------------------------------------------------------------ works
@app.get("/api/works")
def works(district: str | None = None, block: str | None = None, gp: str | None = None, band: str | None = None,
          flagged: bool | None = None, category: str | None = None, q: str | None = None, sort: str = "risk",
          page: int = Query(1, ge=1), size: int = Query(25, ge=1, le=200)):
    where, params = _filters(district, block, gp, band, flagged, q)
    if category:
        where.append("category=?"); params.append(category)
    if q:
        where.append("(work_id LIKE ? OR name LIKE ?)"); params += [f"%{q}%"] * 2
    w = " AND ".join(where)
    order = {"risk": "risk DESC", "amount": "amount_under_review DESC", "id": "work_id"}.get(sort, "risk DESC")
    total = db.query_one(f"SELECT COUNT(*) n FROM work_scores WHERE {w}", params)["n"]
    rows = db.query(f"SELECT * FROM work_scores WHERE {w} ORDER BY {order} LIMIT ? OFFSET ?", params + [size, (page - 1) * size])
    return {"total": total, "page": page, "size": size, "items": clean(rows),
            "categories": [r["category"] for r in db.query("SELECT DISTINCT category FROM work_scores ORDER BY 1")]}


@app.get("/api/works/{work_id}")
def work(work_id: str):
    k = db.query_one("SELECT * FROM work_scores WHERE work_id=?", (work_id,))
    if not k:
        raise HTTPException(404, "Work not found")
    rolls = db.query("""SELECT m.msr_no, m.week, m.period_from, m.period_to, m.mate_id, o.name mate_name, COUNT(a.worker_id) workers,
        SUM(a.days) person_days, SUM(a.days=6) full_weeks,
        SUM(CASE WHEN ws.flagged=1 THEN 1 ELSE 0 END) flagged_workers
        FROM muster_rolls m JOIN attendance a ON a.msr_no=m.msr_no LEFT JOIN officials o ON o.official_id=m.mate_id
        LEFT JOIN worker_scores ws ON ws.worker_id=a.worker_id WHERE m.work_id=? GROUP BY m.msr_no ORDER BY m.week""", (work_id,))
    crew = db.query("""SELECT ws.worker_id, ws.name, ws.risk, ws.flagged, SUM(a.days) days FROM attendance a
        JOIN muster_rolls m ON m.msr_no=a.msr_no JOIN worker_scores ws ON ws.worker_id=a.worker_id
        WHERE m.work_id=? GROUP BY ws.worker_id ORDER BY ws.risk DESC LIMIT 60""", (work_id,))
    case = db.query_one("SELECT * FROM cases WHERE entity_id=?", (work_id,)) if db.table_exists("cases") else None
    return {"work": clean([k])[0], "rolls": rolls, "crew": crew, "case": case, "medians": meta()["work_medians"]}


# ------------------------------------------------------------------ rings
@app.get("/api/rings")
def rings():
    return db.query("SELECT * FROM rings ORDER BY score DESC") if db.table_exists("rings") else []


@app.get("/api/rings/{ring_id}")
def ring(ring_id: str):
    r = db.query_one("SELECT * FROM rings WHERE ring_id=?", (ring_id,))
    if not r:
        raise HTTPException(404, "Ring not found")
    nodes = db.query("SELECT * FROM ring_nodes WHERE ring_id=?", (ring_id,))
    names = {x["worker_id"]: x for x in db.query(f"""SELECT worker_id, name, job_card_no FROM worker_scores
        WHERE worker_id IN ({",".join("?" * len(nodes))})""", [n["label"] for n in nodes])} if nodes else {}
    for n in nodes:
        if n["kind"] == "worker" and n["label"] in names:
            n["name"] = names[n["label"]]["name"]; n["job_card_no"] = names[n["label"]]["job_card_no"]
    return {"ring": r, "nodes": nodes, "edges": db.query("SELECT * FROM ring_edges WHERE ring_id=?", (ring_id,))}


# ------------------------------------------------------------------ cases (officer workflow)
STATUSES = ["Open", "Under Verification", "Confirmed", "Dismissed"]


@app.get("/api/cases")
def cases(status: str | None = None, entity_type: str | None = None, district: str | None = None,
          page: int = Query(1, ge=1), size: int = Query(25, ge=1, le=200)):
    db.ensure_app_tables()
    where, params = ["1=1"], []
    for col, val in (("status", status), ("entity_type", entity_type), ("district", district)):
        if val:
            where.append(f"{col}=?"); params.append(val)
    w = " AND ".join(where)
    total = db.query_one(f"SELECT COUNT(*) n FROM cases WHERE {w}", params)["n"]
    rows = db.query(f"SELECT * FROM cases WHERE {w} ORDER BY risk DESC LIMIT ? OFFSET ?", params + [size, (page - 1) * size])
    return {"total": total, "items": rows, "statuses": STATUSES,
            "counts": db.query("SELECT status, COUNT(*) n FROM cases GROUP BY status")}


class CaseUpdate(BaseModel):
    status: str
    remarks: str | None = None
    assigned_to: str | None = None


@app.patch("/api/cases/{case_id}")
def update_case(case_id: str, body: CaseUpdate, user: str = Depends(require_user)):
    if body.status not in STATUSES:
        raise HTTPException(400, f"status must be one of {STATUSES}")
    if not db.query_one("SELECT case_id FROM cases WHERE case_id=?", (case_id,)):
        raise HTTPException(404, "Case not found")
    now = dt.datetime.now().isoformat(timespec="seconds")
    with db.session() as con:
        con.execute("UPDATE cases SET status=?, remarks=COALESCE(?, remarks), assigned_to=COALESCE(?, assigned_to), updated_at=? WHERE case_id=?",
                    (body.status, body.remarks, body.assigned_to, now, case_id))
        con.execute("INSERT INTO case_log(case_id, at, by_user, status, remarks) VALUES (?,?,?,?,?)",
                    (case_id, now, user, body.status, body.remarks))
    return db.query_one("SELECT * FROM cases WHERE case_id=?", (case_id,))


@app.get("/api/cases/{case_id}/log")
def case_log(case_id: str):
    return db.query("SELECT * FROM case_log WHERE case_id=? ORDER BY id DESC", (case_id,))


# ------------------------------------------------------------------ search, export, pipeline
@app.get("/api/search")
def search(q: str = Query(..., min_length=2)):
    like = f"%{q}%"
    return {
        "workers": db.query("SELECT worker_id id, name, job_card_no sub, risk FROM worker_scores WHERE worker_id LIKE ? OR name LIKE ? OR job_card_no LIKE ? ORDER BY risk DESC LIMIT 6", (like,) * 3),
        "works": db.query("SELECT work_id id, name, panchayat sub, risk FROM work_scores WHERE work_id LIKE ? OR name LIKE ? ORDER BY risk DESC LIMIT 5", (like,) * 2),
        "panchayats": db.query("SELECT gp_id id, panchayat name, block || ', ' || district sub, exposure_pct risk FROM gp_stats WHERE panchayat LIKE ? LIMIT 5", (like,)),
    }


EXPORTS = {
    "flagged-workers": ("""SELECT worker_id, name, job_card_no, district, block, panchayat, risk, band, total_days, total_paid,
        amount_under_review, ring_id, reasons FROM worker_scores WHERE flagged=1 ORDER BY risk DESC""", True),
    "flagged-works": ("""SELECT work_id, name, category, district, block, panchayat, risk, sanctioned_units, measured_units, unit,
        person_days, productivity_ratio, amount_under_review, reasons FROM work_scores WHERE flagged=1 ORDER BY risk DESC""", True),
    "panchayat-risk": ("SELECT * FROM gp_stats ORDER BY exposure_pct DESC", False),
    "cases": ("SELECT * FROM cases ORDER BY risk DESC", False),
    "rings": ("SELECT * FROM rings ORDER BY score DESC", False),
}


@app.get("/api/export/{kind}.csv")
def export(kind: str):
    if kind not in EXPORTS:
        raise HTTPException(404, "Unknown export")
    sql, has_reasons = EXPORTS[kind]
    rows = db.query(sql)
    buf = io.StringIO()
    if rows:
        if has_reasons:
            for r in rows:
                r["reasons"] = " | ".join(x["text"] for x in json.loads(r["reasons"]))
        wr = csv.DictWriter(buf, fieldnames=list(rows[0]))
        wr.writeheader(); wr.writerows(rows)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{kind}-{dt.date.today()}.csv"'})


@app.post("/api/pipeline/run")
def run_pipeline(seed: int = 42, user: str = Depends(require_user)):
    if _pipeline_state["running"]:
        raise HTTPException(409, "Pipeline already running")

    def job():
        from .pipeline.run import run
        _pipeline_state.update(running=True, last_error=None)
        try:
            run(seed=seed, verbose=False)
        except Exception as e:  # surfaced via /api/health
            _pipeline_state["last_error"] = str(e)
        finally:
            _pipeline_state["running"] = False

    threading.Thread(target=job, daemon=True).start()
    return {"started": True}


# ------------------------------------------------------------------ REAL data (all-India, district level)
def _real_meta():
    if not db.table_exists("real_meta"):
        raise HTTPException(503, "Real data not loaded. Run: python -m app.data.realdata")
    return json.loads(db.query_one("SELECT value FROM real_meta WHERE key='run'")["value"])


@app.get("/api/real/summary")
def real_summary():
    m = _real_meta()
    return {"meta": m, "states": db.query("SELECT * FROM real_states ORDER BY avg_risk DESC"),
            "top": clean(db.query("SELECT * FROM real_districts ORDER BY risk DESC LIMIT 15"))}


@app.get("/api/real/districts")
def real_districts(state: str | None = None, flagged: bool | None = None, q: str | None = None,
                   page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=800)):
    _real_meta()
    where, params = ["1=1"], []
    if state:
        where.append("state=?"); params.append(state)
    if flagged is not None:
        where.append("flagged=?"); params.append(int(flagged))
    if q:
        where.append("(district LIKE ? OR state LIKE ?)"); params += [f"%{q}%"] * 2
    w = " AND ".join(where)
    total = db.query_one(f"SELECT COUNT(*) n FROM real_districts WHERE {w}", params)["n"]
    rows = db.query(f"SELECT * FROM real_districts WHERE {w} ORDER BY risk DESC LIMIT ? OFFSET ?", params + [size, (page - 1) * size])
    return {"total": total, "items": clean(rows), "states": [r["state"] for r in db.query("SELECT DISTINCT state FROM real_districts ORDER BY 1")]}


@app.get("/api/real/district/{lgd}")
def real_district(lgd: int):
    m = _real_meta()
    d = db.query_one("SELECT * FROM real_districts WHERE lgd_dist=?", (lgd,))
    if not d:
        raise HTTPException(404, "District not found")
    peers = db.read_df("SELECT * FROM real_districts WHERE state=?", (d["state"],))
    cols = list(m["indicators"])
    return {"district": clean([d])[0], "meta": m,
            "state_median": {c: (None if peers[c].isna().all() else float(peers[c].median())) for c in cols + ["avg_days_per_hh", "over100_nondrought_pct"]},
            "rank_in_state": int((peers.risk > d["risk"]).sum() + 1), "state_districts": int(len(peers))}


@app.get("/api/sources")
def sources():
    from .data import scraper
    return scraper.status()


# ------------------------------------------------------------------ Sahayak assistant
class ChatIn(BaseModel):
    message: str
    history: list[dict] = []
    lang: str = "en"
    use_llm: bool = True


@app.post("/api/chat")
def chat(body: ChatIn):
    if not body.message.strip():
        raise HTTPException(400, "Empty message")
    return sahayak.answer(body.message.strip()[:1000], body.history[-6:], body.lang, body.use_llm)


@app.post("/api/chat/stream")
def chat_stream(body: ChatIn):
    if not sahayak.llm_status()["available"]:
        raise HTTPException(503, "Local AI model is not running (start Ollama)")
    return StreamingResponse(sahayak.stream(body.message.strip()[:1000], body.history[-4:], body.lang),
                             media_type="text/plain; charset=utf-8")


# ------------------------------------------------------------------ built website (single-link deployment)
# When frontend/dist exists (production build), serve it from the same server so the whole portal is one URL.
from pathlib import Path as _Path  # noqa: E402

from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from .config import REPO_DIR  # noqa: E402

_DIST = _Path(__import__("os").getenv("MW_FRONTEND_DIST", REPO_DIR / "frontend" / "dist"))
if (_DIST / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        f = (_DIST / path).resolve()
        if path and f.is_file() and _DIST.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(_DIST / "index.html")       # client-side routes (React Router)
