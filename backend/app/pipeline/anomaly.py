"""Unsupervised risk scoring (Isolation Forest) + deterministic red-flag rules + explanations.

Design choices (defend these in the viva):
* No labels exist in real data, so we *score and rank* instead of classifying.
* One-sided clipping: for "higher is riskier" features, values below the peer median are clipped
  to the median, so a worker who simply worked fewer days is not called anomalous.
* log1p on heavy-tailed counts, because Isolation Forest splits uniformly between min and max.
* Explanation = per-record perturbation: replace one feature with the population median and
  measure how much the anomaly score drops. Large drop => that feature drove the flag.
  This is model-faithful (it queries the same model) and cheap, unlike SHAP on IF.
* Rules catch things that are wrong by definition (double-booked weeks, duplicate payments).
  The final flag = IF top-percentile OR any rule. Both parts are reported separately.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from ..config import FLAG_PERCENTILE

WORKER_MODEL_COLS = ["overlap_weeks", "full_attendance_ratio", "acct_shared_cards", "foreign_acct_ratio",
                     "duplicate_txns", "aadhaar_unseeded", "batch_registration", "hh_days", "total_days", "n_mates"]
WORK_MODEL_COLS = ["productivity_ratio", "measured_vs_sanctioned", "full_att_share", "shared_acct_share",
                   "overlap_share", "pd_per_week"]
LOG_COLS = {"acct_shared_cards", "duplicate_txns", "batch_registration", "overlap_weeks", "hh_days", "total_days", "pd_per_week"}
TWO_SIDED = {"productivity_ratio"}   # both too-high and too-low output is suspicious


def _transform(df: pd.DataFrame, cols: list[str], medians: pd.Series) -> np.ndarray:
    X = df[cols].astype(float).copy()
    for c in cols:
        if c in TWO_SIDED:
            X[c] = np.abs(np.log(np.clip(X[c], 1e-3, None)))
        else:
            X[c] = np.maximum(X[c], medians[c])
        if c in LOG_COLS:
            X[c] = np.log1p(X[c])
    return X.to_numpy()


def score(df: pd.DataFrame, cols: list[str], seed: int = 0) -> tuple[pd.DataFrame, dict]:
    """Return df + if_score (raw), if_pct (0-100 percentile), contributions per feature."""
    medians = df[cols].median()
    if "productivity_ratio" in cols:
        medians["productivity_ratio"] = 1.0
    X = _transform(df, cols, medians)
    model = IsolationForest(n_estimators=300, max_samples=min(512, len(df)), contamination="auto", random_state=seed)
    model.fit(X)
    raw = -model.score_samples(X)                         # higher = more anomalous
    out = df.copy()
    out["if_score"] = raw
    out["if_pct"] = pd.Series(raw).rank(pct=True).to_numpy() * 100

    ref = _transform(pd.DataFrame([medians]), cols, medians)[0]
    contrib = np.zeros_like(X)
    for j in range(len(cols)):
        Xp = X.copy()
        Xp[:, j] = ref[j]
        contrib[:, j] = raw - (-model.score_samples(Xp))
    for j, c in enumerate(cols):
        out[f"c_{c}"] = contrib[:, j]
    return out, {"medians": medians.to_dict(), "n": len(df), "n_estimators": 300}


def explain(row: pd.Series, cols: list[str], docs: dict, medians: dict, rules: list[str], k: int = 3) -> list[dict]:
    reasons = [{"kind": "rule", "feature": r.split(":")[0], "text": r.split(":", 1)[1].strip(), "weight": None} for r in rules]
    pairs = sorted(((row[f"c_{c}"], c) for c in cols), reverse=True)
    for w, c in pairs[:k]:
        if w <= 0.005:
            continue
        label, pattern, tpl = docs[c]
        txt = tpl.format(v=row[c], m=medians.get(c, 0))
        if any(r["feature"] == c for r in reasons):
            continue
        reasons.append({"kind": "model", "feature": c, "pattern": pattern, "text": txt[0].upper() + txt[1:], "weight": round(float(w), 4)})
    return reasons


def worker_rules(r: pd.Series) -> list[str]:
    out = []
    if r.overlap_weeks >= 1:
        out.append(f"overlap_weeks: Booked for more than 6 days in one week across worksites ({int(r.overlap_weeks)} week(s)) - physically impossible")
    if r.duplicate_txns >= 1:
        out.append(f"duplicate_txns: Paid twice for the same muster roll ({int(r.duplicate_txns)} extra transaction(s))")
    if r.acct_shared_cards >= 2:
        out.append(f"acct_shared_cards: Wage account shared with {int(r.acct_shared_cards)} other job cards")
    if r.foreign_acct_ratio > 0.2:
        out.append(f"foreign_acct_ratio: {r.foreign_acct_ratio:.0%} of wages went to an account not registered to this worker")
    # NOTE: household over the 100-day cap is a model feature, not a hard rule - it is a household-level
    # fact and would wrongly put every family member on the case list.
    return out


def work_rules(r: pd.Series) -> list[str]:
    out = []
    if r.productivity_ratio > 1.5:
        out.append(f"productivity_ratio: Measured output is {r.productivity_ratio:.1f}x what the recorded labour could produce")
    elif 0 < r.productivity_ratio < 0.6:
        out.append(f"productivity_ratio: Labour paid is {1 / r.productivity_ratio:.1f}x what the measured output needed")
    if r.measured_vs_sanctioned > 1.25:
        out.append(f"measured_vs_sanctioned: Measured quantity is {r.measured_vs_sanctioned:.0%} of sanctioned quantity")
    if r.overlap_share > 0.1:
        out.append(f"overlap_share: {r.overlap_share:.0%} of person-days from workers double-booked at another site")
    return out


def finalize(df: pd.DataFrame, rules_fn, flag_pct: float = FLAG_PERCENTILE) -> pd.DataFrame:
    df = df.copy()
    df["rules"] = df.apply(rules_fn, axis=1)
    df["n_rules"] = df.rules.str.len()
    df["flag_model"] = df.if_pct >= flag_pct
    df["flag_rule"] = df.n_rules > 0
    df["flagged"] = df.flag_model | df.flag_rule
    # composite 0-100: model percentile, raised to >= 85 when a hard rule fires
    df["risk"] = np.where(df.flag_rule, np.maximum(df.if_pct, np.minimum(99, 80 + 5 * df.n_rules)), df.if_pct).round(1)
    # High = flagged (top model percentile or a hard rule); Medium = watch-list (80th-95th pct); Low = rest
    df["band"] = np.where(df.flagged, "High", np.where(df.risk >= 80, "Medium", "Low"))
    return df
