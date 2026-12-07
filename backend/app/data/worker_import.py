"""Import REAL worker-level MGNREGA records (1-2 Gram Panchayats) and run the full record-level pipeline.

Real records contain names and bank details -> keep the files in dataset/private/ (git-ignored).
Output goes to a SEPARATE database (backend/data/real_worker.db); demo data is never touched.

Two input formats are accepted in the folder:

A) Simple CSV format (recommended; easy to fill from MIS Excel exports)
   attendance.csv   REQUIRED  msr_no, job_card_no, name, days            [+ work_code, work_name, period_from, period_to,
                                                                           account_no, bank, mate]
   workers.csv      optional  job_card_no, name, gender, age, account_no, bank, aadhaar_seeded, registration_date
   payments.csv     optional  msr_no, job_card_no, name, amount, account_no, credit_date [, fto_date]
   (column names are matched loosely: "Job Card No.", "jobcard", "JC No" all work; dates dd/mm/yyyy or yyyy-mm-dd)

B) Muster-roll pages saved from the MIS website (Ctrl+S, .htm/.html) or MIS Excel exports (.xls/.xlsx).
   Each file = one muster roll. Header text is searched for "Muster Roll No", "Work Code", "Work Name",
   "From ... To ..."; the worker table is located by its Job Card / Name / Total-attendance columns.
   NOTE: built from the documented MIS layout; verify on your first files (warnings are printed).

What real muster rolls do NOT contain: measurement book quantities and fraud labels. Work-measurement
features are therefore neutral (ratio = 1) and no accuracy can be computed - only ranking + reasons.

    python -m app.data.worker_import ..\\dataset\\private\\<folder> [--district X --block Y --gp Z --wage 300]
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import re
from pathlib import Path

import numpy as np
import pandas as pd

from .. import db
from ..config import DATA_DIR, WAGE_RATE

FY_START = pd.Timestamp("2025-04-07")
REAL_DB = DATA_DIR / "real_worker.db"

ALIASES = {
    "msr_no": [r"msr", r"muster ?roll ?(no|number)", r"^mr ?no"],
    "job_card_no": [r"job ?card", r"^jc ?no", r"registration ?no"],
    "name": [r"^name", r"worker ?name", r"applicant", r"name of"],
    "days": [r"total ?(attendance|present|days)", r"^days", r"no\.? ?of ?days", r"attendance$"],
    "work_code": [r"work ?code", r"work ?id"],
    "work_name": [r"work ?name", r"name of work"],
    "period_from": [r"(date )?from", r"start"],
    "period_to": [r"(date )?to$", r"^to", r"end"],
    "account_no": [r"a/?c", r"account"],
    "bank": [r"bank", r"post ?office"],
    "mate": [r"mate"],
    "gender": [r"gender", r"^sex"],
    "age": [r"^age"],
    "aadhaar_seeded": [r"aadhaar|aadhar|uid"],
    "registration_date": [r"regist.*date", r"date of reg"],
    "amount": [r"amount|wage ?paid|credited ?amount|total ?wage"],
    "credit_date": [r"credit(ed)? ?date|payment ?date"],
    "fto_date": [r"fto"],
}


def _canon(df: pd.DataFrame, want: list[str]) -> pd.DataFrame:
    cols = {}
    for key in want:
        for pat in ALIASES[key]:
            hit = next((c for c in df.columns if c not in cols.values() and re.search(pat, str(c).strip().lower())), None)
            if hit is not None:
                cols[key] = hit
                break
    return df.rename(columns={v: k for k, v in cols.items()})[[k for k in want if k in cols]]


def _date(s):
    return pd.to_datetime(s, dayfirst=True, errors="coerce")


# ------------------------------------------------------------------ format B: saved MIS muster-roll pages
def parse_muster_page(path: Path) -> tuple[pd.DataFrame, list[str]]:
    warn = []
    if path.suffix.lower() in (".xls", ".xlsx"):
        try:
            tables = list(pd.read_excel(path, sheet_name=None, header=None).values())
            text = " ".join(" ".join(map(str, t.fillna("").values.ravel())) for t in tables)
        except Exception:                        # MIS ".xls" is often HTML in disguise
            html = path.read_text(encoding="utf-8", errors="ignore")
            tables, text = pd.read_html(io.StringIO(html), header=None), re.sub(r"<[^>]+>", " ", html)
    else:
        html = path.read_text(encoding="utf-8", errors="ignore")
        tables, text = pd.read_html(io.StringIO(html), header=None), re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text)
    grab = lambda pat: (m.group(1).strip() if (m := re.search(pat, text, re.I)) else None)
    msr = grab(r"muster\s*roll\s*(?:no\.?|number)\s*[:\-]?\s*([A-Za-z0-9/\-]+)") or path.stem
    work_code = grab(r"work\s*code\s*[:\-]?\s*([A-Za-z0-9/\-\.]+)")
    work_name = grab(r"work\s*name\s*[:\-]?\s*(.{3,120}?)\s*(?:work\s*code|date|from|sanction|$)")
    dates = re.findall(r"(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})", text)
    mate = grab(r"mate\s*(?:name)?\s*[:\-]\s*([A-Za-z .]{3,40})")
    best = None
    for t in tables:
        t = t.dropna(how="all")
        for hdr in range(min(6, len(t))):         # header row is not always the first row
            cand = t.iloc[hdr + 1:].copy()
            cand.columns = [str(c) for c in t.iloc[hdr].values]
            c = _canon(cand, ["job_card_no", "name", "days", "account_no", "bank", "amount", "credit_date"])
            if {"job_card_no", "name"} <= set(c.columns):
                if "days" not in c.columns:      # count P / numeric marks in date-like columns
                    day_cols = [k for k in cand.columns if re.fullmatch(r"\d{1,2}([/\-]\d{1,2}([/\-]\d{2,4})?)?", k.strip())]
                    if day_cols:
                        marks = cand[day_cols].astype(str).apply(lambda col: col.str.strip().str.upper().isin(["P", "1", "Y"]))
                        c["days"] = marks.sum(axis=1).values
                if "days" in c.columns:
                    best = c
                    break
        if best is not None:
            break
    if best is None:
        warn.append(f"{path.name}: no worker table with Job card + Name + days found")
        return pd.DataFrame(), warn
    best = best[best.job_card_no.astype(str).str.contains(r"\d", regex=True)]
    best["days"] = pd.to_numeric(best.days, errors="coerce").fillna(0).clip(0, 7)
    best["msr_no"], best["work_code"], best["work_name"] = msr, work_code or f"WORK-{msr}", work_name or work_code or f"Work of {msr}"
    best["period_from"] = dates[0] if dates else None
    best["period_to"] = dates[1] if len(dates) > 1 else (dates[0] if dates else None)
    best["mate"] = mate
    if not dates:
        warn.append(f"{path.name}: muster-roll dates not found (week overlap checks will be weaker)")
    return best, warn


# ------------------------------------------------------------------ assemble pipeline tables
def load_folder(folder: Path) -> tuple[pd.DataFrame, pd.DataFrame | None, pd.DataFrame | None, list[str]]:
    warns = []
    f = {p.name.lower(): p for p in folder.iterdir() if p.is_file()}
    if "attendance.csv" in f:
        att = _canon(pd.read_csv(f["attendance.csv"]), ["msr_no", "job_card_no", "name", "days", "work_code", "work_name",
                                                         "period_from", "period_to", "account_no", "bank", "mate"])
        missing = {"msr_no", "job_card_no", "name", "days"} - set(att.columns)
        if missing:
            raise ValueError(f"attendance.csv is missing columns: {missing}")
    else:
        parts = []
        for p in sorted(folder.iterdir()):
            if p.suffix.lower() in (".htm", ".html", ".xls", ".xlsx"):
                df, w = parse_muster_page(p)
                warns += w
                if len(df):
                    parts.append(df)
        if not parts:
            raise ValueError("No attendance.csv and no parsable muster-roll pages (.htm/.html/.xls/.xlsx) found")
        att = pd.concat(parts, ignore_index=True)
    workers = _canon(pd.read_csv(f["workers.csv"]), ["job_card_no", "name", "gender", "age", "account_no", "bank", "aadhaar_seeded",
                                                     "registration_date"]) if "workers.csv" in f else None
    pays = _canon(pd.read_csv(f["payments.csv"]), ["msr_no", "job_card_no", "name", "amount", "account_no", "credit_date",
                                                    "fto_date"]) if "payments.csv" in f else None
    return att, workers, pays, warns


def build_tables(att, workers, pays, district="Imported District", block="Imported Block", gp="Imported GP", wage=WAGE_RATE):
    att = att.copy()
    for c in ("job_card_no", "name", "msr_no"):
        att[c] = att[c].astype(str).str.strip()
    att["days"] = pd.to_numeric(att.days, errors="coerce").fillna(0).astype(int)
    key = lambda df: df.job_card_no.astype(str).str.strip() + "|" + df.name.astype(str).str.strip().str.upper()
    att["k"] = key(att)
    people = att.drop_duplicates("k")[["k", "job_card_no", "name"] + [c for c in ("account_no", "bank") if c in att]]
    if workers is not None:
        w = workers.copy(); w["k"] = key(w)
        people = people.merge(w.drop(columns=["job_card_no", "name"]), on="k", how="left", suffixes=("", "_w"))
        for c in ("account_no", "bank"):
            if f"{c}_w" in people:
                people[c] = people[c].fillna(people[f"{c}_w"]) if c in people else people[f"{c}_w"]
    people = people.reset_index(drop=True)
    people["worker_id"] = [f"R{i + 1:06d}" for i in range(len(people))]
    # unknown accounts get a unique placeholder so they never look "shared"
    if "account_no" not in people:
        people["account_no"] = None
    people["account_no"] = people.account_no.astype(object).where(people.account_no.notna() & (people.account_no.astype(str).str.strip() != ""),
                                                                   "UNKNOWN-" + people.worker_id)
    people["account_no"] = people.account_no.astype(str).str.replace(r"\.0$", "", regex=True)
    wid = dict(zip(people.k, people.worker_id))
    att["worker_id"] = att.k.map(wid)

    gp_id, block_id, district_id = "X01B01G01", "X01B01", "X01"
    work_code = att.work_code if "work_code" in att else "WORK-" + att.msr_no
    att["work_id"] = work_code.astype(str)
    att["work_name"] = att.work_name if "work_name" in att else att.work_id
    pf = _date(att.period_from) if "period_from" in att else pd.Series(pd.NaT, index=att.index)
    pt = _date(att.period_to) if "period_to" in att else pf
    att["pf"], att["pt"] = pf, pt.fillna(pf)
    # unknown dates -> each muster roll its own week (no false overlaps)
    week = ((att.pf - FY_START).dt.days // 7)
    att["week"] = week.where(att.pf.notna(), -1000 - att.msr_no.factorize()[0]).astype(int)
    att["mate_id"] = ("MATE-" + att.mate.fillna("UNKNOWN").astype(str).str.upper().str.replace(r"\s+", "_", regex=True)) \
        if "mate" in att else "MATE-UNKNOWN-" + att.work_id

    rolls = att.groupby("msr_no").agg(work_id=("work_id", "first"), mate_id=("mate_id", "first"), week=("week", "first"),
                                      period_from=("pf", "first"), period_to=("pt", "first")).reset_index()
    for c in ("period_from", "period_to"):
        rolls[c] = rolls[c].dt.strftime("%Y-%m-%d")
    attendance = att.groupby(["msr_no", "worker_id"], as_index=False).days.sum()
    pd_per_work = attendance.merge(rolls[["msr_no", "work_id"]], on="msr_no").groupby("work_id").days.sum()
    works = att.drop_duplicates("work_id")[["work_id", "work_name", "mate_id"]].rename(columns={"work_name": "name"})
    works["gp_id"], works["category"], works["unit"] = gp_id, "Unknown (not in muster roll)", "pd"
    works["norm_units_per_pd"] = 1.0
    works["measured_units"] = works.work_id.map(pd_per_work).astype(float)   # neutral: no measurement data available
    works["sanctioned_units"] = works.measured_units
    works["material_amount"], works["sanctioned_amount"] = 0.0, works.measured_units * wage
    span = rolls.groupby("work_id").agg(s=("period_from", "min"), e=("period_to", "max"))
    works["start_date"], works["end_date"] = works.work_id.map(span.s), works.work_id.map(span.e)
    works["status"], works["ta_id"], works["gt_fraud"] = "Unknown", "TA-UNKNOWN", None

    if pays is not None and len(pays):
        p = pays.copy(); p["k"] = key(p)
        p["worker_id"] = p.k.map(wid)
        p = p.dropna(subset=["worker_id"])
        p["amount"] = pd.to_numeric(p.amount, errors="coerce").fillna(0)
        p["account_no"] = p.account_no.astype(str).str.replace(r"\.0$", "", regex=True) if "account_no" in p else p.worker_id.map(dict(zip(people.worker_id, people.account_no)))
        p["credit_date"] = _date(p.credit_date).dt.strftime("%Y-%m-%d") if "credit_date" in p else None
        p["fto_date"] = _date(p.fto_date).dt.strftime("%Y-%m-%d") if "fto_date" in p else p.credit_date
        payments = p[["worker_id", "msr_no", "amount", "account_no", "fto_date", "credit_date"]].copy()
    else:                                         # no payment file: wages implied by attendance, dates unknown
        payments = attendance.copy()
        payments["amount"] = payments.days * wage
        payments["account_no"] = payments.worker_id.map(dict(zip(people.worker_id, people.account_no)))
        payments["fto_date"], payments["credit_date"] = None, None
        payments = payments.drop(columns=["days"])
    payments.insert(0, "txn_id", [f"RT{i + 1:08d}" for i in range(len(payments))])
    payments["gt_fraud"] = None

    job_cards = people.drop_duplicates("job_card_no")[["job_card_no"]].copy()
    job_cards["gp_id"], job_cards["category"] = gp_id, "NA"
    job_cards["head_name"] = job_cards.job_card_no.map(people.drop_duplicates("job_card_no").set_index("job_card_no").name)
    reg = people.drop_duplicates("job_card_no").set_index("job_card_no").get("registration_date")
    job_cards["registration_date"] = job_cards.job_card_no.map(reg) if reg is not None else None
    job_cards["gt_fraud"] = None

    W = pd.DataFrame({"worker_id": people.worker_id, "job_card_no": people.job_card_no, "gp_id": gp_id, "name": people.name,
                      "gender": people.get("gender", pd.Series("NA", index=people.index)).fillna("NA"),
                      "age": pd.to_numeric(people.get("age", pd.Series(np.nan, index=people.index)), errors="coerce").fillna(0).astype(int),
                      "account_no": people.account_no, "bank": people.get("bank", pd.Series("NA", index=people.index)).fillna("NA"),
                      # unknown Aadhaar seeding is treated as seeded (neutral) - never as a red flag
                      "aadhaar_seeded": people.get("aadhaar_seeded", pd.Series(True, index=people.index)).map(
                          lambda v: str(v).strip().lower() not in ("0", "no", "n", "false", "not seeded")),
                      "gt_fraud": None, "gt_ring": None})
    mates = rolls.drop_duplicates("mate_id")
    officials = pd.DataFrame({"official_id": mates.mate_id, "name": mates.mate_id.str.replace("MATE-", "").str.replace("_", " ").str.title(),
                              "role": "Mate", "gp_id": gp_id, "block_id": block_id, "gt_ring": None})
    return {
        "districts": pd.DataFrame([{"district_id": district_id, "district": district}]),
        "blocks": pd.DataFrame([{"block_id": block_id, "district_id": district_id, "block": block}]),
        "panchayats": pd.DataFrame([{"gp_id": gp_id, "block_id": block_id, "panchayat": gp, "ta_id": "TA-UNKNOWN"}]),
        "officials": officials, "job_cards": job_cards, "workers": W, "works": works,
        "muster_rolls": rolls, "attendance": attendance, "payments": payments,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--district", default="Imported District")
    ap.add_argument("--block", default="Imported Block")
    ap.add_argument("--gp", default=None)
    ap.add_argument("--wage", type=int, default=WAGE_RATE, help="notified daily wage for the state/FY")
    ap.add_argument("--db", default=str(REAL_DB))
    a = ap.parse_args()
    folder = Path(a.folder)
    att, workers, pays, warns = load_folder(folder)
    for w in warns:
        print("WARNING:", w)
    tables = build_tables(att, workers, pays, a.district, a.block, a.gp or folder.name, a.wage)
    print(f"Parsed {len(tables['workers'])} workers, {len(tables['muster_rolls'])} muster rolls, {len(tables['works'])} works, "
          f"{len(tables['payments'])} payments{' (implied from attendance)' if pays is None else ''}")
    from ..pipeline.run import run
    path = Path(a.db)
    meta = run(tables=tables, db_path=path, verbose=True, dataset="real (imported worker-level)")
    # copy the all-India district tables so the Real Data page also works on this database
    if db.table_exists("real_districts"):
        db.write_tables({t: db.read_df(f"SELECT * FROM {t}") for t in ("real_districts", "real_states", "real_meta")}, path)
    print(f"\nDone -> {path}\nStart the portal on this data:  set MW_DB_PATH={path}  then run uvicorn (or start_real_worker.bat)")
    print(f"Flagged {meta['totals']['flagged_workers']} of {meta['totals']['workers']} workers. "
          "No accuracy can be computed (real data has no fraud labels).")


if __name__ == "__main__":
    main()
