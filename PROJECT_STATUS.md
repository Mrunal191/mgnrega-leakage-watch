# Project status — MGNREGA Leakage Watch

_Last updated: 2026-12-07_

## Done (built and tested on 2026-12-07)

| Part | Status | Evidence |
|---|---|---|
| Synthetic MIS-like dataset (5 districts, 20 blocks, 100 GPs, ~10k workers, ~53k payments) with 5 planted leakage patterns + hard negatives | ✅ | `app/data/generate.py` |
| Feature engineering (10 worker, 6 work features) | ✅ | `app/pipeline/features.py` |
| Isolation Forest + hard rules + per-record explanations | ✅ | `app/pipeline/anomaly.py` |
| Collusion rings (NetworkX + Louvain) | ✅ | 8/8 planted rings found, correct lead mate, 0 false rings (5 seeds) |
| Aggregates, amount under review, audit case auto-creation (officer remarks survive re-runs) | ✅ | `app/pipeline/run.py` |
| FastAPI backend (24 endpoints), demo officer login, CSV exports | ✅ | `app/main.py` |
| Sahayak assistant: data-grounded answers + streamed local LLM (Ollama qwen2.5:3b), Hindi/English | ✅ | `app/chat/` |
| React portal, government-portal design, 13 pages, Hindi toggle, A-/A/A+, high contrast | ✅ | screenshots checked desktop + 560px |
| Real data: scraper (logs + caches) and MIS Excel/CSV importer | ✅ code, ⚠ not yet run on a real export | `app/data/scraper.py`, `mis_import.py` |
| Tests | ✅ 15/15 pass | `pytest -q` |
| Robustness (5 seeds) | ✅ | `evaluation/robustness.md` |

## Key results (synthetic, planted leakage — NOT real-world accuracy)

5-seed mean: worker hybrid precision 0.66, recall 0.999, F1 0.80, ROC-AUC 0.98 · work hybrid F1 0.86 · rings P=R=1.0.
Rules alone are very precise on synthetic data (real data will be noisier); Isolation Forest adds recall for ghost
workers that trigger no hard rule.

## Known limitations / honest notes

- nrega.nic.in → nrega.dord.gov.in; MIS pages need ASP.NET post-backs/JS. Scraper tested 2026-12-07: pages download
  but contain no data tables. Use manual Excel export + `mis_import`.
- Local LLM on this laptop (CPU): first word after ~5–20 s. Hindi output from the 3B model is understandable
  but imperfect (mixes English). The data answer is always shown first.
- Login captcha is cosmetic (government-portal look), not real security. Demo password must be changed.
- Wage rate (₹300) and productivity norms are illustrative, not notified values.
- 674 audit cases is a long queue; threshold (risk ≥ 90) can be raised.

## Next steps (suggested)

1. Download one real panchayat-wise MIS report (Excel) and run `mis_import` → screenshot for report.
2. Decide whether to commit to Git / push to GitHub (not done — needs your approval).
3. Write the project report chapters from README + Methodology page.
