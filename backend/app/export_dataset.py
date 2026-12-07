"""Write the project's datasets as plain CSV files under dataset/ (for examiners / reproducibility).

    python -m app.export_dataset            # synthetic (seed 42) + processed real district scores

dataset/synthetic/   the demonstration record chain WITH ground-truth labels (gt_* columns)
dataset/real/raw/    official district aggregates as downloaded (written by app.data.realdata)
dataset/real/processed/real_district_indicators.csv   indicators + risk + reasons for 690 districts
"""
from __future__ import annotations

import argparse
import json

from . import db
from .config import DATASET_DIR
from .data.generate import generate


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    syn = DATASET_DIR / "synthetic"
    syn.mkdir(parents=True, exist_ok=True)
    tables = generate(seed=a.seed)
    for name, df in tables.items():
        if name == "workers":
            df = df.assign(aadhaar_seeded=df.aadhaar_seeded.astype(int))
        df.to_csv(syn / f"{name}.csv", index=False)
        print(f"synthetic/{name}.csv  {len(df):>7,d} rows")

    if db.table_exists("real_districts"):
        out = DATASET_DIR / "real" / "processed"
        out.mkdir(parents=True, exist_ok=True)
        df = db.read_df("SELECT * FROM real_districts ORDER BY risk DESC")
        df["reasons"] = df.reasons.map(lambda s: " | ".join(r["text"] for r in json.loads(s)))
        df.insert(0, "rank", range(1, len(df) + 1))
        df = df.drop(columns=[c for c in ("if_pct",) if c in df.columns])
        df.round(4).to_csv(out / "real_district_indicators.csv", index=False)
        print(f"real/processed/real_district_indicators.csv  {len(df)} districts")
    else:
        print("real_districts not in DB - run: python -m app.data.realdata")


if __name__ == "__main__":
    main()
