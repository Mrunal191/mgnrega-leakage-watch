"""Robustness check: run the full pipeline on several independent synthetic draws and report
mean ± std of the key metrics. Results go to evaluation/robustness.json and .md.

    python -m app.evaluate --seeds 1 2 3 4 5
"""
from __future__ import annotations

import argparse
import json
import statistics as st
import tempfile
from pathlib import Path

from .config import BACKEND_DIR
from .data.generate import generate
from .pipeline.run import run

OUT = BACKEND_DIR.parent / "evaluation"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3, 4, 5])
    a = ap.parse_args()
    rows = []
    for s in a.seeds:
        tmp = Path(tempfile.mkdtemp()) / "eval.db"
        m = run(seed=s, tables=generate(seed=s), db_path=tmp, verbose=False)
        e = m["evaluation"]
        row = {"seed": s}
        for level in ("workers", "works"):
            for meth, key in (("hybrid (model OR rules)", "hybrid"), ("isolation forest only", "if"), ("rules only", "rules")):
                for metric in ("precision", "recall", "f1", "roc_auc"):
                    row[f"{level}.{key}.{metric}"] = e[level][meth][metric]
        row["rings.precision"] = e["rings"]["precision"]
        row["rings.recall"] = e["rings"]["recall"]
        row["amount.coverage"] = e["amount"]["coverage"]
        rows.append(row)
        print(f"seed {s}: workers F1 {row['workers.hybrid.f1']:.3f}  works F1 {row['works.hybrid.f1']:.3f}  "
              f"rings P/R {row['rings.precision']}/{row['rings.recall']}", flush=True)
    keys = [k for k in rows[0] if k != "seed"]
    summary = {k: {"mean": round(st.mean(r[k] for r in rows if r[k] is not None), 4),
                   "std": round(st.pstdev([r[k] for r in rows if r[k] is not None]), 4)} for k in keys}
    OUT.mkdir(exist_ok=True)
    (OUT / "robustness.json").write_text(json.dumps({"seeds": a.seeds, "runs": rows, "summary": summary}, indent=1))
    lines = ["# Robustness across synthetic seeds", "", f"Seeds: {a.seeds}. Each seed is an independent synthetic state "
             "(different people, works, rings). Metrics are against PLANTED leakage only - not real-world accuracy.", "",
             "| Metric | Mean | Std |", "|---|---:|---:|"]
    lines += [f"| {k} | {v['mean']:.3f} | {v['std']:.3f} |" for k, v in summary.items()]
    (OUT / "robustness.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
