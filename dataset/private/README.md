# Private real worker-level data (NOT committed)

Everything in this folder except this README is ignored by Git, because real MGNREGA records contain
names, job-card numbers and bank account numbers. Never move these files elsewhere in the repo.

## What to download (1-2 Gram Panchayats)

From the MGNREGA MIS (nrega.dord.gov.in → Reports, solve the captcha yourself), for one Gram Panchayat and FY:

1. **Job card register / registration-cum-employment register** — job card no., names, gender, age, bank/PO.
2. **Muster rolls** for the GP's works — each muster roll page (MSR no., work code/name, dates, workers, days).
3. (Optional) **Wage list / payment details** — job card, amount, account, credit date.

Save each page with **Ctrl+S → "Webpage, HTML only"** (or the site's Excel export) into a sub-folder, e.g.
`dataset/private/<district>_<gp>/`.

## Import

```bash
cd backend
.venv\Scripts\python -m app.data.worker_import ..\dataset\private\<folder>
```

The importer also accepts a simple CSV format (see `backend/app/data/worker_import.py` docstring).
The analysis is written to a separate database (`backend/data/real_worker.db`) and never mixes with the demo data.
