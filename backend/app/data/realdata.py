"""REAL MGNREGA data: district-level indicators for all of India, FY 2025-26.

Source: Ministry of Rural Development MGNREGA MIS figures, published as open map services on
ESRI India "Living Atlas" (https://livingatlas.esri.in/server1/rest/services/MGNREGA). These are
public ArcGIS REST endpoints (no login, no captcha). Data is cached to dataset/real/raw/esri_*.csv.

The figures are district AGGREGATES, so this module does not identify individuals. It ranks
districts by *process-risk indicators* that CAG / social audits associate with leakage, using the
same Isolation Forest + per-record explanation method as the record-level pipeline.

    python -m app.data.realdata            # download (or use cache) + score + save to DB
    python -m app.data.realdata --refresh  # force re-download
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import time

import httpx
import numpy as np
import pandas as pd

from .. import db
from ..config import REAL_RAW_DIR as RAW_DIR
from ..pipeline import anomaly

BASE = "https://livingatlas.esri.in/server1/rest/services/MGNREGA"
LAYERS = {
    "progress": ("IN_DT_ProgressReport", "lgd_dist"),
    "muster": ("IN_DT_EMusterRollAndWageListReport", "lgd_dist"),
    "deleted": ("IN_DT_DeletedJobCardApplicantsWithACNoPhotosUploaded", "lgd_district_code"),
    "joint": ("IN_DT_JointAccountDetail", "lgd_dist"),
    "period": ("IN_DT_EmploymentProvidedPeriodWise", "lgd_dist"),
    "pattern": ("IN_DT_EmploymentPatternDuringTheYear", None),
}
MONTHS = ["april", "may", "june", "july", "august", "september", "october", "november", "december", "january", "february", "march"]

# indicator -> (label, leakage pattern, explanation template)  [higher value = riskier]
INDICATORS = {
    "zero_att_mr_pct": ("Muster rolls issued with zero attendance", "Muster roll manipulation",
                        "{v:.1f}% of unskilled muster rolls were issued but show zero attendance (national median {m:.1f}%)"),
    "deleted_mr_pct": ("Muster rolls deleted", "Muster roll manipulation",
                       "{v:.1f}% of issued muster rolls were deleted (national median {m:.1f}%)"),
    "mr_without_wagelist_pct": ("Filled muster rolls not in a wage list", "Payment chain gap",
                                "{v:.1f}% of filled muster rolls are not covered by a wage list (national median {m:.1f}%)"),
    "jc_deleted_pct": ("Job cards deleted this year", "Ghost / fake job cards",
                       "{v:.1f}% of registered households had job cards deleted this year (national median {m:.1f}%)"),
    "big_joint_acct_per_10k_hh": ("Joint accounts with 7+ members per 10k HH", "Diverted payments",
                                  "{v:.1f} joint accounts with 7 or more members per 10,000 households (national median {m:.1f})"),
    "over100_vs_state": ("HH above 100 days (non-drought) vs state norm", "Inflated person-days",
                         "{v:+.2f} percentage points more households above 100 days (outside drought areas) than the state's median district"),
    "days_vs_state": ("Avg days per HH vs state norm", "Inflated person-days",
                      "average days per employed household are {v:.2f}x the state's median district"),
    "month_spike": ("Peak month vs median month (households)", "Year-end / one-off inflation",
                    "peak month employment is {v:.1f}x the median month (national median {m:.1f}x)"),
}


def _fetch_layer(service: str) -> pd.DataFrame:
    url = f"{BASE}/{service}/MapServer/0/query"
    rows, offset = [], 0
    while True:
        for attempt in range(4):
            try:
                r = httpx.get(url, timeout=90, params={"where": "1=1", "outFields": "*", "returnGeometry": "false",
                                                        "resultOffset": offset, "resultRecordCount": 1000, "f": "json"})
                r.raise_for_status()
                js = r.json()
                if "error" in js:
                    raise RuntimeError(js["error"])
                break
            except Exception:
                if attempt == 3:
                    raise
                time.sleep(4 * (attempt + 1))
        feats = [f["attributes"] for f in js.get("features", [])]
        rows += feats
        if not js.get("exceededTransferLimit") or not feats:
            break
        offset += len(feats)
        time.sleep(1)
    return pd.DataFrame(rows)


def download(refresh: bool = False) -> dict[str, pd.DataFrame]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    out = {}
    for key, (service, _) in LAYERS.items():
        f = RAW_DIR / f"esri_{service}.csv"
        if f.exists() and not refresh:
            out[key] = pd.read_csv(f)
        else:
            print(f"  downloading {service} ...", flush=True)
            out[key] = _fetch_layer(service)
            out[key].to_csv(f, index=False)
            time.sleep(1)
        print(f"  {key:8s} {len(out[key]):>4d} districts  ({f.name})", flush=True)
    return out


def _norm(s: pd.Series) -> pd.Series:
    return s.astype(str).str.upper().str.replace(r"[^A-Z]", "", regex=True)


def _ratio(a, b, scale=100.0):
    a = pd.to_numeric(a, errors="coerce"); b = pd.to_numeric(b, errors="coerce")
    return (scale * a / b.where(b > 0)).astype(float)


def build(raw: dict[str, pd.DataFrame]) -> pd.DataFrame:
    p = raw["progress"].copy()
    df = p[["lgd_dist", "dist", "state", "reghh_26", "regper_26", "jcdelhh_26", "edmhh_26", "eavhh_26", "teavpd_26", "famc100_26"]].copy()
    for key in ("muster", "joint", "period"):
        d = raw[key].drop(columns=[c for c in ("dist", "state", "objectid", "uid", "census2011", "lgd_state", "reghh26", "regper26")
                                   if c in raw[key].columns], errors="ignore")
        df = df.merge(d, on="lgd_dist", how="left")
    dl = raw["deleted"].rename(columns={"lgd_district_code": "lgd_dist"})
    df = df.merge(dl[["lgd_dist", "workers_regis_tot", "workers_with_ac_nos_per", "workers_photo_perc", "workers_with_ac_nos_no",
                      "workers_photo_no"]], on="lgd_dist", how="left")
    pt = raw["pattern"].copy()
    pt["_k"] = _norm(pt["state"]) + "|" + _norm(pt["district"])
    mcols = [f"{m}_month_household" for m in MONTHS]
    pt = pt.drop_duplicates("_k")[["_k"] + mcols]
    df["_k"] = _norm(df["state"]) + "|" + _norm(df["dist"])
    df = df.merge(pt, on="_k", how="left").drop(columns="_k")

    ind = pd.DataFrame({"lgd_dist": df.lgd_dist, "district": df.dist.str.title(), "state": df.state.str.title()})
    ind["registered_hh"] = df.reghh_26
    ind["employed_hh"] = df.eavhh_26
    ind["persondays"] = df.teavpd_26
    ind["zero_att_mr_pct"] = _ratio(df.mrunszer26, df.mrunsisu26)
    ind["deleted_mr_pct"] = _ratio(df.mrunsdel26, df.mrunsisu26)
    ind["mr_without_wagelist_pct"] = (100 - _ratio(df.wagmrcov26, df.tmrunsfil26)).clip(lower=0)
    ind["jc_deleted_pct"] = _ratio(df.jcdelhh_26, df.reghh_26)
    # NOTE: the published "% workers with no account / no photo" fields do not equal count / registered workers
    # (e.g. Anantnag 207,416 / 458,064 = 45% but field says 82.95%), so their base is unclear. They are kept for
    # display only and NOT used in the model.
    ind["raw_no_account_field"] = pd.to_numeric(df.workers_with_ac_nos_per, errors="coerce")
    ind["raw_no_photo_field"] = pd.to_numeric(df.workers_photo_perc, errors="coerce")
    big = sum(pd.to_numeric(df[c], errors="coerce").fillna(0) for c in ("jtacbk7_26", "jtacbk9_26", "jtacpo7_26", "jtacpo9_26"))
    ind["big_joint_acct_per_10k_hh"] = _ratio(big, df.reghh_26, 1e4)
    over = sum(pd.to_numeric(df[c], errors="coerce").fillna(0) for c in ("thhe150_26", "tahhe150_26")) - \
        sum(pd.to_numeric(df[c], errors="coerce").fillna(0) for c in ("tdeae150_26", "tadeae150_26"))
    ind["over100_nondrought_pct"] = _ratio(over.clip(lower=0), df.tathhe_26)
    ind["avg_days_per_hh"] = _ratio(df.teavpd_26, df.eavhh_26, 1)
    # State policy changes the legitimate number of days (e.g. Maharashtra's own EGS, state-funded extra days in
    # Odisha / Chhattisgarh), so person-day indicators are compared with districts of the SAME state.
    act = ind.employed_hh.fillna(0) > 0
    st_over = ind[act].groupby("state").over100_nondrought_pct.median()
    st_days = ind[act].groupby("state").avg_days_per_hh.median()
    ind["over100_vs_state"] = ind.over100_nondrought_pct - ind.state.map(st_over)
    ind["days_vs_state"] = ind.avg_days_per_hh / ind.state.map(st_days)
    months = df[mcols].apply(pd.to_numeric, errors="coerce")
    nz = months.where(months > 0)
    ind["month_spike"] = (nz.max(axis=1) / nz.median(axis=1)).astype(float)
    ind["unmet_demand_pct"] = _ratio(pd.to_numeric(df.edmhh_26) - pd.to_numeric(df.eavhh_26), df.edmhh_26).clip(lower=0)
    ind["families_100_days"] = df.famc100_26
    for m in MONTHS:
        ind[f"m_{m}"] = months[f"{m}_month_household"]
    return ind


def score(ind: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    cols = list(INDICATORS)
    usable = ind[ind.employed_hh.fillna(0) > 0].copy()          # districts with MGNREGA activity
    coverage = {c: round(float(usable[c].notna().mean()), 3) for c in cols}
    X = usable.copy()
    X[cols] = X[cols].fillna(X[cols].median())                   # missing -> national median (neutral)
    scored, meta = anomaly.score(X, cols, seed=0)
    flag_cut = 95
    scored["flagged"] = (scored.if_pct >= flag_cut).astype(int)
    scored["risk"] = scored.if_pct.round(1)
    scored["band"] = np.where(scored.flagged == 1, "High", np.where(scored.risk >= 80, "Medium", "Low"))
    med = meta["medians"]
    scored["reasons"] = [json.dumps(anomaly.explain(r, cols, INDICATORS, med, [], k=3)) for _, r in scored.iterrows()]
    for c in cols:                                               # show real (not imputed) values
        scored[c] = usable[c].values
    scored = scored.drop(columns=[c for c in scored.columns if c.startswith("c_")] + ["if_score"])
    return scored.sort_values("risk", ascending=False), {"medians": med, "coverage": coverage, "flag_percentile": flag_cut}


def run(refresh: bool = False) -> dict:
    t0 = time.time()
    print("[real 1/3] downloading MGNREGA district layers (FY 2025-26)...", flush=True)
    raw = download(refresh)
    ind = build(raw)
    print(f"[real 2/3] {len(ind)} districts, {ind.state.nunique()} states/UTs; scoring...", flush=True)
    scored, meta = score(ind)
    states = scored.groupby("state").agg(districts=("lgd_dist", "count"), flagged=("flagged", "sum"),
                                         avg_risk=("risk", "mean"), employed_hh=("employed_hh", "sum"),
                                         persondays=("persondays", "sum")).reset_index()
    states["avg_risk"] = states.avg_risk.round(1)
    states = states.sort_values("avg_risk", ascending=False)
    info = {"fetched_at": dt.datetime.now().isoformat(timespec="seconds"), "financial_year": "2025-26",
            "source": BASE, "layers": {k: v[0] for k, v in LAYERS.items()},
            "districts": int(len(scored)), "flagged": int(scored.flagged.sum()), "states": int(states.shape[0]),
            "indicators": {k: {"label": v[0], "pattern": v[1]} for k, v in INDICATORS.items()}, **meta,
            "seconds": round(time.time() - t0, 1)}
    db.write_tables({"real_districts": scored, "real_states": states,
                     "real_meta": pd.DataFrame([{"key": "run", "value": json.dumps(info, default=float)}])})
    print(f"[real 3/3] saved. {info['flagged']} districts flagged (top 5%) in {info['seconds']}s", flush=True)
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    m = run(a.refresh)
    print(json.dumps({k: m[k] for k in ("districts", "flagged", "states", "coverage")}, indent=1))
    top = db.query("SELECT district, state, risk, reasons FROM real_districts ORDER BY risk DESC LIMIT 8")
    for r in top:
        print(f"{r['risk']:5.1f}  {r['district']}, {r['state']}: " + " | ".join(x["text"] for x in json.loads(r["reasons"])))
