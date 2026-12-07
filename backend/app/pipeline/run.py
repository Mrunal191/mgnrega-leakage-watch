"""End-to-end pipeline: raw tables -> features -> scores -> explanations -> rings -> aggregates -> DB.

    python -m app.pipeline.run              # synthetic demo dataset (default)
    python -m app.pipeline.run --seed 7     # a different synthetic draw
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import time

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from .. import db
from ..config import FLAG_PERCENTILE, WAGE_RATE
from ..data.generate import generate
from . import anomaly, features, network

RAW_TABLES = ["districts", "blocks", "panchayats", "officials", "job_cards", "workers", "works",
              "muster_rolls", "attendance", "payments"]


def _payment_flags(t, ws_cols) -> pd.DataFrame:
    """Mark individual payments that are tied to a concrete red flag."""
    p = t["payments"].merge(t["muster_rolls"][["msr_no", "work_id", "week"]], on="msr_no")
    p = p.merge(t["workers"][["worker_id", "job_card_no", "account_no"]].rename(columns={"account_no": "reg_acct"}), on="worker_id")
    p = p.sort_values(["worker_id", "week", "msr_no", "txn_id"])
    wdays = p.amount / WAGE_RATE
    week_days = wdays.groupby([p.worker_id, p.week]).transform("sum")
    first_msr = p.groupby(["worker_id", "week"]).msr_no.transform("first")
    p["s_overlap"] = (week_days > 6) & (p.msr_no != first_msr)
    p["s_duplicate"] = p.duplicated(["worker_id", "msr_no"], keep="first")
    p["s_foreign"] = p.account_no != p.reg_acct
    cards = p.groupby("account_no").job_card_no.nunique()
    p["s_shared"] = p.account_no.map(cards) >= 3
    p["suspicious"] = p[["s_overlap", "s_duplicate", "s_foreign", "s_shared"]].any(axis=1)
    return p


def _metrics(y, score, flag) -> dict:
    y = np.asarray(y).astype(int); flag = np.asarray(flag).astype(bool)
    tp = int((flag & (y == 1)).sum()); fp = int((flag & (y == 0)).sum()); fn = int((~flag & (y == 1)).sum())
    prec = tp / max(1, tp + fp); rec = tp / max(1, tp + fn)
    return {"roc_auc": round(float(roc_auc_score(y, score)), 4) if 0 < y.sum() < len(y) else None,
            "avg_precision": round(float(average_precision_score(y, score)), 4) if y.sum() else None,
            "precision": round(prec, 4), "recall": round(rec, 4),
            "f1": round(2 * prec * rec / max(1e-9, prec + rec), 4), "tp": tp, "fp": fp, "fn": fn,
            "n_flagged": int(flag.sum()), "n_positive": int(y.sum()), "n": int(len(y))}


def run(seed: int = 42, tables: dict | None = None, db_path=None, verbose: bool = True, dataset: str | None = None) -> dict:
    t0 = time.time()
    log = (lambda *a: print(*a, flush=True)) if verbose else (lambda *a: None)
    t = tables or generate(seed=seed)
    log(f"[1/6] data: {len(t['workers']):,} workers, {len(t['works']):,} works, {len(t['payments']):,} payments")

    wf = features.worker_features(t)
    kf = features.work_features(t, wf)
    log("[2/6] features built")

    ws, wmeta = anomaly.score(wf, anomaly.WORKER_MODEL_COLS, seed=0)
    ws = anomaly.finalize(ws, anomaly.worker_rules)
    ks, kmeta = anomaly.score(kf, anomaly.WORK_MODEL_COLS, seed=0)
    ks = anomaly.finalize(ks, anomaly.work_rules)
    log(f"[3/6] isolation forest: {int(ws.flagged.sum())} workers, {int(ks.flagged.sum())} works flagged")

    # ---- amount under review
    p = _payment_flags(t, ws)
    susp = p[p.suspicious].groupby("worker_id").amount.sum()
    ws["signal_amount"] = ws.worker_id.map(susp).fillna(0)
    ws["amount_under_review"] = np.where(ws.flagged, np.where(ws.signal_amount > 0, ws.signal_amount, ws.total_paid), 0)
    ex = np.where(ks.productivity_ratio > 1.5, 1 - 1 / ks.productivity_ratio.clip(lower=1e-9), 0)
    ks["amount_under_review"] = np.where(ks.flagged, ex * (ks.material_amount + ks.wages_paid), 0).round(0)
    ks.loc[ks.flagged & (ks.productivity_ratio < 0.6), "labour_excess"] = (
        (1 - ks.productivity_ratio) * ks.wages_paid).round(0)
    ks["labour_excess"] = ks.get("labour_excess", 0).fillna(0)

    # ---- explanations
    wmed, kmed = wmeta["medians"], kmeta["medians"]
    ws["reasons"] = [json.dumps(anomaly.explain(r, anomaly.WORKER_MODEL_COLS, features.WORKER_FEATURES, wmed, r.rules))
                     for _, r in ws.iterrows()]
    ks["reasons"] = [json.dumps(anomaly.explain(r, anomaly.WORK_MODEL_COLS, features.WORK_FEATURES, kmed, r.rules))
                     for _, r in ks.iterrows()]
    log("[4/6] explanations generated")

    rings, rnodes, redges = network.detect_rings(t, ws)
    ring_of_worker = {}
    for _, n in rnodes[rnodes.kind == "worker"].iterrows() if len(rnodes) else []:
        ring_of_worker[n.label] = n.ring_id
    ws["ring_id"] = ws.worker_id.map(ring_of_worker)
    log(f"[5/6] network: {len(rings)} candidate rings")

    # ---- geography + aggregates
    geo = (t["panchayats"].merge(t["blocks"], on="block_id").merge(t["districts"], on="district_id"))
    W = t["workers"][["worker_id", "name", "gender", "age", "account_no", "bank", "job_card_no", "gt_fraud", "gt_ring"]]
    worker_out = W.merge(ws.drop(columns=[c for c in ws.columns if c.startswith("c_")] + ["rules", "job_card_no"]), on="worker_id")
    worker_out = worker_out.merge(geo[["gp_id", "panchayat", "block_id", "block", "district_id", "district"]], on="gp_id")
    K = t["works"][["work_id", "name", "mate_id", "ta_id", "start_date", "end_date", "status", "gt_fraud"]]
    work_out = K.merge(ks.drop(columns=[c for c in ks.columns if c.startswith("c_")] + ["rules"]), on="work_id")
    work_out = work_out.merge(geo[["gp_id", "panchayat", "block_id", "block", "district_id", "district"]], on="gp_id")

    pr = p.merge(t["muster_rolls"][["msr_no", "period_to"]], on="msr_no")
    pr["delay_days"] = (pd.to_datetime(pr.credit_date) - pd.to_datetime(pr.period_to)).dt.days
    pr["gp_id"] = pr.work_id.map(t["works"].set_index("work_id").gp_id)
    pr["late"] = (pr.delay_days > 15).astype(float)

    def agg(keys: list[str]) -> pd.DataFrame:
        w = worker_out.groupby(keys).agg(workers=("worker_id", "count"), flagged_workers=("flagged", "sum"),
                                         worker_under_review=("amount_under_review", "sum"), avg_worker_risk=("risk", "mean"))
        k = work_out.groupby(keys).agg(works=("work_id", "count"), flagged_works=("flagged", "sum"),
                                       material=("material_amount", "sum"), work_under_review=("amount_under_review", "sum"))
        pk = pr.merge(geo[["gp_id"] + [c for c in keys if c != "gp_id"]], on="gp_id").groupby(keys)
        d = pd.DataFrame({"wages": pk.amount.sum(), "avg_delay_days": pk.delay_days.mean(),
                          "delayed_pct": pk.late.mean() * 100})
        out = w.join(k).join(d).reset_index()
        out["expenditure"] = out.wages + out.material
        out["amount_under_review"] = out.worker_under_review + out.work_under_review
        out["exposure_pct"] = (100 * out.amount_under_review / out.expenditure.clip(lower=1)).round(2)
        out["band"] = pd.cut(out.exposure_pct, [-1, 3, 7, 1000], labels=["Low", "Medium", "High"]).astype(str)
        out["rings"] = out[keys[-1]].map(lambda v: 0)
        return out.round(2)

    gp_stats = agg(["district_id", "district", "block_id", "block", "gp_id", "panchayat"])
    blk_stats = agg(["district_id", "district", "block_id", "block"])
    dist_stats = agg(["district_id", "district"])
    rings = rings.merge(geo[["gp_id", "block", "district"]], on="gp_id", how="left")   # keeps columns even if empty
    if len(rings):
        rc =rings.groupby("gp_id").size()
        gp_stats["rings"] = gp_stats.gp_id.map(rc).fillna(0).astype(int)
        blk_stats["rings"] = blk_stats.block.map(rings.groupby("block").size()).fillna(0).astype(int)
        dist_stats["rings"] = dist_stats.district.map(rings.groupby("district").size()).fillna(0).astype(int)

    # ---- evaluation against planted ground truth (synthetic data only)
    evaluation = {}
    if "gt_fraud" in worker_out and worker_out.gt_fraud.notna().all():   # real imports have no labels -> skip
        yw = worker_out.gt_fraud != "none"
        evaluation["workers"] = {
            "hybrid (model OR rules)": _metrics(yw, worker_out.risk, worker_out.flagged),
            "isolation forest only": _metrics(yw, worker_out.if_score, worker_out.flag_model),
            "rules only": _metrics(yw, worker_out.n_rules, worker_out.flag_rule),
            "recall_by_type": {k: round(float(worker_out.loc[worker_out.gt_fraud == k, "flagged"].mean()), 4)
                               for k in sorted(worker_out.gt_fraud.unique()) if k != "none"},
            "precision_at_100": round(float(yw[worker_out.risk.rank(ascending=False, method="first") <= 100].mean()), 4),
        }
        yk = work_out.gt_fraud != "none"
        evaluation["works"] = {
            "hybrid (model OR rules)": _metrics(yk, work_out.risk, work_out.flagged),
            "isolation forest only": _metrics(yk, work_out.if_score, work_out.flag_model),
            "rules only": _metrics(yk, work_out.n_rules, work_out.flag_rule),
            "recall_by_type": {k: round(float(work_out.loc[work_out.gt_fraud == k, "flagged"].mean()), 4)
                               for k in sorted(work_out.gt_fraud.unique()) if k != "none"},
        }
        gt_mates = set(t["officials"].dropna(subset=["gt_ring"]).official_id)
        strong = rings[rings.score >= 50] if len(rings) else rings
        hit = strong.lead_mate.isin(gt_mates) if len(strong) else pd.Series(dtype=bool)
        evaluation["rings"] = {"planted_rings": len(gt_mates), "reported_rings_score_ge_50": int(len(strong)),
                               "precision": round(float(hit.mean()), 4) if len(strong) else None,
                               "recall": round(len(set(strong.lead_mate) & gt_mates) / max(1, len(gt_mates)), 4),
                               "all_candidates": int(len(rings))}
        gt_amt = float(t["payments"].loc[t["payments"].gt_fraud != "none", "amount"].sum())
        caught = float(p.loc[(p.gt_fraud != "none") & p.worker_id.isin(set(worker_out.loc[worker_out.flagged, "worker_id"])), "amount"].sum())
        evaluation["amount"] = {"planted_leakage_wages": gt_amt, "leakage_wages_in_flagged_workers": caught,
                                "coverage": round(caught / max(1, gt_amt), 4)}
        for g in ("workers", "works"):
            h = evaluation[g]["hybrid (model OR rules)"]
            log(f"      eval {g}: P={h['precision']:.2f} R={h['recall']:.2f} AUC={h['roc_auc']}")
        log(f"      eval rings: {evaluation['rings']}")

    # ---- persist
    meta = {"run_at": dt.datetime.now().isoformat(timespec="seconds"), "dataset": dataset or ("synthetic" if tables is None else "imported"),
            "seed": seed, "wage_rate": WAGE_RATE, "flag_percentile": FLAG_PERCENTILE, "seconds": round(time.time() - t0, 1),
            "financial_year": "2025-26",
            "worker_features": {k: {"label": v[0], "pattern": v[1]} for k, v in features.WORKER_FEATURES.items() if k in anomaly.WORKER_MODEL_COLS},
            "work_features": {k: {"label": v[0], "pattern": v[1]} for k, v in features.WORK_FEATURES.items()},
            "worker_medians": wmed, "work_medians": kmed, "evaluation": evaluation,
            "totals": {"workers": int(len(worker_out)), "flagged_workers": int(worker_out.flagged.sum()),
                       "works": int(len(work_out)), "flagged_works": int(work_out.flagged.sum()),
                       "rings": int((rings.score >= 50).sum()) if len(rings) else 0,
                       "expenditure": float(dist_stats.expenditure.sum()),
                       "amount_under_review": float(dist_stats.amount_under_review.sum()),
                       "panchayats": int(len(gp_stats)), "districts": int(len(dist_stats)), "blocks": int(len(blk_stats)),
                       "households": int(t["job_cards"].shape[0]), "payments": int(len(t["payments"]))}}
    for c in ("flagged", "flag_model", "flag_rule"):
        worker_out[c] = worker_out[c].astype(int); work_out[c] = work_out[c].astype(int)
    out_tables = {k: t[k] for k in RAW_TABLES}
    out_tables["payments"] = p.drop(columns=["reg_acct"]).assign(**{c: p[c].astype(int) for c in ["s_overlap", "s_duplicate", "s_foreign", "s_shared", "suspicious"]})
    out_tables["workers"] = t["workers"].assign(aadhaar_seeded=t["workers"].aadhaar_seeded.astype(int))
    out_tables.update({"worker_scores": worker_out, "work_scores": work_out, "rings": rings, "ring_nodes": rnodes,
                       "ring_edges": redges, "gp_stats": gp_stats, "block_stats": blk_stats, "district_stats": dist_stats,
                       "meta": pd.DataFrame([{"key": "run", "value": json.dumps(meta, default=float)}])})
    db.write_tables(out_tables, db_path)
    db.ensure_app_tables(db_path)
    _sync_cases(worker_out, work_out, rings, db_path)
    with db.session(db_path) as con:
        for sql in ["CREATE INDEX IF NOT EXISTS ix_ws_gp ON worker_scores(gp_id)", "CREATE INDEX IF NOT EXISTS ix_ks_gp ON work_scores(gp_id)",
                    "CREATE INDEX IF NOT EXISTS ix_att_w ON attendance(worker_id)", "CREATE INDEX IF NOT EXISTS ix_att_m ON attendance(msr_no)",
                    "CREATE INDEX IF NOT EXISTS ix_pay_w ON payments(worker_id)", "CREATE INDEX IF NOT EXISTS ix_mr_w ON muster_rolls(work_id)",
                    "CREATE INDEX IF NOT EXISTS ix_rn ON ring_nodes(ring_id)", "CREATE INDEX IF NOT EXISTS ix_re ON ring_edges(ring_id)"]:
            con.execute(sql)
    log(f"[6/6] saved to database in {time.time() - t0:.1f}s")
    return meta


def _sync_cases(ws: pd.DataFrame, ks: pd.DataFrame, rings: pd.DataFrame, db_path=None) -> None:
    """Create audit cases for high-priority items; keep officer status/remarks across re-runs."""
    now = dt.datetime.now().isoformat(timespec="seconds")
    rows = []
    for _, r in ws[(ws.flagged == 1) & (ws.risk >= 90)].iterrows():
        rows.append((f"C-{r.worker_id}", "worker", r.worker_id, f"Worker {r['name']} ({r.job_card_no})", r.district, r.block,
                     r.panchayat, float(r.risk), float(r.amount_under_review)))
    for _, r in ks[ks.flagged == 1].iterrows():
        rows.append((f"C-{r.work_id}", "work", r.work_id, r["name"], r.district, r.block, r.panchayat, float(r.risk),
                     float(r.amount_under_review + r.labour_excess)))
    for _, r in (rings[rings.score >= 50].iterrows() if len(rings) else []):
        rows.append((f"C-{r.ring_id}", "ring", r.ring_id, f"Collusion ring led by mate {r.lead_mate_name} ({r.lead_mate})",
                     r.district, r.block, r.panchayat, float(r.score), float(r.amount_under_review)))
    with db.session(db_path) as con:
        live = {c[0] for c in rows}
        old = {r[0] for r in con.execute("SELECT case_id FROM cases WHERE status='Open' AND remarks IS NULL")}
        for cid in old - live:
            con.execute("DELETE FROM cases WHERE case_id=?", (cid,))
        for r in rows:
            con.execute("""INSERT INTO cases(case_id, entity_type, entity_id, title, district, block, panchayat, risk, amount_at_risk,
                           status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?, 'Open', ?, ?)
                           ON CONFLICT(case_id) DO UPDATE SET risk=excluded.risk, amount_at_risk=excluded.amount_at_risk""",
                        (*r, now, now))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    m = run(seed=a.seed)
    print(json.dumps(m["totals"], indent=2))
