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
| **Real data, all India FY 2025-26** (782 districts, 6 official layers via ESRI Living Atlas), 8 indicators, IF ranking + explanations, Real Data page, Sahayak tools | ✅ 690 active districts scored, 35 priority | `app/data/realdata.py` |
| MIS Excel/CSV importer (manual export; MIS pages have a captcha) | ✅ code | `app/data/mis_import.py` |
| `dataset/` folder: real raw + processed, synthetic with labels, data dictionary | ✅ | `dataset/README.md`, `app/export_dataset.py` |
| Real worker-level importer (CSV or saved MIS muster-roll pages), separate DB, privacy folder | ✅ tested on MIS-style sample + HTML page; ⏳ waiting for your real files | `app/data/worker_import.py` |
| Tests | ✅ 18/18 pass | `pytest -q` |
| Robustness (5 seeds) | ✅ | `evaluation/robustness.md` |

## Key results (synthetic, planted leakage — NOT real-world accuracy)

5-seed mean: worker hybrid precision 0.66, recall 0.999, F1 0.80, ROC-AUC 0.98 · work hybrid F1 0.86 · rings P=R=1.0.
Rules alone are very precise on synthetic data (real data will be noisier); Isolation Forest adds recall for ghost
workers that trigger no hard rule.

## Known limitations / honest notes

- nrega.nic.in → nrega.dord.gov.in; MIS report pages are behind a captcha (not bypassed). Real data comes from the
  official figures republished on ESRI India Living Atlas (district level only, no individual records).
- Real-data caveats: top-ranked Nuapada (Odisha) likely reflects state-funded extra days for migration-prone districts;
  high job-card deletion (Jammu, Tarn Taran) may be clean-up drives. '% no account/photo' fields dropped (unclear base).
  Month-spike indicator is noisy while the FY is incomplete.
- Local LLM on this laptop (CPU): first word after ~5–20 s. Hindi output from the 3B model is understandable
  but imperfect (mixes English). The data answer is always shown first.
- Login captcha is cosmetic (government-portal look), not real security. Demo password must be changed.
- Wage rate (₹300) and productivity norms are illustrative, not notified values.
- 674 audit cases is a long queue; threshold (risk ≥ 90) can be raised.

## Next steps (suggested)

1. Download muster rolls of 1–2 GPs into `dataset/private/<folder>/` → run `worker_import` (parser to be verified on real files).
2. (Optional) Ask your guide whether to verify 2–3 top-ranked real districts against social-audit reports.
3. Write the project report chapters from README + Methodology page.
