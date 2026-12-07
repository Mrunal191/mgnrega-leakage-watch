# MGNREGA Leakage Watch

**मनरेगा रिसाव निगरानी** — an officer-facing audit-analytics portal that flags likely leakage in
MGNREGA (job cards → muster rolls → measurements → wage payments) using unsupervised anomaly
detection, network analysis and explainable risk scores, with an AI assistant (*Sahayak*).

> Final-year project. **Not an official Government website.** The demonstration dataset is
> synthetic — all places, people and accounts are fictional.

## What it does

| Leakage pattern (CAG-documented) | How it is detected |
|---|---|
| Ghost / fake job cards | batch registration, Aadhaar not seeded, account shared across job cards, near-perfect attendance |
| Muster-roll manipulation | **>6 days booked in one week across sites** (hard rule), uniform 6/6 attendance |
| Measurement fraud | measured output vs what the paid labour could produce at the norm; measured vs sanctioned |
| Duplicate / diverted payments | same muster roll paid twice; wages credited to an account not registered to the worker |
| Collusion rings | NetworkX graph of workers–accounts–mates, Louvain communities, ring score |

Every flag lists **why** (hard rules + per-record model feature contributions).

## Run it

```bat
setup.bat      :: one time — venv, pip install, npm install, first analysis run (~1 min)
start.bat      :: opens http://localhost:5173
```

Manual equivalent:

```bash
cd backend
py -3.12 -m venv .venv && .venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m app.pipeline.run          # generate data + score (≈20 s)
.venv\Scripts\python -m uvicorn app.main:app --port 8000
cd ../frontend && npm install && npx vite          # http://localhost:5173
```

Officer login on your laptop (to act on audit cases): `officer` / `audit@123` — change with `MW_ADMIN_PASSWORD` (the online deployment uses its own secret password).

**Sahayak AI** uses a local [Ollama](https://ollama.com) model (`qwen2.5:3b-instruct` by default). With Ollama
running, answers are streamed; without it, Sahayak still answers from the data (no internet needed).

## Deploy online (Render, free)

The repo has a `Dockerfile` and `render.yaml`. One container serves the website **and** the API on one link.
The demo database and the real district data are built during the image build, so no internet is needed at start.

1. Sign in at [render.com](https://render.com) with GitHub.
2. **New → Blueprint** → pick this repo → Render reads `render.yaml`.
3. Enter a value for the secret `MW_ADMIN_PASSWORD` (the officer login password) → **Apply**.
4. After the build (~5-10 min) open `https://<service-name>.onrender.com`.

Notes: the free server sleeps after ~15 min idle (first visit then takes ~30-60 s). Case remarks saved online
are reset when the server restarts or redeploys. Sahayak runs in data mode online (the local Ollama model is laptop-only).

## Portal pages

Home dashboard · Area drill-down (District → Block → GP) · Workers register + worker profile
(timeline, muster rolls, payments, linked accounts) · Works & measurement · Collusion rings (interactive graph)
· Audit case queue (status, remarks, history) · Reports (CSV) · Methodology & evaluation · Data sources.
Hindi/English toggle, text-size controls, high-contrast mode, skip link.

## Project layout

```
backend/app/
  data/generate.py      synthetic MIS-like record chain with planted leakage (ground truth)
  data/scraper.py       polite scraper for public MIS pages (caches raw HTML, logs results)
  data/mis_import.py    import a real MIS Excel/CSV export, panchayat-level anomaly ranking
  pipeline/features.py  leakage features (worker + work)
  pipeline/anomaly.py   Isolation Forest, hard rules, per-record explanations
  pipeline/network.py   collusion-ring detection (NetworkX + Louvain)
  pipeline/run.py       end-to-end run, aggregates, evaluation, audit cases
  chat/sahayak.py       retrieval-first assistant (data tools → optional local LLM)
  chat/knowledge.py     short MGNREGA rule notes (verify against the Act / MoRD circulars)
  main.py               FastAPI API
  evaluate.py           multi-seed robustness check → evaluation/robustness.md
backend/tests/          pytest suite (15 tests)
frontend/src/           React + Vite, government-portal design system (styles.css)
```

## Evaluation (synthetic data, planted leakage)

See the *Methodology* page and `evaluation/robustness.md`. Headline (seed 42): worker-level recall 100%,
precision 66%, ROC-AUC 0.98; work-level precision 83%, recall 97%; 8/8 planted rings found with the correct
lead mate. **These numbers measure recovery of patterns we planted — they are not real-world accuracy.**

## Real data — all India, FY 2025-26 ✅

`python -m app.data.realdata` downloads **official MGNREGA district aggregates for all 782 districts** (MoRD MIS figures
published as open ArcGIS services on [ESRI India Living Atlas](https://livingatlas.esri.in/server1/rest/services/MGNREGA)),
caches them in `backend/data/raw/esri_*.csv` (committed, so the demo works offline) and ranks the 690 active districts on
8 leakage-process indicators — zero-attendance and deleted muster rolls, muster rolls missing from wage lists, job-card
deletions, large joint accounts, households above 100 days vs the state norm, days per household vs the state norm,
and month spikes — with the same Isolation Forest + explanation method. See the *Real Data — India* page.

Design decisions: person-day indicators are compared **within the state** (state-funded extra days are legitimate);
the published “% workers without account / photo” fields are **not used** because their denominator could not be verified.
These are aggregates: a high rank means “audit this district's records”, not “fraud found”.

The MIS report pages themselves (nrega.dord.gov.in) sit behind a captcha, which this project does not bypass.
`app/data/mis_import.py` still accepts a manually exported panchayat-wise MIS Excel/CSV file.

## Datasets

All data is in [`dataset/`](dataset/README.md) with a full data dictionary: official all-India district files
(`dataset/real/raw`), the processed district scores (`dataset/real/processed`), and the synthetic record chain with
ground-truth labels (`dataset/synthetic`). Regenerate with `python -m app.export_dataset`.

## Real worker-level data (your own download)

Download muster rolls / job-card register for 1–2 Gram Panchayats from the MIS (you solve the captcha), save them in
`dataset/private/<folder>/` (git-ignored — contains names and accounts), then:

```bash
cd backend
.venv\Scripts\python -m app.data.worker_import ..\dataset\private\<folder> --gp "<GP name>" --wage <notified wage>
start_real_worker.bat     :: from the project root
```

The same record-level pipeline runs on the real records (separate database). Real records have no fraud labels, so the
portal shows rankings and reasons only — no accuracy. Measurement-book data is not in muster rolls, so work-productivity
checks are neutral.

## Tests

```bash
cd backend && .venv\Scripts\python -m pytest -q
```
