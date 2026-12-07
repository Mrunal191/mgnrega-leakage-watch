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

Officer login (to act on audit cases): `officer` / `audit@123` — change with `MW_ADMIN_PASSWORD`.

**Sahayak AI** uses a local [Ollama](https://ollama.com) model (`qwen2.5:3b-instruct` by default). With Ollama
running, answers are streamed; without it, Sahayak still answers from the data (no internet needed).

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

## Real data

`nrega.nic.in` now redirects to `nrega.dord.gov.in`. Most MIS report pages need browser form post-backs
or JavaScript, so automated scraping is unreliable (`python -m app.data.scraper` logs what it gets).
Reliable route: export a panchayat-wise MIS report to Excel from the website, save it in
`backend/data/raw/`, then `python -m app.data.mis_import backend/data/raw/<file>.xlsx`. Results appear on
*Data Sources*.

## Tests

```bash
cd backend && .venv\Scripts\python -m pytest -q
```
