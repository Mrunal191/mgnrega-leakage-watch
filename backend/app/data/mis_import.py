"""Import a real MIS report export (CSV/XLSX, one row per panchayat or block) and score it.

Real MIS reports are aggregates, not individual muster rolls, so this module runs a
*unit-level* Isolation Forest on indicators that CAG/social audits use as red flags:

  avg_days_per_hh        person-days / households worked      (very high = possible inflation)
  pct_hh_100_days        share of households reaching 100 days (very high = suspicious)
  wage_per_personday     wage expenditure / person-days        (far from the notified rate = data issue)
  material_share         material / (wage + material)          (> 40% breaks the 60:40 norm)
  pct_payment_delayed    share of payments after 15 days       (grievance signal)
  completion_rate        works completed / works taken up      (very low = abandoned / ghost works)

Column names differ between reports, so each indicator is matched by keywords (see COLMAP).
Only indicators whose source columns are found are used; the log records what was mapped.

    python -m app.data.mis_import data/raw/my_report.xlsx [--level panchayat]
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from .. import db

COLMAP = {
    "unit": [r"panchayat", r"gram", r"\bgp\b", r"block", r"district", r"name"],
    "households": [r"household.*(worked|provided|employment)", r"no\.? of hh", r"households"],
    "persondays": [r"person ?days", r"persondays"],
    "hh_100": [r"100 days", r"completed 100"],
    "wage_exp": [r"wage.*(exp|paid)", r"unskilled.*exp"],
    "material_exp": [r"material.*(exp|skilled)", r"material"],
    "payments_total": [r"total.*(transaction|payment|fto)"],
    "payments_delayed": [r"(delay|beyond 15|after 15|late)"],
    "works_taken": [r"works? (taken|started)|total works"],
    "works_completed": [r"works? completed|completed works"],
}


def _find(cols, patterns):
    for p in patterns:
        for c in cols:
            if re.search(p, str(c).lower()):
                return c
    return None


def load(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path) if path.suffix.lower() in (".xls", ".xlsx") else pd.read_csv(path)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [" ".join(str(x) for x in c if "Unnamed" not in str(x)) for c in df.columns]
    return df.dropna(how="all")


def score(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    cols = list(df.columns)
    mapped = {k: _find(cols, v) for k, v in COLMAP.items()}
    num = lambda k: pd.to_numeric(df[mapped[k]], errors="coerce") if mapped.get(k) else None
    out = pd.DataFrame({"unit": df[mapped["unit"]].astype(str) if mapped["unit"] else df.index.astype(str)})
    hh, pdays = num("households"), num("persondays")
    if hh is not None and pdays is not None:
        out["avg_days_per_hh"] = pdays / hh.replace(0, np.nan)
    if hh is not None and num("hh_100") is not None:
        out["pct_hh_100_days"] = 100 * num("hh_100") / hh.replace(0, np.nan)
    if pdays is not None and num("wage_exp") is not None:
        out["wage_per_personday"] = num("wage_exp") / pdays.replace(0, np.nan)
    if num("wage_exp") is not None and num("material_exp") is not None:
        out["material_share"] = 100 * num("material_exp") / (num("wage_exp") + num("material_exp")).replace(0, np.nan)
    if num("payments_total") is not None and num("payments_delayed") is not None:
        out["pct_payment_delayed"] = 100 * num("payments_delayed") / num("payments_total").replace(0, np.nan)
    if num("works_taken") is not None and num("works_completed") is not None:
        out["completion_rate"] = 100 * num("works_completed") / num("works_taken").replace(0, np.nan)
    out = out[~out.unit.str.lower().str.contains("total|grand", na=False)]
    feats = [c for c in out.columns if c != "unit"]
    if not feats or len(out) < 8:
        raise ValueError(f"Not enough usable columns/rows. Mapped: {mapped}")
    X = out[feats].fillna(out[feats].median())
    # two-sided: distance from the median in robust units
    Z = ((X - X.median()) / (X.quantile(0.75) - X.quantile(0.25)).replace(0, 1)).abs()
    m = IsolationForest(n_estimators=300, random_state=0).fit(Z)
    out["anomaly"] = -m.score_samples(Z)
    out["risk"] = (out.anomaly.rank(pct=True) * 100).round(1)
    out["top_reasons"] = Z.apply(lambda r: "; ".join(f"{c} unusual ({X.loc[r.name, c]:.1f} vs median {X[c].median():.1f})"
                                                     for c in r.sort_values(ascending=False).index[:2]), axis=1)
    return out.sort_values("risk", ascending=False), {k: v for k, v in mapped.items() if v}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--level", default="panchayat")
    a = ap.parse_args()
    path = Path(a.file)
    scored, mapped = score(load(path))
    scored["level"] = a.level
    scored["source_file"] = path.name
    db.write_tables({"mis_scores": scored})
    with db.session() as con:
        con.execute("CREATE TABLE IF NOT EXISTS mis_import_log (at TEXT, file TEXT, rows INTEGER, mapped TEXT)")
        con.execute("INSERT INTO mis_import_log VALUES (?,?,?,?)", (dt.datetime.now().isoformat(timespec="seconds"),
                                                                   path.name, len(scored), str(mapped)))
    print(f"Imported {len(scored)} units from {path.name}; mapped columns: {mapped}")
    print(scored.head(10).to_string())


if __name__ == "__main__":
    main()
